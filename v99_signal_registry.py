"""Shared shadow registry; no Telegram delivery or real orders."""
import math,time
import tracker

async def register(source,symbol,model,setup_time,reference,stop):
    if source not in ("binance","okx","bybit") or model not in ("G","F"):
        return False
    if not all(math.isfinite(x) for x in (reference,stop)) or not 0<reference<stop:
        return False
    if setup_time%3600 or not 0<=time.time()-setup_time<=300:
        return False
    if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_signal_registry(symbol TEXT,model TEXT,setup_time INTEGER,source TEXT,observed INTEGER,reference REAL,stop REAL,PRIMARY KEY(symbol,model,setup_time))") is None:
        return False
    rows=await tracker._execute("INSERT INTO v99_signal_registry VALUES(?,?,?,?,?,?,?) ON CONFLICT(symbol,model,setup_time) DO UPDATE SET source=excluded.source,observed=excluded.observed,reference=excluded.reference,stop=excluded.stop WHERE (CASE excluded.source WHEN 'binance' THEN 0 WHEN 'okx' THEN 1 ELSE 2 END)<(CASE v99_signal_registry.source WHEN 'binance' THEN 0 WHEN 'okx' THEN 1 ELSE 2 END) RETURNING source",[symbol,model,setup_time,source,int(time.time()),reference,stop])
    if not rows: return False
    try:
        from v99_signal_preview import prepare
        await prepare(source,symbol,model,setup_time,reference,stop)
    except Exception:
        import logging
        logging.getLogger(__name__).exception('V99 preview failed: %s %s',symbol,model)
    return True
