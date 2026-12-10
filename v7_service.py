import math
import os
import market_ws
import time
import core
from liquidity_v7 import analyze

FRAMES = {"1m":60,"5m":300,"15m":900,"1h":3600,"4h":14400,"1d":86400}
TASKS = ["ورود دقیق","تأیید ساختار","شکست جعلی","نقدینگی","روند اصلی","جهت کلی"]
def closed(rows, seconds, now=None):
    now = time.time() if now is None else now
    return sorted([r for r in rows if float(r[0])/1000+seconds <= now],key=lambda r:float(r[0]))

def trend(rows):
    c=[float(r[4]) for r in rows]
    if len(c)<50: return "N/A"
    a,b=sum(c[-20:])/20,sum(c[-50:])/50
    return "UP" if a>b else "DOWN" if a<b else "FLAT"

def risk_check(direction, entry, stop, targets, min_rr=2, max_stop=.02):
    if direction not in ("LONG","SHORT") or not all(math.isfinite(x) for x in (entry,stop,min_rr,max_stop)):
        return {"status":"INVALID DATA"}
    sign=1 if direction=="LONG" else -1
    risk=sign*(entry-stop)
    if entry<=0 or risk<=0 or risk/entry>max_stop: return {"status":"STOP DISTANCE"}
    valid=[t for t in targets if math.isfinite(t) and sign*(t-entry)>0]
    if not valid: return {"status":"NO TARGET"}
    target=min(valid,key=lambda t:abs(t-entry))
    rr=abs(target-entry)/risk
    return {"status":"READY" if rr>=min_rr else "LOW RR","entry":entry,"stop":stop,"target":target,"rr":rr}

async def snapshot(symbol):
    async def get(sym,tf):
        if os.getenv("MARKET_WS_ENABLED","0") == "1":
            cached=market_ws.read(sym,tf,100)
            if cached is not None:
                return cached
            # Seed from a known venue only; never label generic fallback as Binance.
            sources=[]
            if not core.binance_blocked():
                sources.append(("binance",lambda:core.http_get(f"{core.BINANCE}/fapi/v1/klines",{"symbol":sym,"interval":tf,"limit":101})))
            sources.extend([("bybit",lambda:core.bybit_klines(sym,tf,101)),("okx",lambda:core.okx_klines(sym,tf,101))])
            for source,fetch in sources:
                raw=await fetch()
                if not isinstance(raw,list):
                    continue
                for row in closed(raw,FRAMES[tf]):
                    market_ws.ingest(source,sym,tf,row)
                cached=market_ws.read(sym,tf,100)
                if cached is not None:
                    return cached
            return []
        return closed(await core.klines(sym,tf,100) or [],FRAMES[tf])
    rows={}
    for tf in FRAMES:
        rows[tf]=await get(symbol,tf)
    btc={}
    for tf in ("15m","1h","4h"):
        btc[tf]=await get("BTCUSDT",tf)
    trends={tf:trend(r) for tf,r in rows.items()}
    relative={}
    for tf,b in btc.items():
        a=rows[tf]
        if len(a)>1 and len(b)>1 and a[-1][0]==b[-1][0] and a[-2][0]==b[-2][0]:
            relative[tf]=100*((float(a[-1][4])/float(a[-2][4]))/(float(b[-1][4])/float(b[-2][4]))-1)
        else: relative[tf]=None
    structure={tf:analyze(rows[tf]) for tf in ("1m","5m","15m","1h")}
    result={"symbol":symbol,"trends":trends,"relative_btc_pct":relative,"btc_trend":trend(btc["1h"]),"structure":structure,"decision":{"status":"WAIT"}}
    r=rows["5m"]
    if any(len(rows[tf]) < 50 or time.time() - (float(rows[tf][-1][0])/1000 + FRAMES[tf]) > 2*FRAMES[tf] for tf in FRAMES):
        result["decision"]={"status":"STALE OR MISSING DATA"}
        return result
    events=structure["5m"]["events"]
    event=next((e for e in reversed(events) if e["type"]=="RETEST" and e["bar"]==len(r)-1),None)
    if not event: return result
    side=event["direction"]
    sweep=next((e for e in reversed(structure["15m"]["events"]) if e["type"]=="SWEEP" and e["direction"]==side),None)
    if sweep is None or float(rows["15m"][sweep["bar"]][0])+900000 > float(r[-1][0])+300000 or float(r[-1][0])+300000-(float(rows["15m"][sweep["bar"]][0])+900000)>3600000:
        result["decision"]={"status":"NO RECENT 15M SWEEP"}
        return result
    expected="UP" if side=="LONG" else "DOWN"
    if any(trends[t]!=expected for t in ("1d","4h","5m","1m")):
        result["decision"]={"status":"TREND CONFLICT"}
        return result
    targets=[x["price"] for x in structure["1h"]["levels"] if x["side"]==("BSL" if side=="LONG" else "SSL")]
    result["decision"]=dict(risk_check(side,event["entry_reference"],event["stop_reference"],targets),direction=side,setup_ms=int(r[-1][0]))
    return result
