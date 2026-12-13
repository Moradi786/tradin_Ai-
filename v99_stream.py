import asyncio,json,math,logging
from collections import defaultdict
import aiohttp
log=logging.getLogger(__name__)
buffers=defaultdict(dict)
def ingest(payload):
    k=payload.get("data",payload).get("k",{})
    if not k.get("x") or k.get("i")!="1m": return
    symbol=k["s"]; t=int(k["t"])//1000
    o,h,l,c=map(float,(k["o"],k["h"],k["l"],k["c"]))
    q,b=float(k["q"]),float(k["Q"])
    if t%60 or not all(math.isfinite(x) for x in (o,h,l,c,q,b)) or not 0<l<=min(o,c)<=max(o,c)<=h or not 0<=b<=q: return
    buf=buffers[symbol]; buf[t]=(t,o,h,l,c,q,2*b-q)
    for key in sorted(buf)[:-2880]: del buf[key]
def contiguous(symbol,start,end):
    buf=buffers.get(symbol,{})
    out=[]
    while start<end and start in buf:
        out.append(buf[start]); start+=60
    return out
async def run(symbols):
    streams="/".join(s.lower()+"@kline_1m" for s in symbols)
    delay=5
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                async with session.ws_connect("wss://fstream.binance.com/stream?streams="+streams,heartbeat=30) as ws:
                    log.info("V99 Binance candle websocket connected")
                    async for msg in ws:
                        if msg.type==aiohttp.WSMsgType.TEXT:
                            try: ingest(json.loads(msg.data)); delay=5
                            except (ValueError,KeyError,TypeError): continue
                        elif msg.type in (aiohttp.WSMsgType.ERROR,aiohttp.WSMsgType.CLOSED): break
            except (aiohttp.ClientError,asyncio.TimeoutError):
                log.warning("V99 websocket unavailable")
            await asyncio.sleep(delay)
            delay=min(delay*2,300)
