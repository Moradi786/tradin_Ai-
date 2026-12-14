"""Delivery guard. No automatic sending until source certification is implemented."""
import os,time
import tracker

async def init():
    return await tracker._execute("CREATE TABLE IF NOT EXISTS v99_delivery(symbol TEXT,model TEXT,setup_time INTEGER,source TEXT,state TEXT,observed INTEGER,message_id TEXT,PRIMARY KEY(symbol,model,setup_time))") is not None

async def deliver(source,symbol,model,setup_time,message,send=None,*,certified=False):
    # Only callers with independently certified inputs may request delivery.
    if os.getenv("V99_TELEGRAM","0")!="1" or certified is not True:
        return False
    if source!="binance" or model not in ("G","F"):
        return False
    if not 0<=time.time()-setup_time<=300 or not message or "آزمایشی" in message:
        return False
    if send is None:
        from v99_telegram import send
    if not await init(): return False
    args=[symbol,model,setup_time]
    claim=await tracker._execute("INSERT INTO v99_delivery VALUES(?,?,?,?,?,?,NULL) ON CONFLICT(symbol,model,setup_time) DO NOTHING RETURNING state",[*args,source,"sending",int(time.time())])
    if not claim: return False
    if not 0<=time.time()-setup_time<=300:
        await tracker._execute("UPDATE v99_delivery SET state='expired' WHERE symbol=? AND model=? AND setup_time=? AND state='sending'",args)
        return False
    # A timeout can mean Telegram accepted the message. Never auto-retry an ambiguous send.
    try:
        message_id=await send(message)
    except Exception:
        message_id=None
    state="sent" if message_id else "unknown"
    saved=await tracker._execute("UPDATE v99_delivery SET state=?,observed=?,message_id=? WHERE symbol=? AND model=? AND setup_time=? AND state='sending'",[state,int(time.time()),str(message_id) if message_id else None,*args])
    return bool(message_id) and saved is not None
