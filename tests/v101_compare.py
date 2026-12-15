"""Paired offline replays using the same archived V99 setups for all versions."""
import datetime,glob,json,sys
import numpy as np
from v100_candidates import SCENARIOS
from v100_portfolio import replay
from v101_rules import PLANS,choose,select
from v99_shadow import SYMBOLS


def stamp(date):
    return int(datetime.datetime.fromisoformat(date).replace(tzinfo=datetime.timezone.utc).timestamp())


def load(period):
    folder,start,end,exclude=period
    expected={s+"USDT" for s in SYMBOLS-exclude}
    data={}; bars={}; funding={}
    for path in sorted(glob.glob(folder+"/**/*USDT.json",recursive=True)):
        with open(path) as src: d=json.load(src)
        s=d["symbol"]
        if s in data: raise ValueError("duplicate symbol")
        data[s]=d
        with np.load(path[:-5]+".npz") as f: bars[s]=f["bars"]
        funding[s]={int(k):v for k,v in d["funding"].items()}
    if set(data)!=expected: raise ValueError("universe mismatch "+str(expected^set(data)))
    offset=169*60
    count=(stamp(end)-stamp(start))//60
    if any(b.shape!=(offset+count,4) for b in bars.values()): raise ValueError("coverage")
    return data,bars,funding,offset,count,stamp(start)


def simulate(dataset,mode,plan,fee,slip):
    data,bars,funding,offset,count,start=dataset
    symbols=sorted(data)
    events={}; regimes={}
    for s in symbols:
        for key,(base,filtered,ctx) in data[s]["signals"].items():
            t=int(key)
            if mode=="V101":
                n=offset+(t-start)//60-1
                t+=300
                if t>=start+60*count: continue
                picks=select(base,ctx,bars[s],n,plan)
                regimes[s,t]=ctx["regime"]
            else:
                picks=base if mode=="V99" else filtered
            if picks: events.setdefault(t,[]).extend(picks)

    def policy(s,t,model):
        return PLANS[plan][1 if regimes[s,t]=="range" else 2],.30

    def stream():
        for i in range(count):
            t=start+i*60; n=offset+i
            cs=events.get(t,())
            returns={}
            if cs:
                returns={s:{k:float(bars[s][n-2-k*60,3]/bars[s][n-62-k*60,3]-1)
                            for k in range(167)} for s in symbols}
            yield t,{s:bars[s][n] for s in symbols},{s:funding[s][t] for s in symbols if t in funding[s]},cs,returns

    r=replay(stream(),fee=fee,slip=slip,liquidate=True,policy=policy if mode=="V101" else None)
    if len(r.pop("marks"))!=count: raise ValueError("incomplete replay")
    r["closed_count"]=len(r.pop("closed"))
    if abs(r["equity"]-10000-r["gross_profit"]+r["gross_loss"])>1e-5:
        raise ValueError("P&L mismatch")
    r.update(mode=mode,plan=plan,fee=fee,slip=slip,candidates=sum(map(len,events.values())))
    print("METRIC",json.dumps(r,allow_nan=False),flush=True)
    return r


DEV=("development","2026-01-01","2026-12-01",set())
TEST=("holdout","2022-01-01","2023-01-01",{"APT","ARB","OP","XRP","SOL","NEAR","TRX","LTC","FIL"})


def run():
    dev=load(DEV)
    trials=[simulate(dev,"V101",p,*SCENARIOS[2]) for p in PLANS]
    plan=choose(trials)
    print("LOCKED",plan,flush=True)
    report=dict(plan=plan,trials=trials,periods=[])
    for period in (DEV,TEST):
        dataset=dev if period==DEV else load(period)
        results=[]
        for fee,slip in SCENARIOS:
            for mode in ("V99","V100","V101"):
                results.append(simulate(dataset,mode,plan if mode=="V101" else None,fee,slip))
        report["periods"].append(dict(name=period[0],start=period[1],end_exclusive=period[2],
            coverage={s:d["coverage"] for s,d in dataset[0].items()},results=results))
    with open("v101-report.json","w") as out: json.dump(report,out,indent=2,allow_nan=False)


if __name__=="__main__": run()
