import json,glob,sys,zipfile
from collections import defaultdict
from portfolio_v95 import portfolio,bootstrap
from research_v95 import net
KEYS={m:("revised",60,15,m,-1,"all","market") for m in "GFC"}
KEYS["B"]=("legacy",60,15,"B",-1,"bull","market")

def main():
    groups=defaultdict(list); seen=set()
    for p in glob.glob(sys.argv[1]+"/**/v97-*.json",recursive=True)+glob.glob(sys.argv[1]+"/**/v97-*.zip",recursive=True):
        if p.endswith(".zip"):
            with zipfile.ZipFile(p) as z: d=json.loads(z.read(z.namelist()[0]))
        else:
            with open(p) as f: d=json.load(f)
        symbol=d["symbol"]
        if symbol in seen: raise ValueError("Duplicate symbol")
        seen.add(symbol)
        for row in d["results"]:
            key=tuple(row["config"])
            if key not in KEYS.values(): continue
            groups[key[3]].extend(dict(**t,symbol=symbol,fold=row["fold"],model=key[3]) for t in row["trades"])
    if len(seen)!=20: raise ValueError("Expected 20 symbols")
    report={}
    for m,key in KEYS.items():
        ts=groups[m]; scenarios={}
        for cost in (.002,.003,.004,.006):
            result,accepted=portfolio(ts,cost)
            by_symbol=defaultdict(float); by_fold=defaultdict(float)
            for t in accepted:
                by_symbol[t["symbol"]]+=t["pnl"]
                by_fold[t["fold"]]+=t["pnl"]
            scenarios[str(cost)]=dict(**result,bootstrap=bootstrap(accepted,10000),symbol_pnl=dict(by_symbol),fold_pnl=dict(by_fold))
        report[m]=dict(config=key,trades=len(ts),net_R=sum(net(t) for t in ts),scenarios=scenarios)
    with open("validation-v98.json","w") as f: json.dump(dict(retrospective=True,models=report),f)
if __name__=="__main__": main()
