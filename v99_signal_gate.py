"""Only native Binance candle delta is approved; alternatives remain research."""
import os,time
from v99_sources import validate
from v99_signal_preview import render
from v99_derivatives import classify
import core,tracker
from v99_delivery import deliver

async def publish(symbol,model,end,reference,stop,rows):
    if os.getenv("V99_TELEGRAM","0")!="1": return False
    if not 0<=time.time()-end<=300 or not validate(rows,end): return False
    from v99_shadow import detect
    import asyncio
    candidates=await asyncio.to_thread(detect,[r[:5] for r in rows],[r[5:] for r in rows])
    if (model,end,reference,stop) not in candidates: return False
    registered=await tracker._execute("SELECT source,reference,stop FROM v99_signal_registry WHERE symbol=? AND model=? AND setup_time=?",[symbol,model,end])
    if not registered or registered[0][0]!="binance": return False
    if float(registered[0][1])!=reference or float(registered[0][2])!=stop: return False
    try:
        context=classify(await core.coinalyze_derivatives(symbol) or {})
    except Exception:
        context=classify({})
    message=render("binance",symbol,model,end,reference,stop,context)
    if not message: return False
    message=message.replace("SHORT | آزمایشی","SHORT | هشدار سیگنال | PAPER",1)
    if symbol.isascii() and symbol.isalnum() and symbol.endswith("USDT"):
        message += f"\n\n📈 TradingView · {symbol}\nhttps://www.tradingview.com/chart/?symbol=BINANCE%3A{symbol}.P"
    return await deliver("binance",symbol,model,end,message,certified=True)
