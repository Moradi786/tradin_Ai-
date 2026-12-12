"""V9.4 exploratory context filters; no live trading."""
import sys,json
from bisect import bisect_right
from research_v83 import aggregate,pivots
from research_v86 import stamp
from research_v92 import candidates
from research_v93 import load_flow,prefix,features
from research_v91 import structural_entries,compare
from research_v87 import summarize

def context(rows,flow,btc,frame):
    bars=aggregate(rows,frame*60)
    ends=[b[0]+frame*60 for b in bars]
    ps=pivots(bars,2)
    hourly=aggregate(rows,3600)
    he=[b[0]+3600 for b in hourly]
    q=prefix(x[0] for x in flow)
    def get(e):
        t,side,stop,mode,aligned=e
        n=(t-rows[0][0])//60
        i=bisect_right(ends,t)-1
        h=bisect_right(he,t)
        if i<22 or h<50 or n<max(240,21*frame): return set()
        flags=set()
        price=bars[i][4]
        past=hourly[h-50:h]
        fast=sum(b[4] for b in past[-20:])/20
        slow=sum(b[4] for b in past)/50
        if abs(fast/slow-1)<.005: flags.add("range")
        elif side*(fast-slow)>0: flags.add("trend")
        else: flags.add("countertrend")
        lo=min(b[3] for b in past[-20:]); hi=max(b[2] for b in past[-20:])
        if side*(price-(lo+hi)/2)<0: flags.add("premium_discount")
        v=q[n]-q[n-frame]; avg=(q[n-frame]-q[n-21*frame])/20
        for threshold in (1.2,1.5,2.,3.):
            if avg>0 and v>=threshold*avg: flags.add("volume_"+str(threshold))
        for m in (15,60,240):
            if side*(rows[n-1][4]/rows[n-m][1]-btc[n-1][4]/btc[n-m][1])>0: flags.add("btc_"+str(m))
        k=bisect_right(ps,(i,float("inf")))
        known=[p for p in ps[max(0,k-100):k] if i-p[1]<=100]
        targets=[p[3] for p in known if p[2]==-side and side*(p[3]-price)>0]
        risk=side*(price-stop)
        if risk>0 and any(side*(x-price)>=2*risk for x in targets): flags.add("liquidity_2r")
        if any(abs(a-b)<=.0015*price for j,a in enumerate(targets) for b in targets[j+1:]): flags.add("equal_levels")
        # A previously formed opposite gap must invert and then retest on a later candle.
        for j in range(max(2,i-30),i-1):
            a,b=bars[j-2],bars[j]
            if side==1 and b[2]<a[3]: low,high=b[2],a[3]
            elif side==-1 and b[3]>a[2]: low,high=a[2],b[3]
            else: continue
            edge=high if side==1 else low
            crossed=next((k for k in range(j+1,i) if side*(bars[k][4]-edge)>0),None)
            if crossed is not None and all(side*(x[4]-(low if side==1 else high))>=0 for x in bars[crossed+1:i]) and bars[i][3]<=high and bars[i][2]>=low and side*(price-edge)>0:
                flags.add("ifvg"); break
        # Order-block proxy: last opposing candle before directional displacement.
        for j in range(max(1,i-20),i-1):
            a,b=bars[j],bars[j+1]
            if side*(a[4]-a[1])<0 and side*(b[4]-(a[2] if side==1 else a[3]))>0 and abs(b[4]-b[1])>=a[2]-a[3]:
                if all(side*(x[4]-(a[3] if side==1 else a[2]))>=0 for x in bars[j+2:i]) and bars[i][3]<=a[2] and bars[i][2]>=a[3] and side*(price-a[4])>0:
                    flags.add("ob_proxy"); break
        return flags
    return get

FILTERS=("control","range","trend","countertrend","premium_discount","volume_1.2","volume_1.5","volume_2.0","volume_3.0","btc_15","btc_60","btc_240","liquidity_2r","equal_levels","ifvg","ob_proxy")
def main(symbol):
    rows,flow,funding=load_flow(symbol)
    btc=rows if symbol=="BTCUSDT" else load_flow("BTCUSDT",False)[0]
    times=[b[0] for b in rows]; ft=[x[0] for x in funding]
    report=[]
    with open(f"v94-trades-{symbol}.jsonl","w") as journal:
        for frame in (1,3,5,15,60):
            get=context(rows,flow,btc,frame)
            pressure=features(rows,flow,btc,frame)
            events={s:sorted(set(structural_entries(rows,candidates(rows,s,frame),frame))) for s in (15,60,240)}
            for sweep,ev in events.items():
                other={s:{d:sorted(e[0] for e in es if e[1]==d and e[3]=="A") for d in (-1,1)} for s,es in events.items() if s>sweep}
                expanded=list(ev)
                for e in ev:
                    t,d,stop,m,a=e
                    if m=="B":
                        f=pressure(t,d)
                        if "flow" in f: expanded.append((t,d,stop,"F",a))
                        if "divergence" in f: expanded.append((t,d,stop,"G",a))
                        if any((k:=bisect_right(ts[d],t))>0 and t-ts[d][k-1]<=s*60 for s,ts in other.items()): expanded.append((t,d,stop,"H",a))
                tagged=[(e,get(e)) for e in sorted(set(expanded))]
                for mode in "ABCDEFGH":
                    for side in (-1,1):
                        for aligned in (False,True):
                            subset=[(e,f) for e,f in tagged if (e[1],e[3],e[4])==(side,mode,aligned)]
                            for name in FILTERS:
                                selected=[e for e,f in subset if name=="control" or name in f]
                                for year in (2023,2024,2025):
                                    hours=72 if frame>=15 else 24
                                    trades=compare(rows,times,funding,ft,selected,stamp(year,11),stamp(year+1,11),hours,.5)["staged235"]
                                    key=dict(symbol=symbol,frame=frame,sweep=sweep,mode=mode,side=side,aligned=aligned,filter=name,year=year)
                                    report.append(dict(**key,metrics=summarize(trades)))
                                    if name=="control":
                                        for trade in trades: journal.write(json.dumps(dict(**key,**trade))+"\n")
    with open(f"v94-{symbol}.json","w") as f: json.dump({"exploratory_only":True,"results":report},f)
if __name__=="__main__": main(sys.argv[1])
