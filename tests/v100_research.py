"""Research only. No live imports, orders or Telegram."""
import math,statistics

def features(rows, funding, oi=None):
    if len(rows)!=18000 or any(b[0]-a[0]!=60 for a,b in zip(rows,rows[1:])):
        raise ValueError("incomplete history")
    end=rows[-1][0]+60
    trend=rows[-1][4]/rows[0][4]-1
    q=sum(r[5] for r in rows[-1260:])
    d=sum(r[6] for r in rows[-1260:])
    rates=[(t,v) for t,v in funding.items() if t<end]
    latest=max(rates,default=(0,None))
    rate=latest[1] if end-latest[0]<=8*3600 else None
    oi_change=None
    if oi:
        points=sorted((t,v) for t,v in oi.items() if end-86400<=t<end and math.isfinite(v) and v>0)
        if len(points)>=2 and points[-1][0]>=end-3600 and points[0][0]<=end-23*3600:
            oi_change=points[-1][1]/points[0][1]-1
    return dict(regime="bull" if trend>.05 else "bear" if trend<-.05 else "range",trend=trend,cvd_ratio=d/q if q>0 else None,funding=rate,oi_change=oi_change)

def regime_filter(model,f):
    return (model=="G" and f["regime"]=="range") or (model=="F" and f["regime"] in ("bull","bear"))

def correlation(a,b):
    if len(a)!=len(b) or len(a)<30: return None
    if not all(math.isfinite(x) for x in [*a,*b]): return None
    try: return statistics.correlation(a,b)
    except statistics.StatisticsError: return None

def admit(symbol,active,returns,max_positions=3,threshold=.75):
    if symbol in active or len(active)>=max_positions: return False
    for other in active:
        a,b=returns.get(symbol,{}),returns.get(other,{})
        keys=sorted(set(a)&set(b))[-168:]
        corr=correlation([a[k] for k in keys],[b[k] for k in keys])
        if corr is None or corr>=threshold: return False
    return True

def equity_drawdown(marks):
    """Marks must be chronological total portfolio equity, including open P&L."""
    peak=0.; dd=0.
    for value in marks:
        if not math.isfinite(value) or value<0: raise ValueError("invalid equity")
        peak=max(peak,value)
        if peak: dd=max(dd,(peak-value)/peak)
    return dd

def passes(model,f):
    """Frozen V100 filter shared by shadow and historical runs."""
    return (regime_filter(model,f)
            and all(f[k] is not None and math.isfinite(f[k]) for k in ("cvd_ratio","funding","oi_change"))
            and f["cvd_ratio"]<0 and f["funding"]>=0 and f["oi_change"]>=0)
