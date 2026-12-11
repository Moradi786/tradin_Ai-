"""V9.3 exploratory confirmation audit; unchanged V9.1 management."""
import json,sys,math
from bisect import bisect_left
from research_v86 import archive,MONTHS,stamp
from research_v83 import aggregate
from research_v92 import candidates
from research_v91 import structural_entries,compare
from research_v87 import summarize

def load_flow(symbol, funding=True):
    rows=[]; flow=[]; rates=[]
    base="https://data.binance.vision/data/futures/um/monthly"
    for y,m in MONTHS:
        suffix=f"{y}-{m:02}.zip"
        for r in archive(f"{base}/klines/{symbol}/1m/{symbol}-1m-{suffix}"):
            if not r or not r[0].isdigit(): continue
            b=(int(r[0])//1000,*map(float,r[1:5]))
            q,buy=float(r[7]),float(r[10])
            if not all(math.isfinite(x) for x in (*b[1:],q,buy)) or not 0<=buy<=q or not 0<b[3]<=min(b[1],b[4])<=max(b[1],b[4])<=b[2]: raise ValueError("invalid candle")
            rows.append(b); flow.append((q,2*buy-q))
        if funding:
            for r in archive(f"{base}/fundingRate/{symbol}/{symbol}-fundingRate-{suffix}"):
                if r and r[0].isdigit():
                    rate=float(r[2])
                    if not math.isfinite(rate): raise ValueError("invalid funding")
                    rates.append((int(r[0])//1000,rate))
    start,end=stamp(2023,11),stamp(2026,11)
    if len(rows)!=(end-start)//60 or any(b[0]!=start+i*60 for i,b in enumerate(rows)): raise ValueError("missing candles")
    rates.sort()
    if funding and (not rates or rates[0][0]-start>86400 or end-rates[-1][0]>86400 or any(not 0<b[0]-a[0]<=86400 for a,b in zip(rates,rates[1:]))): raise ValueError("missing funding")
    return rows,flow,rates

def prefix(values):
    out=[0.]
    for x in values: out.append(out[-1]+x)
    return out

def features(rows,flow,btc,frame):
    q=prefix(x[0] for x in flow); d=prefix(x[1] for x in flow)
    bars=aggregate(rows,frame*60)
    ends=[b[0]+frame*60 for b in bars]
    def get(t,side):
        i=bisect_left(ends,t)
        if i<21 or i>=len(bars) or ends[i]!=t: return set()
        n=(t-rows[0][0])//60
        if n<max(240,21*frame): return set()
        v=q[n]-q[n-frame]; avg=(q[n-frame]-q[n-21*frame])/20
        delta=d[n]-d[n-frame]
        b=bars[i]; prev=bars[i-20:i]
        atr=sum(max(x[2]-x[3],abs(x[2]-bars[j-1][4]),abs(x[3]-bars[j-1][4])) for j,x in enumerate(prev,i-20))/20
        flags=set()
        if avg>0 and v>=1.5*avg: flags.add("volume")
        if v>0 and side*delta/v>=.10: flags.add("delta")
        if atr>0 and side*(b[4]-b[1])>=.5*atr: flags.add("atr")
        if side*(rows[n-1][4]/rows[n-240][1]-btc[n-1][4]/btc[n-240][1])>0: flags.add("btc")
        # Divergence proxy: new price extreme but weaker signed cumulative taker imbalance.
        old=bars[i-10:i-5]; recent=bars[i-5:i+1]
        a=d[n-6*frame]-d[n-11*frame]; c=d[n]-d[n-6*frame]
        if (side==1 and min(x[3] for x in recent)<min(x[3] for x in old) and c>a) or (side==-1 and max(x[2] for x in recent)>max(x[2] for x in old) and c<a): flags.add("divergence")
        if {"volume","delta"}<=flags: flags.add("flow")
        return flags
    return get

def main(symbol):
    rows,flow,funding=load_flow(symbol)
    btc=rows if symbol=="BTCUSDT" else load_flow("BTCUSDT",False)[0]
    times=[b[0] for b in rows]; ft=[x[0] for x in funding]
    report=[]
    for frame in (1,3,5,15,60):
        get=features(rows,flow,btc,frame)
        for sweep in (15,60,240):
            ev=sorted(set(structural_entries(rows,candidates(rows,sweep,frame),frame)))
            tagged=[(e,get(e[0],e[1])) for e in ev]
            for mode in "ABCDE":
                for side in (-1,1):
                    for aligned in (False,True):
                        subset=[(e,f) for e,f in tagged if (e[1],e[3],e[4])==(side,mode,aligned)]
                        for filter_name in ("control","volume","delta","atr","btc","flow","divergence"):
                            selected=[e for e,f in subset if filter_name=="control" or filter_name in f]
                            for year in (2023,2024,2025):
                                hours=72 if frame>=15 else 24
                                result=compare(rows,times,funding,ft,selected,stamp(year,11),stamp(year+1,11),hours,.5)
                                report.append(dict(symbol=symbol,frame=frame,sweep=sweep,mode=mode,side=side,aligned=aligned,filter=filter_name,year=year,metrics=summarize(result["staged235"])))
    with open(f"v93-{symbol}.json","w") as f: json.dump({"exploratory_only":True,"results":report},f)
if __name__=="__main__": main(sys.argv[1])
