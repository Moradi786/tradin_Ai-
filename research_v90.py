"""V9 phase one: legacy setup generators, causal execution frames and staged exits."""
import json,sys
from bisect import bisect_left,bisect_right
from research_v83 import aggregate,pivots,signals
from research_v85 import improved
from research_v88 import structural
from research_v86 import load,stamp
from research_v87 import summarize

FRAMES=(1,3,5,15,60)
def entries(rows,events,minutes):
    bars=aggregate(rows,minutes*60)
    ends=[b[0]+minutes*60 for b in bars]
    ps=pivots(bars,2)
    byside={s:[p for p in ps if p[2]==s] for s in (-1,1)}
    confirmed={s:[p[0] for p in byside[s]] for s in (-1,1)}
    for t,side,stop,mode,aligned in events:
        k=bisect_left(ends,t)
        if k>=len(bars): continue
        if minutes>=15:
            n=bisect_right(confirmed[side],k)-1
            if n<0: continue
            stop=byside[side][n][3]
        yield ends[k],side,stop,mode,aligned

def staged(rows,i,side,stop,hold,funding,ft):
    entry=rows[i][1]; risk=side*(entry-stop)
    remaining=1.; gross=cost=fund=0.; stage=0
    levels=(2,3,5); sizes=(.5,.25,.25)
    def close(price,size):
        nonlocal gross,cost,remaining
        gross+=size*side*(price-entry)/risk
        cost+=size*(entry+price)/(2*risk)
        remaining-=size
    for j in range(i,i+hold):
        ts,o,h,l,c=rows[j]
        if j>i:
            k=bisect_left(ft,ts)
            if k<len(ft) and ft[k]==ts: fund+=remaining*side*funding[k][1]*o/risk
        adverse=l if side==1 else h
        favorable=h if side==1 else l
        if side*(adverse-stop)<=0:
            close(min(stop,o) if side==1 else max(stop,o),remaining)
            reason="SL"; break
        while stage<3 and side*(favorable-entry)>=levels[stage]*risk:
            close(entry+side*levels[stage]*risk,sizes[stage])
            stage+=1
            if stage==1: stop=entry
        if stage==3:
            reason="TP"; break
    else:
        close(rows[j][4],remaining); reason="TIMEOUT"
    return j,dict(exit_time=rows[j][0]+60,gross_R=gross,cost_unit_R=cost,funding_R=fund,reason=reason,stage=stage)

def main(symbol):
    from research_v89 import replay
    rows,funding=load(symbol); times=[b[0] for b in rows]; ft=[x[0] for x in funding]
    report=[]
    for version,events in (("baseline",sorted(signals(rows))),("improved",sorted(improved(rows))),("structural",sorted(structural(rows)))):
        for frame in FRAMES:
            converted=sorted(set(entries(rows,events,frame)))
            for mode in "ABCD":
                for side in (-1,1):
                    for aligned in (False,True):
                        ev=[e for e in converted if (e[1],e[3],e[4])==(side,mode,aligned)]
                        for year in (2023,2024,2025):
                            start,end=stamp(year,11),stamp(year+1,11)
                            for rr in (2,3,5):
                                trades=replay(rows,times,funding,ft,ev,rr,24,start,end,"fixed")
                                report.append(dict(version=version,frame=frame,mode=mode,side=side,aligned=aligned,year=year,policy="fixed",rr=rr,metrics=summarize(trades)))
                            if frame<15: continue
                            trades=[]; next_i=0; hold=1440
                            for t,s,stop,_,_ in ev:
                                if not start<=t<end: continue
                                i=bisect_left(times,t)
                                if i<next_i or i+hold>len(rows) or times[i+hold-1]>=end: continue
                                risk=s*(rows[i][1]-stop)/rows[i][1]
                                if not 0<risk<=.1: continue
                                j,x=staged(rows,i,s,stop,hold,funding,ft)
                                trades.append(x); next_i=j+1
                            report.append(dict(version=version,frame=frame,mode=mode,side=side,aligned=aligned,year=year,policy="staged_235",metrics=summarize(trades)))
    with open(f"v90-{symbol}.json","w") as f: json.dump({"symbol":symbol,"exploratory_only":True,"phase":1,"results":report},f)
if __name__=="__main__": main(sys.argv[1])
