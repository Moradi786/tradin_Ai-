"""Fixed hypotheses. The five post-setup candles must close before entry."""
import math

# Stop buffer in hourly ranges, range targets, trend targets (risk multiples).
PLANS={
    "structure":(0.,(2.,3.,5.),(2.,3.,5.)),
    "balanced":(.15,(1.5,2.5,3.5),(2.,3.,5.)),
    "early":(.10,(1.25,2.,3.),(1.75,2.75,4.)),
}


def select(base,context,bars,n,plan):
    """n points at the first minute after setup. Read only through n+4."""
    if n<1440 or len(bars)<n+5: raise ValueError("incomplete confirmation")
    if any(context.get(k) is None or not math.isfinite(context[k])
           for k in ("cvd_ratio","funding","oi_change")): return []
    regime=context["regime"]
    if context["cvd_ratio"]>=0 or context["funding"]<0: return []
    if regime not in ("bear","range","bull"): return []
    recent=bars[n-60:n]
    high=max(x[1] for x in recent)
    low=min(x[2] for x in recent)
    ref=recent[-1][3]
    if high<=low or ref>low+.5*(high-low): return []
    follow=bars[n:n+5]
    last=follow[-1][3]
    # Reject rebounds, excessive chase and structurally invalidated setups.
    if last>ref or last<ref-.5*(high-low): return []
    if regime=="bear":
        model="F"
        if context["oi_change"]<0 or last>=low: return []
    elif regime=="range":
        model="G"
        if context["oi_change"]<0 or max(x[1] for x in follow)<=ref: return []
    else:
        # Only a failed retest with both setup signals can fade a rising market.
        model="F"
        if {c[1] for c in base}!={"G","F"} or context["oi_change"]<0: return []
        if max(x[1] for x in follow)<=ref or last>=low: return []
    buffer=PLANS[plan][0]
    typical=sum(max(x[1] for x in bars[i:i+60])-min(x[2] for x in bars[i:i+60])
                for i in range(n-1440,n,60))/24
    return [(s,m,float(stop+buffer*typical)) for s,m,stop in base
            if m==model and max(x[1] for x in follow)<stop]


def choose(results):
    """Select on development only. Prefer positive net return with low drawdown."""
    eligible=[r for r in results if r["closed_count"]>=10]
    if not eligible: return "structure"
    return max(eligible,key=lambda r:r["net_return"]-r["max_drawdown"])["plan"]
