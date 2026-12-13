import asyncio,time,logging
import tracker
from v99_okx_history import history
from v99_structure import candidates
log=logging.getLogger(__name__)
async def run(symbols):
    if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_price_research (source TEXT,symbol TEXT,setup_time INTEGER,side INTEGER,model TEXT,PRIMARY KEY(source,symbol,setup_time,side,model))") is None: return
    while True:
        end=int(time.time()//3600)*3600
        for symbol in symbols:
            try:
                start=end-300*3600
                rows=await history(symbol,start,end)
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
