"""Fixed 2025 sample; next-minute entry, 72h non-overlap per symbol/model."""
import csv,io,zipfile,hashlib,urllib.request,datetime,json,math,sys
from v99_shadow import detect,evaluate,SYMBOLS
BASE="https://data.binance.vision/data/futures/um/monthly"
def archive(symbol,kind,month):
    suffix="1m/" if kind=="klines" else ""
    name=f"{symbol}-{'1m-' if suffix else 'fundingRate-'}{month}.zip"
    url=f"{BASE}/{kind}/{symbol}/{suffix}{name}"
    with urllib.request.urlopen(url,timeout=90) as r: raw=r.read()
    with urllib.request.urlopen(url+".CHECKSUM",timeout=30) as r: checksum=r.read().decode().split()[0]
    if hashlib.sha256(raw).hexdigest()!=checksum: raise ValueError("checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        with z.open(z.namelist()[0]) as f:
            yield from csv.reader(io.TextIOWrapper(f))
def metrics(values):
    gains=sum(x for x in values if x>0); losses=-sum(x for x in values if x<0)
    equity=peak=dd=0.
    for x in values:
        equity+=x; peak=max(peak,equity); dd=max(dd,peak-equity)
    return dict(trades=len(values),net_r=sum(values),win_rate=sum(x>0 for x in values)/len(values) if values else None,profit_factor=gains/losses if losses else None,max_drawdown_r=dd)
def run(symbol,year):
    rows=[]; funding={}
    months=[f"{year-1}-12"]+[f"{year}-{m:02}" for m in range(1,13)]+[f"{year+1}-01"]
    if symbol=="ARBUSDT" and year==2023:
        months=months[3:]  # March listing; never fill pre-listing data
    for month in months:
        for x in archive(symbol,"klines",month):
            if not x[0].isdigit(): continue
            q=float(x[7]); rows.append((int(x[0])//1000,*map(float,x[1:5]),q,2*float(x[10])-q))
        for x in archive(symbol,"fundingRate",month):
            if not x[0].isdigit(): continue
            t=int(x[0])//1000
            rate=float(x[2])
            if not math.isfinite(rate) or t%60 or t in funding: raise ValueError("invalid funding")
            funding[t]=rate
    if not funding or any(b[0]-a[0]!=60 for a,b in zip(rows,rows[1:])): raise ValueError("missing data")
    start=int(datetime.datetime(year,1,1,tzinfo=datetime.timezone.utc).timestamp())
    end=int(datetime.datetime(year+1,1,1,tzinfo=datetime.timezone.utc).timestamp())
    if symbol=="ARBUSDT" and year==2023:
        start=max(start,((rows[0][0]+18000*60+3599)//3600)*3600)
    if rows[0][0]>start-18000*60 or rows[-1][0]<end+4320*60: raise ValueError("incomplete window")
    if any(b-a>8*3600 for a,b in zip(sorted(funding),sorted(funding)[1:])): raise ValueError("funding gap")
    trades=[]; blocked={}; signals={"G":0,"F":0}; skipped={"G":0,"F":0}
    for t in range(start,end,3600):
        n=(t-rows[0][0])//60
        window=rows[n-18000:n]
        for model,_,ref,stop in detect([r[:5] for r in window],[r[5:] for r in window]):
            signals[model]+=1
            if t<blocked.get(model,0): continue
            outcome=evaluate(rows[n+1:n+4321],stop,funding)
            blocked[model]=t+4321*60
            if outcome[2] is None: skipped[model]+=1; continue
            trend=window[-1][4]/window[0][4]-1
            regime="unknown" if trend is None else "bull" if trend>.05 else "bear" if trend<-.05 else "range"
            trades.append(dict(regime=regime,symbol=symbol,model=model,setup=t,settlement=t+4321*60,net_r=outcome[2],funding_r=outcome[4],cost_r=outcome[5],result=outcome[0]))
    return dict(symbol=symbol,coverage_start=start,signals=signals,skipped=skipped,trades=trades,metrics={m:metrics([x["net_r"] for x in trades if x["model"]==m]) for m in ("G","F")})
if __name__=="__main__":
    symbol=sys.argv[1]
    if symbol[:-4] not in SYMBOLS: raise ValueError("unknown symbol")
    year=int(sys.argv[2])
    result=run(symbol,year)
    result["year"]=year
    with open(f"{symbol}-{year}.json","w") as f: json.dump(result,f,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k!="trades"}),flush=True)
