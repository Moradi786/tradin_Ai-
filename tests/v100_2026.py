import sys,json,datetime,math,glob
import numpy as np
from v99_three_year import archive
from v99_shadow import SYMBOLS
from v100_candidates import candidates,SCENARIOS
from v100_oi_archive import load_day
from v100_portfolio import replay

def ts(s): return int(datetime.datetime.fromisoformat(s).replace(tzinfo=datetime.timezone.utc).timestamp())
START=ts("2026-01-01")
END=ts("2026-12-01")
def prepare(symbol):
    rows=[]; funding={}
    for month in ["2025-12"]+[f"2026-{m:02}" for m in range(1,12)]:
        for x in archive(symbol,"klines",month):
            if x[0].isdigit():
                q=float(x[7]); rows.append((int(x[0])//1000,*map(float,x[1:5]),q,2*float(x[10])-q))
        for x in archive(symbol,"fundingRate",month):
            if x[0].isdigit():
                t=int(x[0])//1000; v=float(x[2])
                if t in funding or not math.isfinite(v): raise ValueError("invalid funding")
                funding[t]=v
    if not rows or rows[0][0]>START-18000*60 or rows[-1][0]!=END-60 or any(b[0]-a[0]!=60 for a,b in zip(rows,rows[1:])): raise ValueError("price coverage")
    ft=sorted(funding)
    if not ft or ft[0]>START or ft[-1]<END-28800 or any(b-a>28800 for a,b in zip(ft,ft[1:])): raise ValueError("funding coverage")
    from v99_shadow import detect
    signals={}; oi_cache={}; coverage=[0,0]
    for t in range(START,END-60,3600):
        n=(t-rows[0][0])//60; w=rows[n-18000:n]
        if not detect([r[:5] for r in w],[r[5:] for r in w]): continue
        oi={}
        for stamp in (t-86400,t-1):
            day=datetime.datetime.fromtimestamp(stamp,datetime.timezone.utc).date().isoformat()
            if day not in oi_cache: oi_cache[day]=load_day(symbol,day)
            oi.update(oi_cache[day])
        b,f,context=candidates(symbol,w,funding,oi)
        coverage[0]+=1; coverage[1]+=context["oi_change"] is not None
        signals[str(t+60)]=[b,f,context]
    offset=(START-169*3600-rows[0][0])//60
    np.savez_compressed(symbol+".npz",bars=np.asarray([r[1:5] for r in rows[offset:]],dtype=np.float64))
    with open(symbol+".json","w") as f: json.dump(dict(symbol=symbol,funding=funding,signals=signals,coverage=coverage),f,allow_nan=False)

def report():
    data={}; bars={}
    for path in glob.glob("results/**/*.json",recursive=True):
        d=json.load(open(path)); s=d["symbol"]
        if s in data: raise ValueError("duplicate symbol")
        data[s]=d; bars[s]=np.load(path[:-5]+".npz")["bars"]
    if set(data)!={s+"USDT" for s in SYMBOLS}: raise ValueError("incomplete universe")
    symbols=sorted(data); offset=169*60; count=(END-START)//60
    if any(len(b)!=offset+count for b in bars.values()): raise ValueError("bad array length")
    fund={s:{int(k):v for k,v in d["funding"].items()} for s,d in data.items()}
    def stream(mode):
        returns={}
        for i in range(count):
            t=START+i*60; n=offset+i
            cs=[c for s in symbols for c in data[s]["signals"].get(str(t),[[],[]])[mode]]
            if cs:
                returns={s:{k:float(bars[s][n-2-k*60,3]/bars[s][n-62-k*60,3]-1) for k in range(167)} for s in symbols}
            yield t,{s:bars[s][n] for s in symbols},{s:fund[s][t] for s in symbols if t in fund[s]},cs,returns
    out={"coverage":{s:d["coverage"] for s,d in data.items()},"period":["2026-01-01","2026-12-01"],"results":[]}
    for fee,slip in SCENARIOS:
        for mode in (0,1):
            r=replay(stream(mode),fee=fee,slip=slip)
            r.pop("marks"); r["closed_count"]=len(r.pop("closed"))
            out["results"].append(dict(mode=["unfiltered_GF","V100"][mode],fee=fee,slip=slip,**r))
    with open("v100-report.json","w") as f: json.dump(out,f,indent=2,allow_nan=False)
    print(json.dumps(out,allow_nan=False))
if __name__=="__main__":
    report() if sys.argv[1]=="report" else prepare(sys.argv[1])
