import json,glob,random,sys
from collections import defaultdict
from research_v95 import net

def portfolio(trades,cost=.003,risk=.0025,max_open=4):
    equity=1.; peak=1.; dd=0.; active=[]; accepted=[]; skipped=0
    def settle(until):
        nonlocal equity,peak,dd
        for end,amount,symbol in sorted(active):
            if end<=until:
                equity+=amount; peak=max(peak,equity); dd=max(dd,1-equity/peak)
        active[:]=[a for a in active if a[0]>until]
    for t in sorted(trades,key=lambda t:(t["entry_time"],t["symbol"])):
        settle(t["entry_time"])
        if equity<=0 or len(active)>=max_open or any(a[2]==t["symbol"] for a in active):
            skipped+=1; continue
        pnl=equity*risk*net(t,cost)
        active.append((t["exit_time"],pnl,t["symbol"]))
        accepted.append(dict(**t,pnl=pnl))
    settle(float("inf"))
    return dict(return_pct=100*(equity-1),realized_drawdown_pct=100*dd,accepted=len(accepted),skipped=skipped),accepted

def bootstrap(trades,iterations=2000):
    if not trades: return None
    daily=defaultdict(float)
    for t in trades: daily[t["exit_time"]//86400]+=t["pnl"]
    days=[daily[d] for d in range(min(daily),max(daily)+1)]
    rng=random.Random(95); outcomes=[]; drawdowns=[]
    for _ in range(iterations):
        sample=[]
        while len(sample)<len(days):
            i=rng.randrange(len(days))
            sample.extend(days[(i+j)%len(days)] for j in range(7))
        eq=peak=1.; dd=0.
        for p in sample[:len(days)]:
            eq+=p; peak=max(peak,eq); dd=max(dd,1-eq/peak)
        outcomes.append(100*(eq-1)); drawdowns.append(100*dd)
    outcomes.sort(); drawdowns.sort()
    return dict(return_p05=outcomes[int(.05*iterations)],return_median=outcomes[iterations//2],drawdown_p95=drawdowns[int(.95*iterations)],loss_probability=sum(x<0 for x in outcomes)/iterations)

def main():
    files=glob.glob("**/v95-*.json",recursive=True)
    data=[json.load(open(p)) for p in files]
    if len({d["symbol"] for d in data})!=20 or len(data)!=20: raise ValueError("Expected 20 distinct symbol reports")
    trades=[t for d in data for t in d["trades"]]
    report={}
    for c in (.002,.003,.004,.006):
        result,accepted=portfolio(trades,c)
        report[str(c)]=dict(**result,bootstrap=bootstrap(accepted))
    with open("portfolio-v95.json","w") as f: json.dump(dict(retrospective=True,scenarios=report,folds=[dict(symbol=d["symbol"],folds=d["folds"]) for d in data]),f)
if __name__=="__main__": main()
