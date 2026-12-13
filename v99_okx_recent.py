"""Bounded public OKX trade history gap recovery, research only."""
import asyncio,math
import core
from v99_delta_validation import reconcile
async def recover(symbol,candles,factor,max_pages=5):
    if not candles or not math.isfinite(factor) or factor<=0: return []
    start=min(r[0] for r in candles)*1000
    end=(max(r[0] for r in candles)+60)*1000
    inst=symbol[:-4]+"-USDT-SWAP"
    trades=[]; cursor=None; oldest=None; newest=None
    for _ in range(max_pages):
        params={"instId":inst,"limit":"100","type":"1"}
        if cursor is not None: params["after"]=cursor
        data=await core.http_get("https://www.okx.com/api/v5/market/history-trades",params)
        if not data or data.get("code")!="0" or not data.get("data"): break
        page=data["data"]
        try:
            parsed=[(int(x["ts"]),float(x["px"]),float(x["sz"]),x["side"],x["tradeId"]) for x in page]
            ids=[int(x[4]) for x in parsed]
            if any(a<=b for a,b in zip(ids,ids[1:])) or (cursor is not None and ids[0]>=int(cursor)): return []
            if any(a-b!=1 for a,b in zip(ids,ids[1:])) or (cursor is not None and int(cursor)-ids[0]!=1): return []
            if any(a[0]<b[0] for a,b in zip(parsed,parsed[1:])): return []
            if trades and trades[-1][0]<parsed[0][0]: return []
            if newest is None: newest=parsed[0][0]
            cursor=str(ids[-1])
            oldest=min(x[0] for x in parsed)
            trades.extend(parsed)
        except (KeyError,ValueError,TypeError): return []
        if oldest<start: break
        await asyncio.sleep(.5)
    if oldest is None: return []
    out=[]
    for row in candles:
        minute=row[0]
        if oldest>=minute*1000 or newest<(minute+60)*1000: continue
        if row[5]==0 and not any(minute*1000<=x[0]<(minute+60)*1000 for x in trades):
            out.append((minute,{"quote":0.,"delta":0.,"trades":0,"certified":False}))
            continue
        result=reconcile(trades,minute,row[5],factor)
        if result: out.append((minute,result))
    return out
