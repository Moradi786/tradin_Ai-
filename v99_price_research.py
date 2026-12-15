import asyncio,time,logging,os,json,gzip,base64,math
import v99_archive_backfill
import v99_okx_backfill
import v99_okx_coverage
import v99_okx_recent
from v99_cvd_window import build
from v99_fallback import choose
import tracker
import core
import v99_alt_stream
from v99_delta_validation import reconcile
from v99_cvd_coverage import coverage
from v99_okx_history import history
from v99_bybit_history import history as bybit_history
from v99_structure import candidates
log=logging.getLogger(__name__)
async def run(symbols):
    if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_price_research (source TEXT,symbol TEXT,setup_time INTEGER,side INTEGER,model TEXT,PRIMARY KEY(source,symbol,setup_time,side,model))") is None: return
    if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_delta_research (source TEXT NOT NULL,symbol TEXT NOT NULL,minute INTEGER NOT NULL,quote REAL NOT NULL,delta REAL NOT NULL,trades INTEGER NOT NULL,certified INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(source,symbol,minute))") is None: return
    if await tracker._execute('CREATE TABLE IF NOT EXISTS v99_fallback_research(source TEXT,symbol TEXT,model TEXT,setup_time INTEGER,reference REAL,stop REAL,PRIMARY KEY(source,symbol,model,setup_time))') is None: return
    if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_fallback_health(source TEXT,symbol TEXT,window_end INTEGER,observed INTEGER,price_minutes INTEGER,flow_minutes INTEGER,research_ready INTEGER,signal_ready INTEGER,PRIMARY KEY(source,symbol))") is None: return
    if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_alt_price_history(source TEXT,symbol TEXT,last_minute INTEGER,candles TEXT,PRIMARY KEY(source,symbol))") is None: return
    cache={}
    # Only the current venue/symbol needs a full in-memory price window.
    multipliers={}
    instruments=await core.http_get('https://www.okx.com/api/v5/public/instruments',{'instType':'SWAP'})
    for item in (instruments or {}).get('data',[]):
        try:
            base=item['instId'].split('-')[0]
            if item['instId']==base+'-USDT-SWAP' and item['ctValCcy']==base and item['ctType']=='linear':
                multipliers[base+'USDT']=float(item['ctVal'])*float(item.get('ctMult') or 1)
        except (KeyError,ValueError,TypeError): continue
    recovery_queue=asyncio.Queue(maxsize=40)
    queued=set()
    retry_after={}
    failures={}
    async def gap_priority():
        now=int(time.time()//60)*60
        rows=await tracker._execute("SELECT start_ts,end_ts FROM v99_runtime_gaps WHERE end_ts>=? ORDER BY end_ts DESC LIMIT 10",[now-1800])
        return [(max(now-1800,int(a)//60*60),min(now,(int(b)+59)//60*60)) for a,b in (rows or [])]
    async def recover_missing():
        while True:
            symbol,missing,factor=await recovery_queue.get()
            try:
                # Refresh stale queued work; newest missing minutes are reachable first.
                now=int(time.time()//60)*60
                missing=[r for r in missing if now-1800<=r[0]<now]
                if not missing: continue
                budget=40 if symbol in ('BTCUSDT','ETHUSDT') else 20
                recovered=await v99_okx_recent.recover(symbol,missing,factor,max_pages=budget)
                failures[symbol]=0 if recovered else min(5,failures.get(symbol,0)+1)
                retry_after[symbol]=time.monotonic()+min(300,15*2**failures[symbol])
                log.info('V99 OKX recovery %s recovered=%s requested=%s',symbol,len(recovered),len(missing))
                for minute,result in recovered:
                    await tracker._execute('INSERT OR IGNORE INTO v99_delta_research VALUES(?,?,?,?,?,?,?)',['okx',symbol,minute,result['quote'],result['delta'],result['trades'],0])
            except Exception:
                log.exception('V99 recent recovery failed: %s',symbol)
            finally:
                queued.discard(symbol)
                recovery_queue.task_done()
            await asyncio.sleep(1)
    async def collect():
        while True:
            cycle=int(time.time()//60)*60
            gaps=await gap_priority()
            for symbol in symbols:
                end=int(time.time()//60)*60
                try:
                    for source,fetch,factor in (("okx",history,multipliers.get(symbol)),("bybit",bybit_history,1.0)):
                        if factor is None: continue
                        samples=list(v99_alt_stream.trades.get((source,symbol),[]))
                        if not samples and source!='okx': continue
                        lookback=1800 if source=='okx' else 360
                        rows=await fetch(symbol,end-lookback,end,max_pages=1)
                        if source=='okx' and os.getenv('V99_OKX_ARCHIVE_BACKFILL','0')=='1':
                            existing=await tracker._execute('SELECT minute FROM v99_delta_research WHERE source=? AND symbol=? AND minute>=? AND minute<? UNION SELECT minute FROM v99_okx_archive_minutes WHERE symbol=? AND minute>=? AND minute<?',[source,symbol,end-lookback,end,symbol,end-lookback,end])
                        else:
                            existing=await tracker._execute('SELECT minute FROM v99_delta_research WHERE source=? AND symbol=? AND minute>=? AND minute<?',[source,symbol,end-lookback,end])
                        if existing is None: continue
                        saved={int(r[0]) for r in existing}
                        missing=[]
                        for row in rows:
                            if row[0] in saved: continue
                            samples_minute=v99_alt_stream.minutes[source,symbol].get(row[0])
                            result=reconcile(samples_minute,row[0],row[5],factor) if samples_minute is not None else None
                            if result:
                                await tracker._execute("INSERT OR IGNORE INTO v99_delta_research VALUES(?,?,?,?,?,?,?)",[source,symbol,row[0],result["quote"],result["delta"],result["trades"],0])
                                log.info("V99 delta research %s %s minute=%s reconciled; uncertified",source,symbol,row[0])
                            else: missing.append(row)
                        if source=="okx" and missing and os.getenv("V99_OKX_RECENT_RECOVERY","0")=="1":
                            if symbol not in queued and not recovery_queue.full() and time.monotonic()>=retry_after.get(symbol,0):
                                # Prioritize reachable outage minutes, retaining a bounded batch.
                                ranked=sorted(missing,key=lambda r:(any(a<=r[0]<b for a,b in gaps),r[0]),reverse=True)
                                recovery_queue.put_nowait((symbol,ranked[:3],factor))
                                queued.add(symbol)
                except Exception:
                    log.exception("Alternative minute research failed: %s",symbol)
            await asyncio.sleep(max(1,cycle+60-time.time()))
    async def report_health():
        # Independent coverage reporting; never certify research samples.
        from v99_shadow import primary_history
        from v99_sources import validate
        while True:
            end=int(time.time()//3600)*3600
            for symbol in symbols:
                try:
                    for source in ("binance","okx","bybit"):
                        rows=await primary_history(symbol) if source=="binance" else cache.get((source,symbol))
                        if rows is None:
                            rows=await load_price(source,symbol)
                        price_count=len({r[0] for r in rows if end-18000*60<=r[0]<end})
                        ready=0
                        if source=="binance":
                            ready=int(validate(rows,end))
                            flow_count=len({r[0] for r in rows if end-1260*60<=r[0]<end and len(r)==7 and r[6] is not None})
                        else:
                            args=[source,symbol,end-1260*60,end]
                            live=await tracker._execute("SELECT minute FROM v99_delta_research WHERE source=? AND symbol=? AND minute>=? AND minute<?",args)
                            if live is None: continue
                            minutes={int(r[0]) for r in live}
                            if source=="okx" and os.getenv("V99_OKX_ARCHIVE_BACKFILL","0")=="1":
                                archive=await tracker._execute("SELECT minute FROM v99_okx_archive_minutes WHERE symbol=? AND minute>=? AND minute<?",args[1:])
                                if archive is None: continue
                                minutes.update(int(r[0]) for r in archive)
                            flow_count=len(minutes)
                        # Preserve a completed research assessment for the same window.
                        await tracker._execute("INSERT INTO v99_fallback_health VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(source,symbol) DO UPDATE SET window_end=excluded.window_end,observed=excluded.observed,price_minutes=excluded.price_minutes,flow_minutes=excluded.flow_minutes,research_ready=excluded.research_ready,signal_ready=0 WHERE v99_fallback_health.window_end<excluded.window_end OR (v99_fallback_health.window_end=excluded.window_end AND (v99_fallback_health.research_ready=0 OR excluded.source='binance'))",[source,symbol,end,int(time.time()),price_count,flow_count,ready,0])
                except Exception:
                    log.exception("V99 coverage reporting failed: %s",symbol)
                await asyncio.sleep(0.5)
            await asyncio.sleep(300)
    collector=asyncio.create_task(collect())
    from v99_pressure import monitor
    tasks=[collector,asyncio.create_task(recover_missing()),asyncio.create_task(report_health()),asyncio.create_task(monitor())]
    if os.getenv('V99_OKX_ARCHIVE_BACKFILL','0')=='1':
        tasks.append(asyncio.create_task(v99_okx_backfill.run(symbols)))
    if os.getenv('V99_ARCHIVE_BACKFILL','0')=='1':
        tasks.append(asyncio.create_task(v99_archive_backfill.run(symbols)))
    try:
        await structure(symbols,cache)
    finally:
        for task in tasks: task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)

def valid_price_rows(rows):
    return bool(rows) and len(rows)<=18000 and all(len(r)==7 and r[0]%60==0 and all(math.isfinite(x) for x in r[:6]) and 0<r[3]<=min(r[1],r[4])<=max(r[1],r[4])<=r[2] and r[5]>=0 and r[6] is None for r in rows) and all(b[0]-a[0]==60 for a,b in zip(rows,rows[1:]))

async def load_price(source,symbol):
    result=await tracker._execute("SELECT candles FROM v99_alt_price_history WHERE source=? AND symbol=?",[source,symbol])
    try:
        rows=await asyncio.to_thread(lambda: json.loads(gzip.decompress(base64.b64decode(result[0][0]))))
        return rows if valid_price_rows(rows) else []
    except (ValueError,TypeError,IndexError,OSError):
        return []

async def save_price(source,symbol,rows):
    if not valid_price_rows(rows): return False
    payload=await asyncio.to_thread(lambda: base64.b64encode(gzip.compress(json.dumps(rows,separators=(',',':')).encode())).decode())
    return await tracker._execute("INSERT INTO v99_alt_price_history VALUES(?,?,?,?) ON CONFLICT(source,symbol) DO UPDATE SET last_minute=excluded.last_minute,candles=excluded.candles WHERE excluded.last_minute>=v99_alt_price_history.last_minute",[source,symbol,rows[-1][0],payload]) is not None

async def price_window(symbol,start,end,cache,sources=("okx","bybit")):
    for source,fetch,limit in (("okx",history,65),("bybit",bybit_history,20)):
        if source not in sources: continue
        key=(source,symbol)
        if key not in cache:
            # Bound retained windows even during a database outage.
            while len(cache)>=2:
                cache.pop(next(iter(cache)))
            cache[key]=await load_price(source,symbol)
        old=cache[key]
        if old and (old[0][0]>start or not start<=old[-1][0]+60<=end): old=[]
        cursor=old[-1][0]+60 if old else start
        extra=await fetch(symbol,cursor,end,max_pages=limit) if cursor<end else []
        rows=[r for r in old+(extra or []) if start<=r[0]<end]
        if valid_price_rows(rows):
            cache[key]=rows
            if extra and not await save_price(source,symbol,rows):
                log.warning('V99 alternative price persistence failed %s %s',source,symbol)
            else:
                # Persisted windows can be restored on demand instead of retaining all 40.
                cache.pop(key,None)
        if len(rows)==18000 and all(r[0]==start+i*60 for i,r in enumerate(rows)): return source,rows
    return None,[]

async def structure(symbols,cache):
    from v99_shadow import detect,primary_history
    from v99_sources import validate
    while True:
        end=int(time.time()//3600)*3600
        for symbol in symbols:
            try:
                preferred=validate(await primary_history(symbol),end)
                if preferred:
                    log.info("V99 preferred Binance complete %s",symbol)
                for venue in ("okx","bybit"):
                    # Keep standby prices warm even when the primary is healthy.
                    await asyncio.sleep(2)
                    try:
                        source,rows=await price_window(symbol,end-300*3600,end,cache,(venue,))
                    except Exception:
                        log.exception("V99 venue unavailable %s %s",symbol,venue)
                        continue
                    if not source:
                        continue
                    args=[symbol,end-1260*60,end]
                    flow=await tracker._execute("SELECT minute,quote,delta,certified FROM v99_delta_research WHERE source=? AND symbol=? AND minute>=? AND minute<?",[source,*args])
                    if flow is None: continue
                    archive=[]
                    if source=="okx" and os.getenv("V99_OKX_ARCHIVE_BACKFILL","0")=="1":
                        archive=await tracker._execute("SELECT minute,quote,delta FROM v99_okx_archive_minutes WHERE symbol=? AND minute>=? AND minute<?",args)
                    elif source=="bybit":
                        archive=[]
                    if archive is None: continue
                    archive=[(int(r[0]),float(r[1]),float(r[2])) for r in archive]
                    flow=[(int(r[0]),float(r[1]),float(r[2]),int(r[3])) for r in flow]
                    selected,prices,delta=choose({source:(rows,archive,[r[:3] for r in flow])},end)
                    observed_minutes=len({r[0] for r in archive}|{r[0] for r in flow})
                    await tracker._execute("INSERT INTO v99_fallback_health VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(source,symbol) DO UPDATE SET window_end=excluded.window_end,observed=excluded.observed,price_minutes=excluded.price_minutes,flow_minutes=excluded.flow_minutes,research_ready=excluded.research_ready,signal_ready=excluded.signal_ready WHERE excluded.window_end>=v99_fallback_health.window_end",[source,symbol,end,int(time.time()),len(rows),observed_minutes,int(bool(selected)),0])
                    log.info("V99 fallback %s %s complete research=%s minutes=%s/1260 signal_ready=False",symbol,source,bool(selected),observed_minutes)
                    if not selected: continue
                    if preferred or validate(await primary_history(symbol),end): continue
                    from v99_signal_registry import register
                    for m,t,ref,stop in await asyncio.to_thread(detect,prices,delta):
                        await register(selected,symbol,m,t,ref,stop)
                        await tracker._execute("INSERT OR IGNORE INTO v99_fallback_research VALUES(?,?,?,?,?,?)",[selected,symbol,m,t,ref,stop])
                        from v99_derivatives import record
                        try:
                            await record(selected,symbol,m,t)
                        except Exception:
                            log.exception("V99 derivative context unavailable %s %s",selected,symbol)
                    preferred=True
            except Exception:
                log.exception("V99 fallback research failed: %s",symbol)
            finally:
                await asyncio.sleep(10)
        await asyncio.sleep(max(60,end+3600-time.time()))
