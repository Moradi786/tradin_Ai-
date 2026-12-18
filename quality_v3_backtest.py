"""Public archive backtest: identical 90-day closed-candle level-rule proxy.

No live network in detector calls. Seven other alert types are explicitly NOT
tested here because point-in-time production OI, market dominance, etc. are not
available on this candle-only dataset. Not an account or trading simulation.
"""
import argparse
import asyncio
import bisect
import csv
from collections import Counter
from datetime import datetime, date, time as dtime, timedelta, timezone
import io
import json
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError
import zipfile

import core
import breakout
from quality_v2_reference import breakout as baseline
import legacy_quality as lq
from alert_ab import classify, KINDS, HORIZONS
OLD='4036c2e9c012'; V2='quality-v2'; NEW='quality-v3'
from quality_v3_reference import breakout as v2_level

ORIGIN="https://data.binance.vision/data/futures/um"
MS=1000

def epoch(day):
    return int(datetime.combine(day,dtime.min,tzinfo=timezone.utc).timestamp()*MS)

def parse_zip(data,step):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names=[n for n in z.namelist() if n.endswith(".csv")]
        if len(names)!=1:
            raise ValueError("unexpected archive")
        with z.open(names[0]) as inner:
            result=[]
            for row in csv.reader(io.TextIOWrapper(inner,encoding="utf-8-sig")):
                if not row or not row[0].isdigit():
                    continue
                try:
                    t=int(row[0]); end=int(row[6])
                    o,h,l,c,v,q,taker=map(float,(row[1],row[2],row[3],row[4],row[5],row[7],row[10]))
                    if t%step or end!=t+step-1 or min(o,h,l,c)<=0 or min(v,q,taker)<0 or taker>q or l>min(o,c) or h<max(o,c):
                        continue
                    result.append(row)
                except (ValueError,IndexError):
                    continue
            return result

def download(symbol,interval,period,stamp,step):
    # The archive has public historical files; no credentials are required.
    url=f"{ORIGIN}/{period}/klines/{symbol}/{interval}/{symbol}-{interval}-{stamp}.zip"
    for attempt in range(2):
        try:
            with urlopen(Request(url,headers={"User-Agent":"legacy-alert-quality-backtest/1"}),timeout=30) as f:
                return parse_zip(f.read(12_000_001),step)
        except HTTPError as exc:
            if exc.code==404:
                return None
            if attempt: raise
        except (URLError,TimeoutError):
            if attempt: raise
    return None

def month_next(d):
    return date(d.year+(d.month==12),1 if d.month==12 else d.month+1,1)

def archive(symbol,interval,start,end):
    step={"15m":900000,"4h":14400000}[interval]
    d=start.replace(day=1); rows={}; missing=[]
    while d<end:
        nxt=month_next(d); subset=download(symbol,interval,"monthly",d.strftime("%Y-%m"),step)
        if subset is not None:
            rows.update({int(r[0]):r for r in subset})
        else:
            day=max(d,start)
            while day<min(nxt,end):
                batch=download(symbol,interval,"daily",day.isoformat(),step)
                if batch is None:
                    missing.append(day.isoformat())
                else:
                    rows.update({int(r[0]):r for r in batch})
                day+=timedelta(days=1)
        d=nxt
    return sorted((r for t,r in rows.items() if epoch(start)<=t<epoch(end)),key=lambda r:int(r[0])),missing

def contiguous(rows,step):
    return all(int(b[0])-int(a[0])==step for a,b in zip(rows,rows[1:]))

def vf(rows):
    candle=rows[-1]; prev=rows[:-1]
    avg=sum(float(x[5]) for x in prev)/len(prev)
    q=float(candle[7]); taker=float(candle[10])
    return {"price":float(candle[4]),"volume_ratio":float(candle[5])/avg if avg else 0,
            "buy_ratio":taker/q if q else 0.5}, {"inflow":taker,"outflow":q-taker,
            "netflow":2*taker-q,"source":"binance-taker"}

def key(signal):
    if not signal:
        return None
    return {"EARLY":"LEVEL_EARLY","WATCH":"LEVEL_WATCH","BREAKOUT":"BREAKOUT"}[signal["kind"]]

async def run_symbol(symbol,start,end):
    r15,m15=archive(symbol,"15m",start-timedelta(days=2),end)
    r4,m4=archive(symbol,"4h",start-timedelta(days=6),end)
    times4=[int(r[6])+1 for r in r4]
    price_at={int(r[6])+1:float(r[4]) for r in r15}
    checks=0; expected=(end-start).days*96
    counts=Counter(); outcomes=Counter(); cooldown={}; holdout=Counter()
    lookback=core.VOLUME_LOOKBACK
    for i,c in enumerate(r15):
        tick=int(c[6])+1
        if not (epoch(start)<tick<=epoch(end)) or i<max(30,lookback+4)-1:
            continue
        candles=r15[i-lookback:i+1]
        if not contiguous(candles,900000):
            continue
        j=bisect.bisect_right(times4,tick)
        lev=r4[max(0,j-breakout.LEVEL_LOOKBACK-1):j]
        if len(lev)!=breakout.LEVEL_LOOKBACK+1 or not contiguous(lev,14400000):
            continue
        # Detector expects a forming last row; only preceding closed rows are read.
        rows=lev+[None]
        volume,flow=vf(candles)
        if not volume["price"] or float(c[7])<=0:
            continue
        candidate=lq.volume_features(r15[max(0,i-max(30,lookback+4)+1):i+1],lookback,core.atr_from_rows,"UNKNOWN",tick/1000)
        if candidate is None: continue
        checks+=1
        for version,signal in ((OLD,await baseline.analyze(symbol,volume,flow,rows=rows)),
                               (V2,await v2_level.analyze(symbol,candidate,flow,rows=lev)),
                               (NEW,await breakout.analyze(symbol,candidate,flow,rows=lev))):
            k=key(signal)
            if not k: continue
            direction=signal.get("direction","")
            cd=breakout.BREAKOUT_COOLDOWN if k=="BREAKOUT" else breakout.LEVEL_WATCH_COOLDOWN
            cdkey=(version,k,direction,signal.get("level_type",""))
            if tick-cooldown.get(cdkey,-10**15)<cd*1000: continue
            cooldown[cdkey]=tick
            counts[(version,k)]+=1
            in_holdout=tick>epoch(end-timedelta(days=30))
            for name,seconds in HORIZONS.items():
                target=price_at.get(tick+seconds*1000)
                if target is None:
                    outcomes[(version,k,name,"MISSING")]+=1
                    if in_holdout: holdout[(version,k,name,"MISSING")]+=1
                else:
                    move=100*(target/volume["price"]-1)
                    label=classify(k,direction,move)
                    outcomes[(version,k,name,label)]+=1
                    if in_holdout: holdout[(version,k,name,label)]+=1
    return {"symbol":symbol,"expected_frames":expected,"matched_frames":checks,
            "missing_15m_files":m15,"missing_4h_files":m4,
            "counts":[[v,k,n] for (v,k),n in sorted(counts.items())],
            "last_30d_outcomes":[[v,k,h,r,n] for (v,k,h,r),n in sorted(holdout.items())],
            "outcomes":[[v,k,h,r,n] for (v,k,h,r),n in sorted(outcomes.items())]}

async def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--days",type=int,default=90)
    parser.add_argument("--end",type=date.fromisoformat,default=datetime.now(timezone.utc).date()-timedelta(days=2))
    parser.add_argument("--symbols",nargs="+",default=["BTCUSDT","ETHUSDT","SOLUSDT","BNBUSDT","XRPUSDT"])
    parser.add_argument("--output",default="quality_v3_levels_90d.json")
    args=parser.parse_args()
    start=args.end-timedelta(days=args.days)
    results=[]
    for symbol in args.symbols:
        try:
            result=await run_symbol(symbol,start,args.end)
        except Exception as exc:
            result={"symbol":symbol,"error":type(exc).__name__,"detail":str(exc)[:160],"matched_frames":0}
        results.append(result)
        print(json.dumps(result,separators=(",",":")),flush=True)
    tested=("LEVEL_EARLY","LEVEL_WATCH","BREAKOUT")
    report={"scope":"candle-only Binance taker-flow proxy, fixed sample, rule-stage only; last 30 days are a separate chronological slice, not an independent prospective holdout",
            "start_utc_inclusive":start.isoformat(),"end_utc_exclusive":args.end.isoformat(),
            "old":OLD,"v2":V2,"new":NEW,"tested":tested,"unavailable":[k for k in KINDS if k not in tested],"symbols":results}
    with open(args.output,"w") as f: json.dump(report,f,indent=2)
    if not any(r["matched_frames"] for r in results):
        raise SystemExit("NO COMPARABLE DATA: no backtest result")
    print("BACKTEST_COMPLETE_WITH_EXPLICIT_COVERAGE",flush=True)

if __name__=="__main__":
    asyncio.run(main())
