"""Bybit daily trade archive parser. Research only until independently reconciled."""
import csv, gzip, math, re, urllib.request
from datetime import datetime, timezone

def aggregate_day(stream,symbol,start):
    totals={}
    for row in csv.DictReader(stream):
        if row["symbol"]!=symbol: raise ValueError("wrong symbol")
        t=float(row["timestamp"]); p=float(row["price"]); size=float(row["size"])
        side=row["side"]
        if not all(math.isfinite(x) for x in (t,p,size)) or not start<=t<start+86400 or p<=0 or size<=0 or side not in ("Buy","Sell"):
            raise ValueError("invalid archive trade")
        minute=int(t//60)*60
        q=p*size
        a=totals.setdefault(minute,[0.,0.,0])
        a[0]+=q; a[1]+=q if side=="Buy" else -q; a[2]+=1
    return totals

def download_day(symbol,start):
    if not re.fullmatch(r"[A-Z0-9]+USDT",symbol) or start%86400: raise ValueError("invalid archive request")
    if start+86400>datetime.now(timezone.utc).timestamp(): raise ValueError("day not closed")
    date=datetime.fromtimestamp(start,timezone.utc).strftime("%Y-%m-%d")
    url=f"https://public.bybit.com/trading/{symbol}/{symbol}{date}.csv.gz"
    import io
    with urllib.request.urlopen(url,timeout=30) as response:
        with gzip.GzipFile(fileobj=response) as gz:
            with io.TextIOWrapper(gz,encoding="utf-8-sig",newline="") as stream:
                return aggregate_day(stream,symbol,start)
