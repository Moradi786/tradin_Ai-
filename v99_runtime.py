"""Retryable worker heartbeat; gaps are observations, not proof of data loss."""
import asyncio,time,logging,uuid,os
import tracker
log=logging.getLogger(__name__)
async def run():
    instance=uuid.uuid4().hex
    started=int(time.time())
    last=None
    maintenance_at=0.0
    while True:
        try:
            if last is None:
                for sql in ("CREATE TABLE IF NOT EXISTS v99_runtime (instance TEXT PRIMARY KEY,started INTEGER,last_seen INTEGER)","CREATE TABLE IF NOT EXISTS v99_runtime_gaps (start_ts INTEGER,end_ts INTEGER,PRIMARY KEY(start_ts,end_ts))"):
                    if await tracker._execute(sql) is None: raise RuntimeError("heartbeat initialization unavailable")
                previous=await tracker._execute("SELECT MAX(last_seen) FROM v99_runtime")
                if previous is None: raise RuntimeError("heartbeat history unavailable")
                last=int(previous[0][0]) if previous and previous[0][0] is not None else started
            now=int(time.time())
            if now-last>90:
                if await tracker._execute("INSERT OR IGNORE INTO v99_runtime_gaps VALUES(?,?)",[last,now]) is None:
                    raise RuntimeError("heartbeat gap write unavailable")
                log.warning("V99 observed heartbeat gap: %ss",now-last)
            ok=await tracker._execute("INSERT INTO v99_runtime VALUES(?,?,?) ON CONFLICT(instance) DO UPDATE SET last_seen=excluded.last_seen",[instance,started,now])
            if ok is None: raise RuntimeError("heartbeat write unavailable")
            last=now
            if time.monotonic()>=maintenance_at:
                maintenance_at=time.monotonic()+3600
                try:
                    import resource
                    rss=int(open('/proc/self/statm').read().split()[1])*os.sysconf('SC_PAGE_SIZE')
                    log.info('V99 memory RSS MiB=%.1f peak MiB=%.1f',rss/1048576,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
                except (ImportError,OSError,ValueError,IndexError): pass
                if os.getenv('V99_RUNTIME_RETENTION','0')=='1':
                    cutoff=now-30*86400
                    for sql in ('DELETE FROM v99_runtime WHERE instance IN (SELECT instance FROM v99_runtime WHERE last_seen<? LIMIT 200)','DELETE FROM v99_runtime_gaps WHERE rowid IN (SELECT rowid FROM v99_runtime_gaps WHERE end_ts<? LIMIT 200)'):
                        if await tracker._execute(sql,[cutoff]) is None: log.warning('V99 runtime retention deferred')
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("V99 heartbeat unavailable; retry in 60s",exc_info=True)
        await asyncio.sleep(60)
