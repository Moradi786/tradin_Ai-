"""Retrospective walk-forward; historical data already explored."""
import json,sys
from bisect import bisect_left,bisect_right
from research_v94 import context,FILTERS
from research_v93 import load_flow,features
from research_v92 import candidates as legacy_candidates
from structure_v96 import candidates as revised_candidates
from research_v91 import structural_entries
from research_v90 import staged
from research_v86 import stamp
from research_v87 import summarize

def replay(rows,times,funding,ft,events,start,end,hours):
    out=[]; next_i=0; hold=hours*60
    for t,side,stop,mode,aligned in events:
        if not start<=t<end: continue
        i=bisect_left(times,t)
        if i<next_i or i+hold>len(rows) or times[i+hold-1]>=end: continue
        entry=rows[i][1]; risk=side*(entry-stop)
        if risk<=0 or .003*entry/risk>.5: continue
        j,x=staged(rows,i,side,stop,hold,funding,ft)
        path=rows[i:j]
        mfe=max([0.]+[side*((b[2] if side==1 else b[3])-entry)/risk for b in path])
        mae=max([0.]+[-side*((b[3] if side==1 else b[2])-entry)/risk for b in path])
        out.append(dict(**x,mfe_R=mfe,mae_R=mae,entry_time=times[i],entry=entry,stop=stop,side=side,targets=[entry+side*risk*r for r in (2,3,5)]))
        next_i=j+1
    return out

def net(t,c=.003):
    return t["gross_R"]-t["funding_R"]-c*t["cost_unit_R"]

def select(training,min_trades=30):
    eligible=[]
    for key,trades in training.items():
        values=[net(t) for t in trades]
        if len(values)<min_trades: continue
        gain=sum(max(0,x) for x in values); loss=sum(max(0,-x) for x in values)
        if sum(values)>0 and gain>=1.2*loss:
            eligible.append((sum(values)/len(values),len(values),key))
    return max(eligible)[2] if eligible else None

def main(symbol,version):
    candidates=legacy_candidates if version=='legacy' else revised_candidates
    rows,flow,funding=load_flow(symbol)
    btc=rows if symbol=="BTCUSDT" else load_flow("BTCUSDT",False)[0]
    times=[b[0] for b in rows]; ft=[x[0] for x in funding]
    configs={}
    for frame in (1,3,5,15,60):
        get=context(rows,flow,btc,frame); pressure=features(rows,flow,btc,frame)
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
            for e in sorted(set(expanded)):
                flags=get(e)
                for name in FILTERS:
                    if name=="control" or name in flags:
                        key=(frame,sweep,e[3],e[1],e[4],name)
                        configs.setdefault(key,[]).append(e)
    # Fixed half-year windows; report every configuration, not just winners.
    report=[]
    boundaries=[stamp(y,m) for y,m in ((2023,11),(2024,5),(2024,11),(2025,5),(2025,11),(2026,5),(2026,11))]
    for key,ev in configs.items():
        for fold,(start,end) in enumerate(zip(boundaries,boundaries[1:])):
            trades=replay(rows,times,funding,ft,ev,start,end,72 if key[0]>=15 else 24)
            if trades:
                report.append(dict(config=key,fold=fold,metrics=summarize(trades),trades=trades))
    with open(f"v96-{version}-{symbol}.json","w") as f: json.dump(dict(symbol=symbol,version=version,retrospective=True,results=report),f)
if __name__=="__main__": main(sys.argv[1],sys.argv[2])
