"""Independent exchange research windows; no cross-exchange candle stitching."""
import math
def validate(rows,end,count=18000):
    if len(rows)!=count: return False
    for i,r in enumerate(rows):
        if len(r)!=7 or not all(math.isfinite(x) for x in r): return False
        t,o,h,l,c,q,d=r
        if t!=end-(count-i)*60 or not 0<l<=min(o,c)<=max(o,c)<=h or q<0 or abs(d)>q: return False
    return True
def select(windows,end,approved=("binance",),count=18000):
    for source in approved:
        rows=windows.get(source,[])
        if validate(rows,end,count): return source,rows
    return None,[]
