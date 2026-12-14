import json,glob,collections
from v99_three_year import metrics
data=[json.load(open(p)) for p in glob.glob("results/**/*.json",recursive=True)]
assert len(data)==60 and len({(d["symbol"],d["year"]) for d in data})==60
def report(trades):
    groups=collections.defaultdict(float)
    for t in trades: groups[t["settlement"]]+=t["net_r"]
    m=metrics([t["net_r"] for t in trades])
    m["max_drawdown_r"]=metrics([groups[k] for k in sorted(groups)])["max_drawdown_r"]
    return m
out={}
for model in ("G","F"):
    out[model]={}
    for year in (2023,2024,2025):
        current=[t for d in data if d["year"]==year for t in d["trades"] if t["model"]==model]
        prev=[d for d in data if d["year"]==year-1]
        selected={d["symbol"] for d in prev if d["metrics"][model]["net_r"]>0 and d["metrics"][model]["trades"]>=3}
        out[model][year]={"all":report(current),"regimes":{r:report([t for t in current if t["regime"]==r]) for r in ("bull","bear","range")},"walk_forward":report([t for t in current if t["symbol"] in selected]) if prev else None,"selected":sorted(selected)}
    out[model]["all_years"]=report([t for d in data for t in d["trades"] if t["model"]==model])
print(json.dumps(out,indent=2,allow_nan=False))
with open("portfolio.json","w") as f: json.dump(out,f,indent=2,allow_nan=False)
