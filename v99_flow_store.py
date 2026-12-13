"""Sample telemetry, not complete candles or certified CVD."""
import asyncio,json,logging,time
import tracker
import v99_alt_stream
log=logging.getLogger(__name__)
async def run():
    result=await tracker._execute("CREATE TABLE IF NOT EXISTS v99_flow_samples (source TEXT NOT NULL,symbol TEXT NOT NULL, minute INTEGER NOT NULL, samples TEXT NOT NULL, PRIMARY KEY(source,symbol,minute))")
    if result is None:
        log.warning("V99 flow storage unavailable")
        return
    while True:
        await asyncio.sleep(60)
        cutoff=int(time.time()//60)*60000
        for (source,symbol),buf in list(v99_alt_stream.trades.items()):
            groups={}
            for row in list(buf):
                if cutoff-60000<=row[0]<cutoff:
                    groups.setdefault(row[0]//60000*60,{})[row[4]]=row
            for minute,rows in groups.items():
                await tracker._execute("INSERT OR IGNORE INTO v99_flow_samples VALUES(?,?,?,?)",[source,symbol,minute,json.dumps(list(rows.values()),separators=(",",":"))])
        await tracker._execute("DELETE FROM v99_flow_samples WHERE minute<?",[int(time.time())-86400])
