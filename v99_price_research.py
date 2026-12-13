import asyncio,time,logging
import tracker
from v99_okx_history import history
from v99_structure import candidates
log=logging.getLogger(__name__)
async def run(symbols):
    if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_price_research (source TEXT,symbol TEXT,setup_time INTEGER,side INTEGER,model TEXT,PRIMARY KEY(source,symbol,setup_time,side,model))") is None: return
    cache={}
    while True:
        end=int(time.time()//3600)*3600
        for symbol in symbols:
            try:
                start=end-300*3600
                old=cache.get(symbol,[])
                cursor=old[-1][0]+60 if old else start
                if old and old[0][0]>start: old=[]; cursor=start
                if cursor<start or cursor>end: old=[]; cursor=start
                extra=await history(symbol,cursor,end,max_pages=65 if not old else 12) if cursor<end else []
                rows=[r for r in old+extra if r[0]>=start]
                if rows and all(b[0]-a[0]==60 for a,b in zip(rows,rows[1:])):
                    cache[symbol]=rows
                else:
                    cache.pop(symbol,None)
                if len(rows)!=18000 or any(r[0]!=start+i*60 for i,r in enumerate(rows)):
                    log.warning("OKX structure %s incomplete: %s",symbol,len(rows))
                    continue
                events=await asyncio.to_thread(candidates,[r[:5] for r in rows],15,60)
                for t,side,key,model in events:
                    if t==end and model=="B":
                        await tracker._execute("INSERT OR IGNORE INTO v99_price_research VALUES(?,?,?,?,?)",["okx",symbol,t,side,model])
                log.info("OKX structure %s verified: 18000 candles; CVD unavailable",symbol)
            except Exception:
                log.exception("OKX structure research failed: %s",symbol)
            finally:
                await asyncio.sleep(10)
        await asyncio.sleep(max(60,end+3600-time.time()))
