"""Offline precision-entry experiment, not live orders."""
import json,sys
from bisect import bisect_left,bisect_right
from research_v83 import aggregate,pivots
from research_v93 import load_flow,features
from research_v92 import candidates as legacy
from structure_v96 import candidates as revised
from research_v91 import structural_entries
from research_v90 import staged
from research_v86 import stamp
from research_v87 import summarize

def context(rows,frame):
    bars=aggregate(rows,frame*60); ends=[b[0]+frame*60 for b in bars]
    higher=aggregate(rows,3600 if frame<60 else 14400)
    he=[b[0]+(3600 if frame<60 else 14400) for b in higher]
    ps=pivots(higher,2)
    def get(t,side):
        i=bisect_right(ends,t)-1; h=bisect_right(he,t)-1
        if i<20 or h<0: return "unknown",False
        k=bisect_right(ps,(h,float("inf")))
        known=ps[max(0,k-40):k]
        highs=[p[3] for p in known if p[2]==-1]; lows=[p[3] for p in known if p[2]==1]
        regime="range"
        if len(highs)>=2 and len(lows)>=2:
            if highs[-1]>highs[-2] and lows[-1]>lows[-2]: regime="bull"
            elif highs[-1]<highs[-2] and lows[-1]<lows[-2]: regime="bear"
        else: regime="unknown"
        atr=sum(max(bars[j][2]-bars[j][3],abs(bars[j][2]-bars[j-1][4]),abs(bars[j][3]-bars[j-1][4])) for j in range(i-20+1,i+1))/20
        return regime,side*(bars[i][4]-bars[i][1])>=.5*atr
    return get

def fill(rows,i,side,stop,style,wait=15):
    entry=rows[i][1]; risk=side*(entry-stop)
    if risk<=0: return None
    if style=="market": return i,entry
    price=entry-side*.25*risk
    for j in range(i,min(i+wait,len(rows))):
        _,o,h,l,c=rows[j]
        if (l<=stop if side==1 else h>=stop): return None
        # Require trade-through; do not assume queue priority on a touch.
        if (l<price if side==1 else h>price): return j,price
    return None

def replay(rows,times,funding,ft,events,start,end,hours,style):
    trades=[]; next_i=0; attempted=0; hold=hours*60
    for t,side,stop,mode,aligned in events:
        if not start<=t<end: continue
        i=bisect_left(times,t)
        if i<next_i or i+hold+15>len(rows) or times[i+hold+14]>=end: continue
        attempted+=1
        f=fill(rows,i,side,stop,style)
        if f is None:
            next_i=i+15; continue
        j,entry=f; risk=side*(entry-stop)
        if risk<=0 or .003*entry/risk>.5: continue
        # Fill candle: retain adverse excursion, suppress favorable excursion
        # because its ordering relative to limit fill is unknown.
        if style=="limit":
            ts,o,h,l,c=rows[j]
            first=(ts,entry,entry if side==1 else h,l if side==1 else entry,entry)
        else: first=rows[j]
        path=[first]+rows[j+1:j+hold]
        last,x=staged(path,0,side,stop,hold,funding,ft)
        trades.append(dict(**x,entry_time=times[j],entry=entry,stop=stop,side=side))
        next_i=j+last+1
    return dict(attempted=attempted,filled=len(trades),metrics=summarize(trades),trades=trades)

def main(symbol):
    rows,flow,funding=load_flow(symbol)
    btc=rows if symbol=="BTCUSDT" else load_flow("BTCUSDT",False)[0]
    times=[b[0] for b in rows]; ft=[x[0] for x in funding]
    bounds=[stamp(y,m) for y,m in ((2023,11),(2024,5),(2024,11),(2025,5),(2025,11),(2026,5),(2026,11))]
    report=[]
    for version,gen in (("legacy",legacy),("revised",revised)):
        for frame in (1,3,5,15,60):
            get=context(rows,frame); pressure=features(rows,flow,btc,frame)
            events={s:sorted(set(structural_entries(rows,gen(rows,s,frame),frame))) for s in (15,60,240)}
            for sweep,ev in events.items():
                groups={}
                for e in ev:
                    t,d,stop,m,a=e; modes=[m]
                    if m=="B":
                        flags=pressure(t,d)
                        if "flow" in flags: modes.append("F")
                        if "divergence" in flags: modes.append("G")
                        if any(any(x[1]==d and x[3]=="A" and 0<=t-x[0]<=s*60 for x in es) for s,es in events.items() if s>sweep): modes.append("H")
                    regime,strong=get(t,d)
                    for mode in modes:
                        for label in ("all",regime)+(("displacement",) if strong else ()):
                            groups.setdefault((mode,d,label),[]).append((t,d,stop,mode,a))
                for key,es in groups.items():
                    for fold,(start,end) in enumerate(zip(bounds,bounds[1:])):
                        for style in ("market","limit"):
                            result=replay(rows,times,funding,ft,sorted(set(es)),start,end,72 if frame>=15 else 24,style)
                            if result["attempted"]: report.append(dict(config=[version,frame,sweep,*key,style],fold=fold,**result))
    with open(f"v97-{symbol}.json","w") as f: json.dump(dict(symbol=symbol,retrospective=True,results=report),f)
if __name__=="__main__": main(sys.argv[1])
