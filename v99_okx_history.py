"""Independent OKX price history; missing taker delta stays None."""
import asyncio,math
import core
async def history(symbol,start,end,max_pages=65):
    rows={}
    cursor=end
    for _ in range(max_pages):
        if cursor<=start: break
        data=await core.http_get("https://www.okx.com/api/v5/market/history-candles",{"instId":symbol.removesuffix("USDT")+"-USDT-SWAP","bar":"1m","after":str(cursor*1000),"limit":"300"})
        if not isinstance(data,dict) or str(data.get("code"))!="0": break
        oldest=cursor
        for row in data.get("data",[]):
            try:
                t=int(row[0])//1000
                o,h,l,c,q=map(float,(row[1],row[2],row[3],row[4],row[7]))
                if t<cursor: oldest=min(oldest,t)
                if start<=t<cursor and t%60==0 and str(row[8])=="1" and all(math.isfinite(x) for x in (o,h,l,c,q)) and 0<l<=min(o,c)<=max(o,c)<=h and q>=0:
                    rows[t]=(t,o,h,l,c,q,None)
            except (ValueError,TypeError,IndexError): continue
        if oldest>=cursor: break
        cursor=oldest
        await asyncio.sleep(1)
    return [rows[t] for t in sorted(rows)]
