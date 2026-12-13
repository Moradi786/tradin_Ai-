import asyncio,time,logging,os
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
    cache={}
    multipliers={}
    instruments=await core.http_get('https://www.okx.com/api/v5/public/instruments',{'instType':'SWAP'})
    for item in (instruments or {}).get('data',[]):
        try:
            base=item['instId'].split('-')[0]
            if item['instId']==base+'-USDT-SWAP' and item['ctValCcy']==base and item['ctType']=='linear':
                multipliers[base+'USDT']=float(item['ctVal'])*float(item.get('ctMult') or 1)
        except (KeyError,ValueError,TypeError): continue
    async def collect():
        while True:
            end=int(time.time()//60)*60
            for symbol in symbols:
                try:
                    for source,fetch,factor in (("okx",history,multipliers.get(symbol)),("bybit",bybit_history,1.0)):
                        if factor is None: continue
                        samples=list(v99_alt_stream.trades.get((source,symbol),[]))
                        if not samples and source!='okx': continue
                        rows=await fetch(symbol,end-180,end,max_pages=1)
                        missing=[]
                        for row in rows:
                            result=reconcile(samples,row[0],row[5],factor)
                            if result:
                                await tracker._execute("INSERT OR IGNORE INTO v99_delta_research VALUES(?,?,?,?,?,?,?)",[source,symbol,row[0],result["quote"],result["delta"],result["trades"],0])
                                log.info("V99 delta research %s %s minute=%s reconciled; uncertified",source,symbol,row[0])
                            else: missing.append(row)
                        if source=="okx" and missing and os.getenv("V99_OKX_RECENT_RECOVERY","0")=="1":
                            for minute,result in await v99_okx_recent.recover(symbol,missing,factor):
                                await tracker._execute("INSERT OR IGNORE INTO v99_delta_research VALUES(?,?,?,?,?,?,?)",[source,symbol,minute,result["quote"],result["delta"],result["trades"],0])
                except Exception:
                    log.exception("Alternative minute research failed: %s",symbol)
            await asyncio.sleep(max(1,end+60-time.time()))
    collector=asyncio.create_task(collect())
    tasks=[collector]
    if os.getenv('V99_OKX_ARCHIVE_BACKFILL','0')=='1':
        tasks.append(asyncio.create_task(v99_okx_backfill.run(symbols)))
    if os.getenv('V99_ARCHIVE_BACKFILL','0')=='1':
        tasks.append(asyncio.create_task(v99_archive_backfill.run(symbols)))
    try:
        await structure(symbols,cache)
    finally:
        for task in tasks: task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)

async def price_window(symbol,start,end,cache):
    # Never join candles from different venues.
    for source,fetch,limit in (("okx",history,65),("bybit",bybit_history,20)):
        key=(source,symbol)
        old=cache.get(key,[])
        if old and (old[0][0]>start or not start<=old[-1][0]+60<=end):
            old=[]
        cursor=old[-1][0]+60 if old else start
        extra=await fetch(symbol,cursor,end,max_pages=limit) if cursor<end else []
        rows=[r for r in old+extra if start<=r[0]<end]
        if rows and all(b[0]-a[0]==60 for a,b in zip(rows,rows[1:])):
            cache[key]=rows
        if len(rows)==18000 and all(r[0]==start+i*60 for i,r in enumerate(rows)):
            return source,rows
    return None,[]

async def structure(symbols,cache):
    while True:
        end=int(time.time()//3600)*3600
        for symbol in symbols:
            try:
                start=end-300*3600
                source,rows=await price_window(symbol,start,end,cache)
                if not source:
                    log.warning("V99 alternative structure %s: no complete venue window",symbol)
                    continue
                flow=await tracker._execute("SELECT minute,quote,delta,certified FROM v99_delta_research WHERE source=? AND symbol=? AND minute>=? AND minute<?",[source,symbol,end-1260*60,end])
                if flow is not None:
                    report=coverage(flow,end)
                    log.info("V99 CVD coverage %s %s: %s",source,symbol,report)
                if source=="okx" and os.getenv("V99_OKX_ARCHIVE_BACKFILL","0")=="1":
                    combined=await v99_okx_coverage.inspect(symbol,end)
                    log.info("V99 OKX combined coverage %s: %s",symbol,combined)
                    if combined and combined["research_complete"]:
                        archive=await tracker._execute("SELECT minute,quote,delta FROM v99_okx_archive_minutes WHERE symbol=? AND minute>=? AND minute<?",[symbol,end-1260*60,end])
                        if archive is not None and flow is not None:
                            window=build(rows,archive,[r[:3] for r in flow],end)
                            log.info("V99 OKX CVD %s complete reconciled research window=%s",symbol,window is not None)
                            if window is not None:
                                from v99_shadow import detect
                                venue,prices,delta=choose({source:(rows,archive,[r[:3] for r in flow])},end)
                                if venue:
                                    for m,t,ref,stop in await asyncio.to_thread(detect,prices,delta):
                                        await tracker._execute("INSERT OR IGNORE INTO v99_fallback_research VALUES(?,?,?,?,?,?)",[venue,symbol,m,t,ref,stop])
                events=await asyncio.to_thread(candidates,[r[:5] for r in rows],15,60)
                for t,side,key,model in events:
                    if t==end and model=="B":
                        await tracker._execute("INSERT OR IGNORE INTO v99_price_research VALUES(?,?,?,?,?)",[source,symbol,t,side,model])
                log.info("V99 %s structure %s verified: 18000 candles; CVD unavailable",source,symbol)
            except Exception:
                log.exception("OKX structure research failed: %s",symbol)
            finally:
                await asyncio.sleep(10)
        await asyncio.sleep(max(60,end+3600-time.time()))
