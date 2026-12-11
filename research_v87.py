"""Offline diagnostic replay; all signal variants preserved."""
import json,sys
from bisect import bisect_left
from research_v86 import load,stamp
from research_v83 import signals
from research_v85 import improved
from research_v84 import metrics

def replay(rows,events,funding,rr,hours,start,end):
    times=[b[0] for b in rows]; ft=[x[0] for x in funding]
    next_i=0; result=[]; hold=hours*60
    for t,side,stop,mode,aligned in events:
        if not start<=t<end: continue
        i=bisect_left(times,t)
        if i<next_i or i+hold>len(rows) or times[i+hold-1]>=end: continue
        entry=rows[i][1]; risk=side*(entry-stop)
        if not .003<=risk/entry<=.02: continue
        target=entry+side*rr*risk
        mfe=mae=0.
        for j in range(i,i+hold):
            b=rows[j]
            # Exit-bar excursions are censored: OHLC cannot establish intrabar order.
            if (b[3]<=stop if side==1 else b[2]>=stop):
                price=min(stop,b[1]) if side==1 else max(stop,b[1]); reason="SL"; break
            if (b[2]>=target if side==1 else b[3]<=target):
                price=target; reason="TP"; break
            mfe=max(mfe,side*((b[2] if side==1 else b[3])-entry)/risk)
            mae=max(mae,-side*((b[3] if side==1 else b[2])-entry)/risk)
        else: price=b[4]; reason="TIMEOUT"
        funding_r=sum(side*rate*rows[bisect_left(times,ts)][1]/risk for ts,rate in funding[bisect_left(ft,t+1):bisect_left(ft,times[j])])
        gross=side*(price-entry)/risk
        unit_cost=(entry+price)/(2*risk)
        result.append(dict(entry_time=t,exit_time=times[j]+60,side=side,entry=entry,stop=stop,target=target,exit_price=price,reason=reason,gross_R=gross,funding_R=funding_r,cost_unit_R=unit_cost,mfe_R=mfe,mae_R=mae,minutes=j-i+1))
        next_i=j+1
    return result

def summarize(trades):
    return {str(c):metrics([(t["exit_time"],t["gross_R"]-t["funding_R"]-c*t["cost_unit_R"],t["reason"]) for t in trades]) for c in (0,.002,.003)}

def main(symbol):
    rows,funding=load(symbol)
    report=[]; detail=[]
    periods=[("year1",stamp(2023,11),stamp(2024,11)),("year2",stamp(2024,11),stamp(2025,11)),("year3",stamp(2025,11),stamp(2026,11))]
    for version,events in (("baseline",sorted(signals(rows))),("improved",sorted(improved(rows)))):
        for mode in "ABCD":
            for aligned in (True,False):
                for side in (1,-1):
                    ev=[e for e in events if e[1]==side and e[3]==mode and e[4]==aligned]
                    for rr in (2,3,5):
                        for hours in (1,4,12,24):
                            for period,start,end in periods:
                                trades=replay(rows,ev,funding,rr,hours,start,end)
                                config=dict(symbol=symbol,version=version,mode=mode,aligned=aligned,side=side,rr=rr,hours=hours,period=period)
                                report.append(dict(**config,metrics=summarize(trades)))
                                detail.extend(dict(**config,**t) for t in trades)
    with open(f"v87-{symbol}.json","w") as f: json.dump({"exploratory_only":True,"results":report},f)
    with open(f"v87-trades-{symbol}.jsonl","w") as f:
        for t in detail: f.write(json.dumps(t)+"\n")
if __name__=="__main__": main(sys.argv[1])
