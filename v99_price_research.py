import asyncio,time,logging
import tracker
import core
import v99_alt_stream
from v99_delta_validation import reconcile
from v99_okx_history import history
from v99_structure import candidates
log=logging.getLogger(__name__)
async def run(symbols):
    if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_price_research (source TEXT,symbol TEXT,setup_time INTEGER,side INTEGER,model TEXT,PRIMARY KEY(source,symbol,setup_time,side,model))") is None: return
    if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_delta_research (source TEXT NOT NULL,symbol TEXT NOT NULL,minute INTEGER NOT NULL,quote REAL NOT NULL,delta REAL NOT NULL,trades INTEGER NOT NULL,certified INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(source,symbol,minute))") is None: return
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
                    if symbol not in multipliers: continue
                    samples=list(v99_alt_stream.trades.get(("okx",symbol),[]))
                    rows=await history(symbol,end-180,end,max_pages=1)
                    for row in rows:
                        result=reconcile(samples,row[0],row[5],multipliers[symbol])
                        if result:
                            await tracker._execute("INSERT OR IGNORE INTO v99_delta_research VALUES(?,?,?,?,?,?,?)",["okx",symbol,row[0],result["quote"],result["delta"],result["trades"],0])
                except Exception:
                    log.exception("OKX minute research failed: %s",symbol)
            await asyncio.sleep(max(1,end+60-time.time()))
    collector=asyncio.create_task(collect())
    try:
        await structure(symbols,cache)
    finally:
        collector.cancel()
        await asyncio.gather(collector,return_exceptions=True)

async def structure(symbols,cache):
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
