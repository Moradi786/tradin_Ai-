"""Research-only OKX archive aggregation with explicit size conversion."""
import csv,math
def aggregate(stream,inst,start,end,factor):
    if not math.isfinite(factor) or factor<=0: raise ValueError("invalid factor")
    totals={}
    previous_id=None
    direction=0
    for row in csv.DictReader(stream):
        if row["instrument_name"]!=inst: raise ValueError("wrong instrument")
        ident=int(row["trade_id"])
        if previous_id is not None:
            step=1 if ident>previous_id else -1 if ident<previous_id else 0
            if not step or (direction and step!=direction): raise ValueError("duplicate or nonmonotonic trade ID")
            direction=step
        previous_id=ident
        t=int(row["created_time"])
        p=float(row["price"]); size=float(row["size"])
        side=row["side"]
        if not all(math.isfinite(x) and x>0 for x in (p,size)) or side not in ("buy","sell"): raise ValueError("invalid trade")
        if not start*1000<=t<end*1000: continue
        minute=t//60000*60
        q=p*size*factor
        a=totals.setdefault(minute,[0.,0.,0])
        a[0]+=q; a[1]+=q if side=="buy" else -q; a[2]+=1
    return totals
def reconcile(totals,candles,start,end):
    if len(candles)!=(end-start)//60: return None
    out=[]
    for i,r in enumerate(candles):
        if r[0]!=start+i*60: return None
        q,d,n=totals.get(r[0],(0.,0.,0))
        v=r[5]
        if not all(math.isfinite(x) for x in (q,d,v)) or v<0 or abs(d)>q: return None
        if r[0] not in totals and v!=0: return None
        if abs(q-v)>max(1e-8,v*.001): return None
        out.append((r[0],q,d,n))
    return out
