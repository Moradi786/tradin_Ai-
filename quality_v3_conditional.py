"""Conditional rule-stage replay, NEVER a complete historical signal backtest.

All price/OI/flow proxy inputs are archived and timestamp-aligned. The missing
market dominance/score/FG/AI gates are not historical observations. We report
counterfactual eligibility assuming the relevant market regime was favorable.
Actual full-rule coverage stays zero and actual results stay UNKNOWN.
"""
import argparse,asyncio,bisect,json
from collections import Counter
from datetime import date,timedelta
from pathlib import Path
from unittest.mock import patch
import core,legacy_quality as q,premove
from quality_v2_reference import premove as old_pre
from quality_v3_reference import final_4036 as old_final
from quality_v2_oi_backtest import oi_archive
from legacy_ab_backtest import archive,epoch,contiguous,vf
from alert_ab import classify,HORIZONS
from pro_engine import assess

OLD="4036c2e9c012"
NEW="quality-v3"
KINDS=("ROT","DUMP","LONG","SHORT")
FAVORABLE={
    "LONG":{"long":6,"short":0,"total":6,"score":100,"long_details":{"BTC.D":True},"short_details":{}},
    "SHORT":{"long":0,"short":6,"total":6,"score":0,"long_details":{},"short_details":{"USDT.D":True}},
}

def close_map(rows):
    return {int(r[6])+1:float(r[4]) for r in rows}

def aggregate_closes(rows,step):
    groups={}
    for row in rows:
        t=int(row[0]);groups.setdefault(t//step,[]).append(row)
    return {(i+1)*step:float(group[-1][4])
            for i,group in groups.items()
            if len(group)==step//900000 and int(group[0][0])==i*step and contiguous(group,900000)}

def window(mapping,tick,step,n):
    out=[mapping.get(tick-(n-1-i)*step) for i in range(n)]
    return out if all(x is not None and x>0 for x in out) else None

def relative(alt0,alt1,btc0,btc1):
    if any(v is None or v<=0 for v in (alt0,alt1,btc0,btc1)): return None
    return 100*((alt1/alt0)/(btc1/btc0)-1)

def structure(rows15,closes):
    trends={}
    for tf,values in closes.items():
        avg=core.ema(values[-79:],50)
        trends[tf]="UP" if values[-1]>avg else "DOWN" if values[-1]<avg else "NEUTRAL"
    c,prev=rows15[-1],rows15[-21:-1]
    high,low,close=map(float,(c[2],c[3],c[4]))
    ph=max(float(r[2]) for r in prev);pl=min(float(r[3]) for r in prev)
    return {"trends":trends,
            "structure":"BULLISH" if close>ph else "BEARISH" if close<pl else "UNKNOWN",
            "sweep":"BULLISH" if low<pl and close>pl else "BEARISH" if high>ph and close<ph else "NONE"}

def eligible_final(fn,side,rsis,volume,flow,btc,oi,strict):
    market=FAVORABLE[side]
    v=dict(volume)
    result=fn(rsis,v,flow,btc,market,oi,None,strict_analysis=strict)
    if result!=side:return False
    if not q.compact_body(v,1.5):return False
    return assess(side,v,oi,core.flow_direction(flow),market,btc,strict)["eligible"]

async def run_symbol(symbol,start,end,btc_prices):
    rows,miss=archive(symbol,"15m",start-timedelta(days=22),end)
    prices=close_map(rows)
    hour=aggregate_closes(rows,3600000);four=aggregate_closes(rows,14400000)
    oi_map,oi_miss=oi_archive(symbol,start-timedelta(days=1),end)
    coverage=Counter();counts=Counter();outcomes=Counter();cooldowns={}
    hcount=core.TREND_EMA_PERIOD+59
    for i,c in enumerate(rows):
        tick=int(c[6])+1;ts=tick//1000
        if not epoch(start)<tick<=epoch(end):continue
        coverage["expected_seen"]+=1
        if i<98: continue
        r15=rows[i-98:i+1]
        if not contiguous(r15,900000): continue
        h=window(hour,tick//3600000*3600000,3600000,max(hcount,99))
        f=window(four,tick//14400000*14400000,14400000,99)
        recent_btc=window(btc_prices,tick,900000,5)
        alt_change=relative(prices.get(tick-86400000),prices.get(tick),1,1)
        btc_change=relative(btc_prices.get(tick-86400000),btc_prices.get(tick),1,1)
        rel24=relative(prices.get(tick-86400000),prices.get(tick),btc_prices.get(tick-86400000),btc_prices.get(tick))
        if h is None or f is None or recent_btc is None or rel24 is None:continue
        coverage["price_btc_mtf"]+=1
        ois=[oi_map.get(ts-(core.OI_LOOKBACK-1-k)*900) for k in range(core.OI_LOOKBACK)]
        if len(ois)<3 or any(v is None or v<=0 for v in ois):continue
        coverage["oi"]+=1
        ema=core.ema(h[-hcount:],core.TREND_EMA_PERIOD)
        trend="UP" if h[-1]>ema else "DOWN" if h[-1]<ema else "UNKNOWN"
        vol=q.volume_features(r15,core.VOLUME_LOOKBACK,core.atr_from_rows,trend,ts)
        if vol is None or not vol.get("taker_verified"):continue
        _,flow=vf(r15[-core.VOLUME_LOOKBACK-1:])
        if q.flow_ratio(flow) is None:continue
        vol["btc_reference"]={"ts":ts,"closes":recent_btc}
        oi={"change_pct":100*(ois[-1]/ois[0]-1),"recent_oi":ois[-3:],"quality_ok":True,"quality_ts":ts}
        oldv=dict(vol)
        for key in ("quality_inputs","taker_verified","btc_reference"):oldv.pop(key,None)
        for key,n in (("closes",max(core.VOLUME_LOOKBACK+5,30)-1),("highs",max(core.VOLUME_LOOKBACK+5,30)-2),("lows",max(core.VOLUME_LOOKBACK+5,30)-2)):
            oldv[key]=oldv[key][-n:]
        coverage["conditional_matched"]+=1
        ticker={symbol:{"priceChangePercent":alt_change},"BTCUSDT":{"priceChangePercent":btc_change}}
        btc={"direction":"BULLISH" if rel24>0 else "BEARISH" if rel24<0 else "NEUTRAL","change":rel24}
        candidates=[]
        with patch.dict(core.tickers_cache,{"data":ticker}),patch.object(old_pre,"_cached_btc_returns",return_value=recent_btc):
            for version,mod,v in ((OLD,old_pre,oldv),(NEW,premove,vol)):
                if mod.detect_rotation(symbol,v,flow,oi,FAVORABLE["LONG"]): candidates.append((version,"ROT","BULLISH"))
                if mod.detect_btc_dump(symbol,v,flow,oi,FAVORABLE["LONG"]): candidates.append((version,"DUMP","BULLISH"))
        if vol["volume_ratio"]>=core.VOLUME_MULTIPLIER:
            closes={"15m":[float(r[4]) for r in r15],"1h":h[-99:],"4h":f}
            rsis={tf:core.rsi(values) for tf,values in closes.items()}
            strict=structure(r15,closes)
            coverage["final_rule_evaluated"]+=1
            for side in ("LONG","SHORT"):
                for version,fn,v in ((OLD,old_final.detect_signal,oldv),(NEW,core.detect_signal,vol)):
                    if eligible_final(fn,side,rsis,v,flow,btc,oi,strict):candidates.append((version,side,side))
        for version,kind,side in candidates:
            key=(version,kind)
            if tick-cooldowns.get(key,-10**15)<core.SIGNAL_COOLDOWN*1000:continue
            cooldowns[key]=tick;counts[key]+=1
            for label,seconds in HORIZONS.items():
                target=tick+seconds*1000
                if kind in ("ROT","DUMP"):
                    move=relative(prices.get(tick),prices.get(target),btc_prices.get(tick),btc_prices.get(target))
                else:
                    move=relative(prices.get(tick),prices.get(target),1,1)
                outcome="MISSING" if move is None else classify(kind,side,move)
                outcomes[(version,kind,label,outcome)]+=1
    return {"symbol":symbol,"expected_frames":(end-start).days*96,"coverage":dict(coverage),
        "actual_market_matched":0,"actual_full_rule_result":"UNKNOWN",
        "missing_price_files":miss,"missing_oi_days":oi_miss,
        "conditional_counts":[[v,k,n] for (v,k),n in sorted(counts.items())],
        "conditional_outcomes":[[v,k,h,r,n] for (v,k,h,r),n in sorted(outcomes.items())]}

async def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--end",type=date.fromisoformat,default=date(2026,12,16))
    parser.add_argument("--symbols",nargs="+",default=["ETHUSDT","SOLUSDT","BNBUSDT"])
    parser.add_argument("--output",default="quality_v3_conditional_90d.json")
    args=parser.parse_args();start=args.end-timedelta(days=90);results=[]
    btc,_=archive("BTCUSDT","15m",start-timedelta(days=22),args.end)
    prices=close_map(btc)
    for symbol in args.symbols:
        if symbol=="BTCUSDT":continue
        try:result=await run_symbol(symbol,start,args.end,prices)
        except Exception as exc:result={"symbol":symbol,"error":type(exc).__name__,"detail":str(exc)[:160],"actual_market_matched":0}
        results.append(result);print(json.dumps(result,separators=(",",":")),flush=True)
    report={"scope":"CONDITIONAL ONLY, hypothetical favorable market regime, not real study alerts",
      "missing":["timestamped BTC.D/USDT.D/OTHERS.D/TOTAL/TOTAL2/TOTAL3, live market score, FG, AI veto, delivery and conflict replay"],
      "actual_full_rule_coverage":0,"actual_results":"UNKNOWN","start":start.isoformat(),"end_exclusive":args.end.isoformat(),
      "old":OLD,"new":NEW,"kinds":KINDS,"symbols":results}
    Path(args.output).write_text(json.dumps(report,indent=2))
    if not any(r.get("coverage",{}).get("conditional_matched",0) for r in results):raise SystemExit("NO CONDITIONAL DATA")
    print("CONDITIONAL_ONLY_COMPLETE_FULL_RULE_UNKNOWN",flush=True)

if __name__=="__main__":asyncio.run(main())
