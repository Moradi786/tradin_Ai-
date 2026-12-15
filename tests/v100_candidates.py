"""Offline candidate adapter; no live orders or messaging."""
from v99_shadow import detect
from v100_research import features, passes

SCENARIOS=((.0015,0),(.0015,.0002),(.0015,.0005),(.0015,.001),(.0025,.001),(.0035,.002))

def candidates(symbol,rows,funding,oi):
    f=features(rows,funding,oi)
    baseline=[]; filtered=[]
    for model,t,ref,stop in detect([r[:5] for r in rows],[r[5:] for r in rows]):
        if t!=rows[-1][0]+60: raise ValueError("unexpected setup time")
        candidate=(symbol,model,stop)
        baseline.append(candidate)
        # Frozen exploratory hypothesis; missing context fails closed.
        if passes(model,f):
            filtered.append(candidate)
    return baseline,filtered,f
