"""Offline management experiment; unchanged entry generators."""
import json,sys
from bisect import bisect_left
from research_v86 import load,stamp
from research_v83 import signals
from research_v85 import improved
from research_v88 import structural
from research_v87 import summarize

POLICIES=("fixed","be1","partial25","partial50","partial50_be","trail1")
def trade(rows,times,funding,ft,i,side,stop,rr,hold,policy):
    entry=rows[i][1]; risk=side*(entry-stop)
    target=entry+side*rr*risk
    remaining=1.; gross=cost=fund=0.; done=False; best=0.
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
        if side*(favorable-target)>=0:
            if not done and policy.startswith("partial"):
                size=.25 if policy=="partial25" else .5
                close(entry+side*risk,size)
            close(target,remaining); reason="TP"; break
        # Partial fills at 1R; stop changes take effect next candle.
        if not done and side*(favorable-entry)>=risk:
            if policy.startswith("partial"):
                close(entry+side*risk,.25 if policy=="partial25" else .5)
            if policy in ("be1","partial50_be"): stop=entry
            done=True
        best=max(best,side*(favorable-entry)/risk)
        if policy=="trail1" and best>=1:
            stop=entry+side*max(0,best-1)*risk
    else:
        close(rows[j][4],remaining); reason="TIMEOUT"
    return j,dict(exit_time=times[j]+60,gross_R=gross,funding_R=fund,cost_unit_R=cost,reason=reason)

def replay(rows,times,funding,ft,events,rr,hours,start,end,policy):
    result=[]; next_i=0; hold=hours*60
    for t,side,stop,_,_ in events:
        if not start<=t<end: continue
        i=bisect_left(times,t)
        if i<next_i or i+hold>len(rows) or times[i+hold-1]>=end: continue
        entry=rows[i][1]
        if not .003<=side*(entry-stop)/entry<=.02: continue
        j,x=trade(rows,times,funding,ft,i,side,stop,rr,hold,policy)
        result.append(x); next_i=j+1
    return result

def main(symbol):
    rows,funding=load(symbol); times=[b[0] for b in rows]; ft=[x[0] for x in funding]
    report=[]
    for version,events in (("baseline",sorted(signals(rows))),("improved",sorted(improved(rows))),("structural",sorted(structural(rows)))):
        for mode in "ABCD":
            for aligned in (True,False):
                for side in (1,-1):
                    ev=[e for e in events if (e[1],e[3],e[4])==(side,mode,aligned)]
                    for rr in (2,3,5):
                        for hours in (4,24):
                            for year in (2023,2024,2025):
                                for policy in POLICIES:
                                    t=replay(rows,times,funding,ft,ev,rr,hours,stamp(year,11),stamp(year+1,11),policy)
                                    report.append(dict(symbol=symbol,version=version,mode=mode,aligned=aligned,side=side,rr=rr,hours=hours,year=year,policy=policy,metrics=summarize(t)))
    with open(f"v89-{symbol}.json","w") as f: json.dump({"exploratory_only":True,"results":report},f)
if __name__=="__main__": main(sys.argv[1])
