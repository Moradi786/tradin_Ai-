"""Strict same-venue research CVD window; never promotes uncertified inputs."""
import math

def build(candles,archive,live,end,count=1260):
    try:
        return _build(candles,archive,live,end,count)
    except (TypeError,ValueError,IndexError,OverflowError):
        return None

def _build(candles,archive,live,end,count):
    if type(end) is not int or end%60 or type(count) is not int or count<=0:
        return None
    start=end-count*60
    prices={}
    for r in candles:
        t=r[0]
        if not start<=t<end: continue
        if t%60 or t in prices: return None
        prices[t]=r
    values={}
    for rows in (archive,live):
        seen=set()
        for t,q,d in rows:
            if isinstance(t,str): t=int(t)
            if isinstance(q,str): q=float(q)
            if isinstance(d,str): d=float(d)
            if not start<=t<end: continue
            if t%60 or t in seen or not all(math.isfinite(x) for x in (q,d)) or q<0 or abs(d)>q: return None
            seen.add(t)
            if t in values:
                oq,od=values[t]
                if abs(q-oq)>max(1e-8,oq*.001) or abs(d-od)>max(1e-8,oq*.001): return None
            else: values[t]=(q,d)
    if len(prices)!=count or len(values)!=count: return None
    result=[]; cvd=0.
    for t in range(start,end,60):
        if t not in prices or t not in values: return None
        q,d=values[t]; v=prices[t][5]
        if not math.isfinite(v) or v<0 or abs(q-v)>max(1e-8,v*.001): return None
        cvd+=d
        if not math.isfinite(cvd): return None
        result.append((t,q,d,cvd))
    return result
