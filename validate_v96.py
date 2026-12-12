import glob,json
from collections import defaultdict
from research_v95 import net
from portfolio_v95 import portfolio,bootstrap

def choose(groups):
    eligible=[]
    for key,ts in groups.items():
        values=[net(t) for t in ts]
        if len(ts)<100 or len({t["symbol"] for t in ts})<5: continue
        if sum(values)<=0 or sum(max(0,x) for x in values)<1.2*sum(max(0,-x) for x in values): continue
        eligible.append((sum(values)/len(values),key))
    return max(eligible)[1] if eligible else None

def main():
    files=glob.glob("**/v96-*.json",recursive=True)
    data=[json.load(open(p)) for p in files]
    if len(data)!=40 or len({(d["symbol"],d["version"]) for d in data})!=40: raise ValueError("Expected 40 distinct reports")
    groups=defaultdict(list)
    for d in data:
        for row in d["results"]:
            key=(d["version"],*row["config"])
            groups[row["fold"],key].extend(dict(**t,symbol=d["symbol"]) for t in row["trades"])
    results=[]
    for mode in "ABCDEFGH":
        all_test=[]; folds=[]
        for fold in range(2,6):
            train=defaultdict(list)
            for (f,key),ts in groups.items():
                if f in (fold-2,fold-1) and key[3]==mode: train[key].extend(ts)
            key=choose(train)
            test=groups.get((fold,key),[])
            folds.append(dict(fold=fold,selected=key,training_count=len(train.get(key,[])),test_count=len(test),test_net_R=sum(net(t) for t in test)))
            all_test.extend(test)
        scenarios={}
        for cost in (.002,.003,.004,.006):
            result,accepted=portfolio(all_test,cost)
            scenarios[str(cost)]=dict(**result,bootstrap=bootstrap(accepted))
        results.append(dict(mode=mode,folds=folds,scenarios=scenarios))
    with open("validation-v96.json","w") as f: json.dump(dict(retrospective=True,models=results),f)
if __name__=="__main__": main()
