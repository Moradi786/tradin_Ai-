"""Worker heartbeat, independent of exchange API availability."""
import asyncio,time,logging,uuid
import tracker
log=logging.getLogger(__name__)
async def run():
    instance=uuid.uuid4().hex
    try:
        if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_runtime (instance TEXT PRIMARY KEY,started INTEGER,last_seen INTEGER)") is None: return
        if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_runtime_gaps (start_ts INTEGER,end_ts INTEGER,PRIMARY KEY(start_ts,end_ts))") is None: return
        now=int(time.time())
        previous=await tracker._execute("SELECT MAX(last_seen) FROM v99_runtime")
        if previous is None: return
        last=int(previous[0][0]) if previous and previous[0][0] is not None else now
        if now-last>90:
            await tracker._execute("INSERT OR IGNORE INTO v99_runtime_gaps VALUES(?,?)",[last,now])
            log.warning("V99 observed heartbeat gap: %ss",now-last)
        while True:
            now=int(time.time())
            ok=await tracker._execute("INSERT INTO v99_runtime VALUES(?,?,?) ON CONFLICT(instance) DO UPDATE SET last_seen=excluded.last_seen",[instance,now,now])
            if ok is None: log.warning("V99 heartbeat write failed")
            await asyncio.sleep(60)
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception("V99 heartbeat unavailable")
