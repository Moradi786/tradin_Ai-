"""V7 paper outcomes, separate from legacy signals. No real orders."""
import time
import math
import core
import tracker

_ready = False

async def init():
    global _ready
    if not tracker.TRACKING_ENABLED:
        return
    _ready = await tracker._execute("""
        CREATE TABLE IF NOT EXISTS v7_setups (
          symbol TEXT NOT NULL, direction TEXT NOT NULL, setup_ms INTEGER NOT NULL,
          observed REAL NOT NULL, entry REAL NOT NULL, stop REAL NOT NULL,
          target REAL NOT NULL, rr REAL NOT NULL, result TEXT, exit_price REAL,
          net_r REAL, evaluated REAL,
          PRIMARY KEY(symbol,direction,setup_ms)
        )
    """) is not None

async def record(symbol, decision):
    if not _ready or decision.get("status") != "READY":
        return
    await tracker._execute(
        "INSERT OR IGNORE INTO v7_setups(symbol,direction,setup_ms,observed,entry,stop,target,rr) VALUES(?,?,?,?,?,?,?,?)",
        [symbol,decision["direction"],int(decision["setup_ms"]),time.time(),
         decision["entry"],decision["stop"],decision["target"],decision["rr"]])

def evaluate(direction, stop, target, rows, start_ms, cost=.002):
    """Enter next full minute after observation; require continuous 4h data."""
    if direction not in ("LONG","SHORT"):
        return None
    sign = 1 if direction == "LONG" else -1
    bars = sorted((r for r in rows if start_ms <= int(r[0]) < start_ms+240*60000),key=lambda r:int(r[0]))
    if len(bars)!=240 or any(int(r[0])!=start_ms+i*60000 for i,r in enumerate(bars)):
        return None
    entry=float(bars[0][1])
    risk=sign*(entry-stop)
    if not all(math.isfinite(x) for x in (entry,stop,target)) or entry<=0 or risk<=0 or sign*(target-entry)<=0:
        return ("SKIPPED",None,None)
    for r in bars:
        hi,lo=float(r[2]),float(r[3])
        if (lo<=stop if sign==1 else hi>=stop):
            # Adverse opening gap uses the worse opening price.
            price=min(stop,float(r[1])) if sign==1 else max(stop,float(r[1]))
            return ("SL",price,(sign*(price-entry)-entry*cost)/risk)
        if (hi>=target if sign==1 else lo<=target):
            return ("TP",target,(sign*(target-entry)-entry*cost)/risk)
    price=float(bars[-1][4])
    return ("TIMEOUT",price,(sign*(price-entry)-entry*cost)/risk)

async def check_pending():
    if not _ready or core.binance_blocked():
        return
    rows=await tracker._execute("SELECT symbol,direction,setup_ms,observed,stop,target FROM v7_setups WHERE result IS NULL AND observed<? ORDER BY observed LIMIT 20",[time.time()-241*60])
    for symbol,direction,setup_ms,observed,stop,target in rows or []:
        start=(int(float(observed)//60)+1)*60000
        candles=await core.http_get(f"{core.BINANCE}/fapi/v1/klines",{"symbol":symbol,"interval":"1m","startTime":start,"endTime":start+240*60000-1,"limit":240})
        if not isinstance(candles,list):
            continue
        outcome=evaluate(direction,float(stop),float(target),candles,start)
        if outcome:
            await tracker._execute("UPDATE v7_setups SET result=?,exit_price=?,net_r=?,evaluated=? WHERE symbol=? AND direction=? AND setup_ms=?",[*outcome,time.time(),symbol,direction,int(setup_ms)])

async def stats():
    if not _ready:
        return None
    return await tracker._execute("SELECT COALESCE(result,'PENDING'),COUNT(*),AVG(net_r) FROM v7_setups GROUP BY result")
