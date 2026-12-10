"""Public candle streams; REST remains the history and missing-data fallback."""
import asyncio
import json
import logging
import time
import aiohttp

log=logging.getLogger(__name__)
FRAMES={"1m":60,"5m":300,"15m":900,"1h":3600,"4h":14400,"1d":86400}
BYBIT={"1m":"1","5m":"5","15m":"15","1h":"60","4h":"240","1d":"D"}
cache={}
tasks=[]
symbols=()
MAX_ROWS=250

def ingest(source,symbol,tf,row):
    if tf not in FRAMES or symbol not in symbols:
        return
    key=(source,symbol,tf)
    bucket=cache.setdefault(key,{})
    bucket[int(row[0])]=list(row)
    for stamp in sorted(bucket)[:-MAX_ROWS]:
        del bucket[stamp]

def read(symbol,tf,limit,now=None):
    if tf not in FRAMES or limit>MAX_ROWS:
        return None
    now=time.time() if now is None else now
    step=FRAMES[tf]*1000
    # Return only contiguous, closed history ending at the latest completed candle.
    end=int(now*1000//step)*step-step
    for source in ("binance","bybit"):
        bucket=cache.get((source,symbol,tf),{})
        stamps=[end-i*step for i in range(limit-1,-1,-1)]
        if all(t in bucket for t in stamps):
            return [list(bucket[t]) for t in stamps]
    return None

def parse(source,msg):
    if source=="binance":
        k=msg.get("data",msg).get("k",{})
        if k.get("x"):
            ingest(source,k["s"],k["i"],[k["t"],k["o"],k["h"],k["l"],k["c"],k["v"],k["T"],k["q"],k["n"],k["V"],k["Q"],"0"])
    elif msg.get("topic","").startswith("kline."):
        _,interval,symbol=msg["topic"].split(".")
        tf=next((k for k,v in BYBIT.items() if v==interval),None)
        for k in msg.get("data",[]):
            if k.get("confirm") and tf:
                ingest(source,symbol,tf,[k["start"],k["open"],k["high"],k["low"],k["close"],k["volume"],0,k["turnover"],0,0,0,0])

async def run(source,selected):
    delay=5
    url="wss://fstream.binance.com/ws" if source=="binance" else "wss://stream.bybit.com/v5/public/linear"
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                async with session.ws_connect(url,heartbeat=20,receive_timeout=90) as ws:
                    topics=[f"{s.lower()}@kline_{tf}" if source=="binance" else f"kline.{BYBIT[tf]}.{s}" for s in selected for tf in FRAMES]
                    for i in range(0,len(topics),10):
                        args=topics[i:i+10]
                        await ws.send_json({"method":"SUBSCRIBE","params":args,"id":i+1} if source=="binance" else {"op":"subscribe","args":args})
                        await asyncio.sleep(.3)
                    log.info("Market WS %s connected; %d topics requested",source,len(topics))
                    delay=5
                    async for msg in ws:
                        if msg.type==aiohttp.WSMsgType.TEXT:
                            try:
                                parse(source,json.loads(msg.data))
                            except (KeyError,ValueError,TypeError):
                                continue
                        elif msg.type in (aiohttp.WSMsgType.ERROR,aiohttp.WSMsgType.CLOSED):
                            break
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning("Market WS %s disconnected: %s",source,type(exc).__name__)
            await asyncio.sleep(delay)
            delay=min(delay*2,300)

async def stop():
    global symbols
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks,return_exceptions=True)
    tasks.clear()
    symbols=()

async def configure(selected):
    global symbols
    selected=tuple(sorted(set(selected)))[:51]
    if selected==symbols:
        return
    await stop()
    symbols=selected
    for key in list(cache):
        if key[1] not in symbols:
            del cache[key]
    if symbols:
        for source in ("binance","bybit"):
            tasks.append(asyncio.create_task(run(source,symbols)))
