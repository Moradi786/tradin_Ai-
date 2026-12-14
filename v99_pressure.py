"""Conservative process/container memory guard; never blocks primary signals."""
import os,asyncio,time,logging
archive_lock=asyncio.Lock()
_lag_until=0.0
log=logging.getLogger(__name__)
_paused=False
def memory_mib():
    values=[]
    try:
        with open('/proc/self/statm') as f:
            values.append(int(f.read().split()[1])*os.sysconf('SC_PAGE_SIZE')/1048576)
    except (OSError,ValueError,IndexError): pass
    try:
        with open('/sys/fs/cgroup/memory.current') as f:
            values.append(int(f.read())/1048576)
    except (OSError,ValueError): pass
    return max(values) if values else None
def paused():
    global _paused
    used=memory_mib()
    if used is not None:
        if used>=400: _paused=True
        elif used<=330: _paused=False
    return _paused or time.monotonic()<_lag_until

async def monitor():
    global _lag_until
    while True:
        target=time.monotonic()+2
        await asyncio.sleep(2)
        lag=max(0,time.monotonic()-target)
        if lag>=0.5:
            _lag_until=time.monotonic()+60
            log.warning("V99 event loop lag %.3fs; defer optional archive",lag)
