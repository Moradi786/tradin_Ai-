"""V9.1 management audit. No live trading. Legacy setup generators retained."""
import json,sys
from bisect import bisect_left,bisect_right
from research_v83 import aggregate,pivots,signals
from research_v85 import improved
from research_v88 import structural
from research_v86 import load,stamp
from research_v87 import summarize
from research_v89 import trade
from research_v90 import staged

def structural_entries(rows,events,frame):
    bars=aggregate(rows,frame*60)
    ends=[b[0]+frame*60 for b in bars]
    ps=pivots(bars,2)
    byside={s:[p for p in ps if p[2]==s] for s in (-1,1)}
    confirmed={s:[p[0] for p in byside[s]] for s in (-1,1)}
    for t,side,_,mode,aligned in events:
        k=bisect_left(ends,t)
        if k>=len(bars): continue
        n=bisect_right(confirmed[side],k)-1
        if n<0: continue
        level=byside[side][n][3]
        # One basis point beyond confirmed support/resistance, not a fixed risk distance.
        stop=level*(1-side*.0001)
        yield ends[k],side,stop,mode,aligned

def compare(rows,times,funding,ft,events,start,end,hours,max_cost_r):
    results={p:[] for p in ("fixed2","fixed3","fixed5","staged235")}
    next_i=0; hold=hours*60
    for t,side,stop,_,_ in events:
        if not start<=t<end: continue
        i=bisect_left(times,t)
        if i<next_i or i+hold>len(rows) or times[i+hold-1]>=end: continue
        entry=rows[i][1]; risk=side*(entry-stop)
        if risk<=0: continue
        if max_cost_r is not None and .003*entry/risk>max_cost_r: continue
        exits=[]
        for rr in (2,3,5):
            j,x=trade(rows,times,funding,ft,i,side,stop,rr,hold,"fixed")
            results["fixed"+str(rr)].append(x); exits.append(j)
        j,x=staged(rows,i,side,stop,hold,funding,ft)
        results["staged235"].append(x); exits.append(j)
        # Shared non-overlap rule: all policies use exactly the same entries.
        next_i=max(exits)+1
    return results

def main(symbol):
    rows,funding=load(symbol); times=[b[0] for b in rows]; ft=[x[0] for x in funding]
    report=[]
    for version,events in (("baseline",sorted(signals(rows))),("improved",sorted(improved(rows))),("structural",sorted(structural(rows)))):
        for frame in (1,3,5,15,60):
            converted=sorted(set(structural_entries(rows,events,frame)))
            for mode in "ABCD":
                for side in (-1,1):
                    for aligned in (False,True):
                        ev=[e for e in converted if (e[1],e[3],e[4])==(side,mode,aligned)]
                        for year in (2023,2024,2025):
                            for hours in ((24,48,72,168) if frame>=15 else (4,24)):
                                for cap in (None,.5):
                                    result=compare(rows,times,funding,ft,ev,stamp(year,11),stamp(year+1,11),hours,cap)
                                    for policy,trades in result.items():
                                        report.append(dict(version=version,frame=frame,mode=mode,side=side,aligned=aligned,year=year,hours=hours,cost_cap_R=cap,policy=policy,metrics=summarize(trades)))
    with open(f"v91-{symbol}.json","w") as f: json.dump({"symbol":symbol,"exploratory_only":True,"results":report},f)
if __name__=="__main__": main(sys.argv[1])
