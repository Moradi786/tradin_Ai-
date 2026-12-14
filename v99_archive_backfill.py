"""Bounded historical research backfill; never certifies unverified archives."""
import asyncio,logging,time,math
import tracker
from v99_bybit_archive import download_day
from v99_bybit_history import history
from v99_pressure import paused,archive_lock
log=logging.getLogger(__name__)

async def backfill(symbol,day):
    if paused(): return False
    candles=await history(symbol,day,day+86400,max_pages=2)
    if len(candles)!=1440 or any(r[0]!=day+i*60 for i,r in enumerate(candles)):
        log.warning('V99 archive validation unavailable: %s day=%s candles=%s',symbol,day,len(candles))
        return False
    async with archive_lock:
        if paused(): return False
        totals=await asyncio.to_thread(download_day,symbol,day)
    rows=[]
    for candle in candles:
        minute=candle[0]
        if minute not in totals and candle[5]!=0:
            log.warning('V99 archive missing nonzero turnover: %s %s',symbol,minute)
            return False
        quote,delta,count=totals.get(minute,(0.,0.,0))
        if not all(math.isfinite(x) for x in (quote,delta)) or abs(delta)>quote or abs(quote-candle[5])>max(1e-8,candle[5]*.001):
            return False
        rows.append((minute,quote,delta,count))
    for i in range(0,len(rows),50):
        batch=rows[i:i+50]
        args=[x for minute,quote,delta,count in batch for x in ('bybit',symbol,minute,quote,delta,count,0)]
        result=await tracker._execute('INSERT OR IGNORE INTO v99_delta_research VALUES '+','.join(['(?,?,?,?,?,?,?)']*len(batch)),args)
        if result is None: return False
    return True

async def run(symbols):
    retry={}
    while True:
        if paused():
            log.warning('V99 archive deferred: memory pressure')
            await asyncio.sleep(60)
            continue
        today=int(time.time()//86400)*86400
        days=[today-86400,today-172800]
        retry={k:v for k,v in retry.items() if k[1] in days}
        for symbol in symbols:
            for day in days:
                if time.monotonic()<retry.get((symbol,day),0): continue
                try:
                    existing=await tracker._execute("SELECT COUNT(*) FROM v99_delta_research WHERE source=? AND symbol=? AND minute>=? AND minute<?",["bybit",symbol,day,day+86400])
                    if existing is None: continue
                    if int(existing[0][0])==1440: continue
                    ok=await backfill(symbol,day)
                    log.info("V99 Bybit archive %s day=%s reconciled=%s",symbol,day,ok)
                    if not ok: retry[symbol,day]=time.monotonic()+3600
                    else: break
                except Exception:
                    retry[symbol,day]=time.monotonic()+3600
                    log.warning("V99 Bybit archive unavailable: %s day=%s",symbol,day)
                finally:
                    await asyncio.sleep(30)
        await asyncio.sleep(3600)
