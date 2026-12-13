"""Price-only history. Bybit REST klines do not expose taker delta."""
import asyncio,math
import core
async def history(symbol,start,end,max_pages=20):
    rows={}
    cursor=end
    for _ in range(max_pages):
        if cursor<=start: break
        data=await core.http_get("https://api.bybit.com/v5/market/kline",{"category":"linear","symbol":symbol,"interval":"1","start":start*1000,"end":cursor*1000-1,"limit":1000})
        if not isinstance(data,dict) or str(data.get("retCode"))!="0": break
        batch=data.get("result",{}).get("list",[])
        if not batch: break
        oldest=cursor
        for row in batch:
            t=int(row[0])//1000
            o,h,l,c,q=map(float,(row[1],row[2],row[3],row[4],row[6]))
            if start<=t<cursor and t%60==0 and all(math.isfinite(x) for x in (o,h,l,c,q)) and 0<l<=min(o,c)<=max(o,c)<=h and q>=0:
                rows[t]=(t,o,h,l,c,q,None)
                oldest=min(oldest,t)
        if oldest>=cursor: break
        cursor=oldest
        await asyncio.sleep(1)
    return [rows[t] for t in sorted(rows)]
