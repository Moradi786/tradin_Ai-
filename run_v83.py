import csv,io,json,hashlib,zipfile
from urllib.request import urlopen
from datetime import datetime,timezone
from research_v83 import signals,evaluate

def stamp(y,m):
    return int(datetime(y,m,1,tzinfo=timezone.utc).timestamp())

def download(symbol):
    rows=[]
    for y,m in [(2025,11),(2025,12)]+[(2026,m) for m in range(1,11)]:
        url=f"https://data.binance.vision/data/futures/um/monthly/klines/{symbol}/1m/{symbol}-1m-{y}-{m:02}.zip"
        with urlopen(url,timeout=90) as f: data=f.read()
        with urlopen(url+".CHECKSUM",timeout=90) as f: expected=f.read().decode().split()[0]
        if hashlib.sha256(data).hexdigest()!=expected: raise ValueError(url)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            with z.open(z.namelist()[0]) as f:
                rows.extend((int(r[0])//1000,*map(float,r[1:5])) for r in csv.reader(io.TextIOWrapper(f)) if r and r[0].isdigit())
    rows.sort()
    start,end=stamp(2025,11),stamp(2026,11)
    if len(rows)!=(end-start)//60 or any(b[0]!=start+i*60 for i,b in enumerate(rows)): raise ValueError("Incomplete history "+symbol)
    return rows

def main():
    report=[]
    for symbol in ("BTCUSDT","ETHUSDT","SOLUSDT","BCHUSDT"):
        rows=download(symbol); events=list(signals(rows))
        for mode in "ABCD":
            for rr in (2,3,5):
                for aligned in (True,False):
                    for period,start,end in (("development",stamp(2025,11),stamp(2026,8)),("holdout",stamp(2026,8),stamp(2026,11))):
                        report.append(dict(symbol=symbol,mode=mode,rr=rr,aligned=aligned,period=period,**evaluate(rows,events,mode,rr,aligned,start,end)))
        print(symbol,len(rows),len(events),flush=True)
    with open("v83_results.json","w") as f: json.dump(report,f,indent=2)
    print(json.dumps(report))
if __name__=="__main__": main()
