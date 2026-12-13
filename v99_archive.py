"""Public daily archive; no Binance futures REST requests."""
import csv,io,zipfile,hashlib,datetime,urllib.request,math
def seed(symbol,start,end):
    rows=[]
    day=datetime.datetime.fromtimestamp(start,datetime.timezone.utc).date()
    today=datetime.datetime.now(datetime.timezone.utc).date()
    while day<today:
        name=f"{symbol}-1m-{day.isoformat()}.zip"
        url=f"https://data.binance.vision/data/futures/um/daily/klines/{symbol}/1m/{name}"
        try:
            with urllib.request.urlopen(url,timeout=20) as f: raw=f.read(4_000_000)
            with urllib.request.urlopen(url+".CHECKSUM",timeout=20) as f: checksum=f.read(1024).decode().split()[0]
            if hashlib.sha256(raw).hexdigest()!=checksum: break
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                for x in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))):
                    if not x[0].isdigit(): continue
                    t=int(x[0])//1000
                    if t<start: continue
                    if t>=end: return rows
                    if t!=start+60*len(rows): return rows
                    o,h,l,c=map(float,x[1:5]); q,b=float(x[7]),float(x[10])
                    if not all(math.isfinite(v) for v in (o,h,l,c,q,b)) or not 0<l<=min(o,c)<=max(o,c)<=h or not 0<=b<=q: return rows
                    rows.append((t,o,h,l,c,q,2*b-q))
        except (OSError,ValueError,IndexError,zipfile.BadZipFile): break
        day+=datetime.timedelta(days=1)
    return rows
