"""Research telemetry only; reconnect gaps are not treated as complete candles."""
import asyncio,json,logging,time
from collections import defaultdict,deque
import aiohttp
from v99_alt_flow import normalize
from v99_minute_buffer import MinuteBuffer
log=logging.getLogger(__name__)
latest={}
minutes=defaultdict(lambda:MinuteBuffer(minutes=6,limit=4000))
trades=defaultdict(lambda:deque(maxlen=2000))
async def run(source,symbols):
    url={"bybit":"wss://stream.bybit.com/v5/public/linear","okx":"wss://ws.okx.com:443/ws/v5/public"}[source]
    args=["publicTrade."+s for s in symbols] if source=="bybit" else [{"channel":"trades","instId":s[:-4]+"-USDT-SWAP"} for s in symbols]
    delay=5
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                async with session.ws_connect(url,heartbeat=15) as ws:
                    await ws.send_json({"op":"subscribe","args":args})
                    log.info("V99 research connected: %s",source)
                    async for msg in ws:
                        if msg.type!=aiohttp.WSMsgType.TEXT: continue
                        try:
                            d=json.loads(msg.data)
                            if "event" in d or "success" in d:
                                log.info("V99 research subscription %s: %s",source,d)
                            for item in d.get("data",[]):
                                symbol=item["s"] if source=="bybit" else d["arg"]["instId"].replace("-USDT-SWAP","USDT")
                                row=normalize(source,item)
                                now=int(time.time()//60)*60
                                if not (now-360)*1000<=row[0]<(now+120)*1000: continue
                                minutes[source,symbol].prune(now)
                                trades[source,symbol].append(row)
                                minutes[source,symbol].add(row)
                                latest[source,symbol]=time.monotonic()
                                delay=5
                        except (ValueError,TypeError,KeyError): continue
            except (aiohttp.ClientError,asyncio.TimeoutError) as exc:
                log.warning("V99 research stream unavailable: %s %s",source,exc)
            await asyncio.sleep(delay)
            delay=min(delay*2,300)
def fresh(source):
    now=int(time.time()//60)*60
    for (s,symbol),buffer in list(minutes.items()):
        if s!=source: continue
        buffer.prune(now)
        samples=trades.get((s,symbol))
        if samples is not None and time.monotonic()-latest.get((s,symbol),0)>360:
            samples.clear()
    return sum(1 for (s,_),t in latest.items() if s==source and time.monotonic()-t<180)
