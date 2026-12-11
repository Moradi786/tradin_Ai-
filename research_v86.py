"""Offline research. Preserve V8.3 and V8.5 signals unchanged."""
import csv,io,json,hashlib,zipfile,math
from urllib.request import urlopen
from bisect import bisect_left
from datetime import datetime,timezone
from research_v83 import signals
from research_v85 import improved
from research_v84 import metrics

def stamp(y,m):
    return int(datetime(y,m,1,tzinfo=timezone.utc).timestamp())

MONTHS=[(y,m) for y in range(2023,2027) for m in range(1,13) if (2023,11)<=(y,m)<(2026,11)]
SYMBOLS=("BTCUSDT","ETHUSDT","SOLUSDT","BCHUSDT","BNBUSDT","XRPUSDT","ADAUSDT","DOGEUSDT","LINKUSDT","LTCUSDT","AVAXUSDT","DOTUSDT","TRXUSDT","ATOMUSDT","ETCUSDT","NEARUSDT","FILUSDT","APTUSDT","OPUSDT","ARBUSDT")

def archive(url):
    with urlopen(url,timeout=90) as f: data=f.read()
    with urlopen(url+".CHECKSUM",timeout=90) as f: expected=f.read().decode().split()[0]
    if hashlib.sha256(data).hexdigest()!=expected: raise ValueError("checksum "+url)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        with z.open(z.namelist()[0]) as f: return list(csv.reader(io.TextIOWrapper(f)))

def load(symbol):
    rows=[]; funding=[]
    base="https://data.binance.vision/data/futures/um/monthly"
    for y,m in MONTHS:
        suffix=f"{y}-{m:02}.zip"
        for r in archive(f"{base}/klines/{symbol}/1m/{symbol}-1m-{suffix}"):
            if r and r[0].isdigit():
                b=(int(r[0])//1000,*map(float,r[1:5]))
                if not all(math.isfinite(x) and x>0 for x in b[1:]) or not b[3]<=min(b[1],b[4])<=max(b[1],b[4])<=b[2]: raise ValueError("invalid OHLC")
                rows.append(b)
        for r in archive(f"{base}/fundingRate/{symbol}/{symbol}-fundingRate-{suffix}"):
            if r and r[0].isdigit():
                rate=float(r[2])
                if not math.isfinite(rate): raise ValueError("invalid funding")
                funding.append((int(r[0])//1000,rate))
    start,end=stamp(2023,11),stamp(2026,11)
    rows.sort(); funding.sort()
    if len(rows)!=(end-start)//60 or any(b[0]!=start+i*60 for i,b in enumerate(rows)): raise ValueError("incomplete candles")
    if not funding or funding[0][0]-start>86400 or end-funding[-1][0]>86400 or any(not 0<b[0]-a[0]<=86400 for a,b in zip(funding,funding[1:])): raise ValueError("incomplete funding")
    return rows,funding

def replay(rows,events,funding,rr,mode,aligned,side,start,end,cost):
    times=[b[0] for b in rows]; ft=[x[0] for x in funding]
    result=[]; next_i=0
    for t,d,stop,k,a in events:
        if (d,k,a)!=(side,mode,aligned) or not start<=t<end: continue
        i=bisect_left(times,t)
        if i<next_i or i+239>=len(rows) or times[i+239]>=end: continue
        entry=rows[i][1]; risk=side*(entry-stop)
        if not .003<=risk/entry<=.02 or cost*entry/risk>.5: continue
        target=entry+side*rr*risk
        for j in range(i,i+240):
            b=rows[j]
            if (b[3]<=stop if side==1 else b[2]>=stop):
                price=min(stop,b[1]) if side==1 else max(stop,b[1]); reason="SL"; break
            if (b[2]>=target if side==1 else b[3]<=target):
                price=target; reason="TP"; break
        else: price=b[4]; reason="TIMEOUT"
        # Approximate funding notional with minute open; exclude entry/exit boundary ambiguity.
        payment=sum(side*rate*rows[bisect_left(times,ts)][1] for ts,rate in funding[bisect_left(ft,t+1):bisect_left(ft,times[j])])
        net=(side*(price-entry)-cost*(entry+price)/2-payment)/risk
        result.append((times[j]+60,net,reason)); next_i=j+1
    return result

def main(symbol):
    rows,funding=load(symbol)
    report=[]
    for version,events in (("baseline",sorted(signals(rows))),("improved",sorted(improved(rows)))):
        for mode in "ABCD":
            for rr in (2,3,5):
                for aligned in (True,False):
                    for side in (1,-1):
                        for period,start,end in (("older",stamp(2023,11),stamp(2025,11)),("previously_seen",stamp(2025,11),stamp(2026,11))):
                            for cost in (.002,.003):
                                trades=replay(rows,events,funding,rr,mode,aligned,side,start,end,cost)
                                report.append(dict(symbol=symbol,version=version,mode=mode,rr=rr,aligned=aligned,side=side,period=period,cost=cost,**metrics(trades)))
    with open(f"v86-{symbol}.json","w") as f: json.dump({"research_only":True,"funding_approximate":True,"results":report},f)
if __name__=="__main__":
    import sys
    main(sys.argv[1])
