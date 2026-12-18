"""Supplemental 90-day OI/price replay for EARLY, PRE and WEAK.

Uses archived Binance 5-minute open-interest samples, verified by checksum,
at exact 15m boundaries, plus closed archived candles. Taker flow remains
a Binance candle proxy. A fixed universe and default settings are used.
"""
import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from datetime import datetime,date,timedelta,timezone
import bisect
import json
import sys
from pathlib import Path

import core
import premove
import weakening
from quality_v2_reference import early as old_core,premove as old_pre,weakening as old_weak
import legacy_quality as lq
from unittest.mock import patch, AsyncMock
from alert_ab import classify,HORIZONS
OLD='4036c2e9c012'; V2='quality-v2'; NEW='quality-v3'
from quality_v3_reference import early as v2_early,premove as v2_pre
from legacy_ab_backtest import archive,epoch,contiguous, vf

sys.path.insert(0,str(Path(__file__).parent/"tests"))
from v100_oi_archive import load_day


def oi_archive(symbol,start,end):
    days=[start+timedelta(days=i) for i in range((end-start).days)]
    def one(day):
        try:
            return day,load_day(symbol,day.isoformat()),None
        except Exception as e:
            return day,{},type(e).__name__
    rows={}; missing=[]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for day,data,err in pool.map(one,days):
            if not data:
                missing.append([day.isoformat(),err or "missing"])
            rows.update(data)
    return rows,missing


def hourly(rows):
    groups={}
    for row in rows:
        t=int(row[0]);groups.setdefault(t//3600000,[]).append(row)
    out={}
    for h,g in groups.items():
        if len(g)==4 and g[0][0] and int(g[0][0])==h*3600000 and contiguous(g,900000):
            out[(h+1)*3600000]=float(g[-1][4])
    return out


async def run_symbol(symbol,start,end):
    rows,miss=archive(symbol,"15m",start-timedelta(days=12),end)
    oi_map,oi_miss=oi_archive(symbol,start-timedelta(days=1),end)
    hour=hourly(rows)
    prices={int(r[6])+1:float(r[4]) for r in rows}
    coverage=Counter(); counts=Counter(); outcomes=Counter(); cds={}; holdout=Counter()
    nclosed=max(core.VOLUME_LOOKBACK+5,30)-1
    for i,c in enumerate(rows):
        tick=int(c[6])+1
        if not epoch(start)<tick<=epoch(end): continue
        if i<max(30,core.VOLUME_LOOKBACK+4)-1: continue
        data=rows[i-nclosed+1:i+1]
        if not contiguous(data,900000): continue
        coverage["price"]+=1
        # The public archive is point-in-time; never use OI after scan time.
        ts=tick//1000
        oi_values=[oi_map.get(ts-(core.OI_LOOKBACK-1-k)*900) for k in range(core.OI_LOOKBACK)]
        if len(oi_values)<3 or any(v is None or v<=0 for v in oi_values): continue
        coverage["oi"]+=1
        current_hour=tick//3600000*3600000
        hcount=core.TREND_EMA_PERIOD+59
        hr=[hour.get(current_hour-(hcount-1-k)*3600000) for k in range(hcount)]
        if any(v is None for v in hr): continue
        coverage["trend"]+=1
        trend_ema=core.ema(hr,core.TREND_EMA_PERIOD)
        trend="UP" if hr[-1]>trend_ema else "DOWN" if hr[-1]<trend_ema else "UNKNOWN"
        vol,flow=vf(data[-(core.VOLUME_LOOKBACK+1):])
        if float(c[7])<=0: continue
        o=float(c[1]); vol.update(price_move=100*(vol["price"]/o-1),
          trend=trend,closes=[float(x[4]) for x in data],
          highs=[float(x[2]) for x in data[:-1]],lows=[float(x[3]) for x in data[:-1]],
          recent_volume=[float(x[5]) for x in data[-6:]],
          recent_taker_bias=[2*float(x[10])/float(x[7])-1 if float(x[7])>0 else 0 for x in data[-3:]])
        oi={"change_pct":100*(oi_values[-1]/oi_values[0]-1),"recent_oi":oi_values[-3:]}
        candidate=lq.volume_features(rows[i-max(30,core.VOLUME_LOOKBACK+4)+1:i+1],core.VOLUME_LOOKBACK,core.atr_from_rows,trend,ts)
        if candidate is None: continue
        validated_oi=dict(oi,quality_ok=True,quality_ts=ts)
        coverage["matched"]+=1
        if len(vol["closes"])<30: coverage["insufficient_30_closed"]+=1
        old_early=old_core.early_watch(vol,None,flow,oi)
        new_early=core.early_watch(candidate,None,flow,validated_oi)
        op=old_pre.detect_premove(symbol,vol,flow,oi)
        np=premove.detect_premove(symbol,candidate,flow,validated_oi)
        with patch.object(core,"trend_direction",AsyncMock(return_value=trend)):
            ow=await old_weak.detect_weakening(symbol,flow,oi,vol["closes"],vol["recent_volume"])
        nw=await weakening.detect_weakening(symbol,flow,validated_oi,candidate["closes"],candidate["recent_volume"],volume=candidate)
        v2e=v2_early.early_watch(candidate,None,flow,validated_oi)
        v2p=v2_pre.detect_premove(symbol,candidate,flow,validated_oi)
        for version,early,pre,weak in ((OLD,old_early,op,ow),(V2,v2e,v2p,nw),(NEW,new_early,np,nw)):
            candidates=[]
            if early: candidates.append(("EARLY","",core.EARLY_COOLDOWN))
            if pre: candidates.append(("PRE",pre["direction"],core.SIGNAL_COOLDOWN))
            if weak: candidates.append(("WEAK",weak["direction"],core.WEAK_COOLDOWN))
            for kind,direction,cd in candidates:
                key=(version,kind,direction if kind=="WEAK" else "")
                if tick-cds.get(key,-10**15)<cd*1000: continue
                cds[key]=tick; counts[(version,kind)]+=1
                for h,secs in HORIZONS.items():
                    target=prices.get(tick+secs*1000)
                    label="MISSING" if target is None else classify(kind,direction,100*(target/vol["price"]-1))
                    outcomes[(version,kind,h,label)]+=1
                    if tick>epoch(end-timedelta(days=30)): holdout[(version,kind,h,label)]+=1
    return {"symbol":symbol,"expected_frames":(end-start).days*96,"coverage":dict(coverage),
        "default_closed_candles":nclosed,"missing_price_files":miss,"missing_oi_days":oi_miss,
        "counts":[[v,k,n] for (v,k),n in sorted(counts.items())],
        "last_30d_outcomes":[[v,k,h,r,n] for (v,k,h,r),n in sorted(holdout.items())],
        "outcomes":[[v,k,h,r,n] for (v,k,h,r),n in sorted(outcomes.items())]}

async def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--end",type=date.fromisoformat,default=datetime.now(timezone.utc).date()-timedelta(days=2))
    parser.add_argument("--symbols",nargs="+",default=["BTCUSDT","ETHUSDT","SOLUSDT"])
    parser.add_argument("--output",default="quality_v3_oi_90d.json")
    args=parser.parse_args();start=args.end-timedelta(days=90);results=[]
    if core.OI_PERIOD!="15m" or core.FLOW_PERIOD!="15m":raise SystemExit("Unsupported non-default historical interval")
    for sym in args.symbols:
        try: result=await run_symbol(sym,start,args.end)
        except Exception as exc: result={"symbol":sym,"error":type(exc).__name__,"detail":str(exc)[:160]}
        results.append(result);print(json.dumps(result,separators=(",",":")),flush=True)
    obj={"scope":"OI archive + candle-flow proxy, defaults, isolated rule-stage, fixed sample",
        "old":OLD,"v2":V2,"new":NEW,"start":start.isoformat(),"end_exclusive":args.end.isoformat(),"tested":["EARLY","PRE","WEAK"],
        "still_unavailable":["ROT","DUMP","LONG","SHORT"],"results":results}
    Path(args.output).write_text(json.dumps(obj,indent=2))
    if not any(r.get("coverage",{}).get("matched",0) for r in results): raise SystemExit("NO MATCHED OI DATA")
    print("OI_BACKTEST_COMPLETE_WITH_EXPLICIT_COVERAGE",flush=True)

if __name__=="__main__":asyncio.run(main())
