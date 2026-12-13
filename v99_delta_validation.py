"""Research validation; turnover agreement alone does not certify trade completeness."""
import math
def reconcile(trades,minute,turnover,multiplier,tolerance=.001):
    if not math.isfinite(multiplier) or multiplier<=0 or not math.isfinite(turnover) or turnover<=0: return None
    seen={}; quote=delta=0.
    for t,p,size,side,ident in trades:
        if not minute*1000<=t<(minute+60)*1000: continue
        if not all(math.isfinite(x) and x>0 for x in (p,size)) or side not in ("buy","sell"): return None
        row=(t,p,size,side)
        if ident in seen:
            if seen[ident]!=row: return None
            continue
        seen[ident]=row
        q=p*size*multiplier
        quote+=q; delta+=q if side=="buy" else -q
    if not seen or abs(quote-turnover)>turnover*tolerance: return None
    return {"quote":quote,"delta":delta,"trades":len(seen),"certified":False}
