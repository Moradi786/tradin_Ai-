"""V8.4: select configurations on development data only, then evaluate locked candidates."""
import json
from itertools import product
from run_v83 import download, stamp
from research_v83 import signals
from bisect import bisect_left

def outcomes(rows, events, rr, cost, min_stop, max_stop, mode, aligned, start, end):
    times=[b[0] for b in rows]
    trades=[]; next_i=0
    for t,side,stop,kind,trend in events:
        if kind!=mode or trend!=aligned or not start<=t<end: continue
        i=bisect_left(times,t)
        if i<next_i or i+239>=len(rows) or times[i+239]>=end: continue
        entry=rows[i][1]; risk=side*(entry-stop)
        if not min_stop<=risk/entry<=max_stop or cost*entry/risk>.5: continue
        target=entry+side*rr*risk
        for j in range(i,i+240):
            b=rows[j]
            if (b[3]<=stop if side==1 else b[2]>=stop):
                price=min(stop,b[1]) if side==1 else max(stop,b[1]); reason="SL"; break
            if (b[2]>=target if side==1 else b[3]<=target):
                price=target; reason="TP"; break
        else: price=b[4]; reason="TIMEOUT"
        trades.append((times[j]+60,(side*(price-entry)-cost*entry)/risk,reason))
        next_i=j+1
    return trades

def metrics(trades):
    values=[x[1] for x in sorted(trades)]
    n=len(values); loss=-sum(min(0,x) for x in values)
    equity=peak=1.; dd=0.
    # Sequential normalized risk illustration, not a simultaneous portfolio simulation.
    for x in values:
        equity*=max(0,1+.0025*x); peak=max(peak,equity); dd=max(dd,1-equity/peak)
    return dict(trades=n,mean_R=sum(values)/n if n else None,net_R=sum(values),
        win_rate=sum(x>0 for x in values)/n if n else None,
        profit_factor=sum(max(0,x) for x in values)/loss if loss else None,
        drawdown_pct=100*dd,exit_counts={k:sum(x[2]==k for x in trades) for k in ("TP","SL","TIMEOUT")})

def eligible(m):
    return m["trades"]>=300 and m["mean_R"]>0 and (m["profit_factor"] or 0)>=1.5 and m["drawdown_pct"]<15

def main():
    data={}
    for symbol in ("BTCUSDT","ETHUSDT","SOLUSDT","BCHUSDT"):
        rows=download(symbol); data[symbol]=(rows,sorted(signals(rows)))
    def assess(config,start,end,cost):
        per={s:outcomes(r,e,cost=cost,start=start,end=end,**config) for s,(r,e) in data.items()}
        return dict(combined=metrics([t for ts in per.values() for t in ts]),symbols={s:metrics(ts) for s,ts in per.items()})
    results=[]
    for mode,rr,aligned,bounds in product("ABCD",(2,3,5),(True,False),((.003,.01),(.005,.02),(.003,.02))):
        config=dict(mode=mode,rr=rr,aligned=aligned,min_stop=bounds[0],max_stop=bounds[1])
        dev=assess(config,stamp(2025,11),stamp(2026,8),.002)
        results.append(dict(config=config,development=dev))
    qualified=[x for x in results if eligible(x["development"]["combined"])]
    qualified.sort(key=lambda x:x["development"]["combined"]["mean_R"],reverse=True)
    # Lock one candidate before examining holdout. No fallback selection on holdout.
    selected=qualified[0] if qualified else None
    if selected:
        selected["holdout"]=assess(selected["config"],stamp(2026,8),stamp(2026,11),.002)
        selected["stress"]=assess(selected["config"],stamp(2026,8),stamp(2026,11),.003)
    report=dict(configurations=len(results),qualified=len(qualified),selected=selected,results=results,
        note="Previously examined V8.3 holdout is not pristine; fresh forward validation required. Funding not modeled.")
    with open("v84_results.json","w") as f: json.dump(report,f,indent=2)
    print(json.dumps(dict(configurations=len(results),qualified=len(qualified),selected=selected)))
if __name__=="__main__": main()
