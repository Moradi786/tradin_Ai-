"""Opt-in OKX historical research, isolated from certified live signal inputs."""
import asyncio,datetime,io,logging,re,shutil,tempfile,time,urllib.request,urllib.error,zipfile
import tracker,core
from v99_okx_archive import aggregate,reconcile
from v99_okx_history import history
from v99_pressure import paused,archive_lock
log=logging.getLogger(__name__)
def download(symbol,start,factor):
    if not re.fullmatch(r"[A-Z0-9]+USDT",symbol) or start%86400: raise ValueError("invalid request")
    inst=symbol[:-4]+"-USDT-SWAP"
    day=datetime.datetime.fromtimestamp(start,datetime.timezone.utc).date()
    totals={}
    for offset in (0,1):
        date=day+datetime.timedelta(days=offset)
        url=f"https://static.okx.com/cdn/okex/traderecords/trades/daily/{date:%Y%m%d}/{inst}-trades-{date}.zip"
        with tempfile.TemporaryFile() as tmp:
            with urllib.request.urlopen(url,timeout=30) as response:
                remaining=256*1024*1024
                while True:
                    chunk=response.read(65536)
                    if not chunk: break
                    remaining-=len(chunk)
                    if remaining<0: raise ValueError("archive exceeds download limit")
                    tmp.write(chunk)
            with zipfile.ZipFile(tmp) as z:
                names=[n for n in z.infolist() if n.filename.lower().endswith(".csv")]
                if len(names)!=1: raise ValueError("archive CSV count")
                if names[0].file_size>2*1024*1024*1024: raise ValueError(f"archive uncompressed size {names[0].file_size}")
                with z.open(names[0]) as raw:
                    part=aggregate(io.TextIOWrapper(raw,encoding="utf-8-sig"),inst,start,start+86400,factor)
                if totals.keys() & part.keys(): raise ValueError("overlapping archive minutes")
                totals.update(part)
    return totals
async def backfill(symbol,day,factor):
    if paused(): return False
    candles=await history(symbol,day,day+86400,max_pages=6)
    if len(candles)!=1440: return False
    async with archive_lock:
        if paused(): return False
        totals=await asyncio.to_thread(download,symbol,day,factor)
    rows=reconcile(totals,candles,day,day+86400)
    if rows is None: return False
    # Separate provenance; never overwrite live observations or certify signal inputs.
    for i in range(0,len(rows),50):
        batch=rows[i:i+50]
        params=[x for minute,q,d,n in batch for x in (symbol,minute,q,d,n)]
        sql="INSERT OR IGNORE INTO v99_okx_archive_minutes(symbol,minute,quote,delta,trades) VALUES "+",".join(["(?,?,?,?,?)"]*len(batch))
        if await tracker._execute(sql,params) is None: return False
    return True
async def run(symbols):
    retry_after={}
    if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_okx_archive_minutes(symbol TEXT,minute INTEGER,quote REAL,delta REAL,trades INTEGER,PRIMARY KEY(symbol,minute))") is None: return
    while True:
        if paused():
            await asyncio.sleep(60)
            continue
        latest=int(time.time()//86400)*86400-86400
        days=[latest-i*86400 for i in range(14)]
        retry_after={k:v for k,v in retry_after.items() if k[1] in days and v>time.monotonic()}
        data=await core.http_get("https://www.okx.com/api/v5/public/instruments",{"instType":"SWAP"})
        factors={}
        for x in (data or {}).get("data",[]):
            try:
                base=x["instId"].split("-")[0]
                if x["instId"]==base+"-USDT-SWAP" and x["ctValCcy"]==base and x["ctType"]=="linear":
                    factors[base+"USDT"]=float(x["ctVal"])*float(x.get("ctMult") or 1)
            except (KeyError,ValueError,TypeError): continue
        for symbol in sorted(symbols):
            try:
                if symbol not in factors: continue
                for day in days:
                    count=await tracker._execute("SELECT COUNT(*) FROM v99_okx_archive_minutes WHERE symbol=? AND minute>=? AND minute<?",[symbol,day,day+86400])
                    if count and int(count[0][0])==1440: continue
                    key=(symbol,day)
                    if retry_after.get(key,0)>time.monotonic(): continue
                    try:
                        ok=await backfill(symbol,day,factors[symbol])
                    except urllib.error.HTTPError as exc:
                        if exc.code==404:
                            retry_after[key]=time.monotonic()+3600
                            log.info("V99 OKX archive not published or unavailable %s day=%s; retry later",symbol,day)
                        else:
                            retry_after[key]=time.monotonic()+3600
                            log.warning("V99 OKX archive HTTP %s %s day=%s",exc.code,symbol,day)
                        ok=False
                    except Exception:
                        log.exception("V99 OKX archive day unavailable: %s %s",symbol,day)
                        ok=False
                    log.info("V99 OKX archive %s day=%s reconciled and saved=%s",symbol,day,ok)
                    # An unpublished recent day must not block older history.
                    if ok: break
                    await asyncio.sleep(10)
            except Exception:
                log.exception("V99 OKX archive failed: %s",symbol)
            finally:
                await asyncio.sleep(30)
        await asyncio.sleep(3600)
