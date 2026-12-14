"""Offline candidate adapter; no live orders or messaging."""
from v99_shadow import detect
from v100_research import features, regime_filter
import math

SCENARIOS=((.0015,0),(.0015,.0002),(.0015,.0005),(.0015,.001),(.0025,.001),(.0035,.002))

def candidates(symbol,rows,funding,oi):
    f=features(rows,funding,oi)
    baseline=[]; filtered=[]
    for model,t,ref,stop in detect([r[:5] for r in rows],[r[5:] for r in rows]):
        if t!=rows[-1][0]+60: raise ValueError("unexpected setup time")
        candidate=(symbol,model,stop)
        baseline.append(candidate)
        # Frozen exploratory hypothesis; missing context fails closed.
        if regime_filter(model,f) and all(f[k] is not None and math.isfinite(f[k]) for k in ("cvd_ratio","funding","oi_change")) and f["cvd_ratio"]<0 and f["funding"]>=0 and f["oi_change"]>=0:
            filtered.append(candidate)
    return baseline,filtered,f
