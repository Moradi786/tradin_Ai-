"""Historical OI only; missing archives remain missing."""
import csv,io,zipfile,hashlib,urllib.request,urllib.error,datetime,math

def load_day(symbol,day):
    name=f"{symbol}-metrics-{day}.zip"
    url=f"https://data.binance.vision/data/futures/um/daily/metrics/{symbol}/{name}"
    try:
        with urllib.request.urlopen(url,timeout=30) as r: raw=r.read()
        with urllib.request.urlopen(url+".CHECKSUM",timeout=30) as r: expected=r.read().decode().split()[0]
    except urllib.error.HTTPError as e:
        if e.code==404: return {}
        raise
    if hashlib.sha256(raw).hexdigest()!=expected: raise ValueError("OI checksum mismatch")
    out={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        with z.open(z.namelist()[0]) as f:
            for row in csv.DictReader(io.TextIOWrapper(f)):
                if row["symbol"]!=symbol: raise ValueError("wrong symbol")
                t=int(datetime.datetime.fromisoformat(row["create_time"]).replace(tzinfo=datetime.timezone.utc).timestamp())
                v=float(row["sum_open_interest"])
                if not math.isfinite(v) or v<=0 or t in out: raise ValueError("invalid OI")
                out[t]=v
    return out
