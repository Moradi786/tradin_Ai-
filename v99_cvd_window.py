"""Strict same-venue research CVD window; never promotes uncertified inputs."""
import math
def build(candles,archive,live,end,count=1260):
    start=end-count*60
    prices={r[0]:r for r in candles if start<=r[0]<end}
    values={}
    for rows in (archive,live):
        seen=set()
        for t,q,d in rows:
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
        result.append((t,q,d,cvd))
    return result
