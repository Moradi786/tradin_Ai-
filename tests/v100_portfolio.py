"""Offline short-only portfolio replay. Signals must be known before entry minute."""
from dataclasses import dataclass
import math
from v100_research import admit

@dataclass
class Position:
    symbol:str
    entry:float
    stop:float
    risk:float
    qty:float
    opened:int
    stage:int=0
    remaining:float=1.
    pnl:float=0.

def replay(minutes, initial=10000., risk_fraction=.005, fee=.0015, slip=.0005):
    """minutes yields (timestamp, bars, funding, candidates, causal_returns).
    bars maps symbol to (open,high,low,close); candidates are (symbol,model,stop).
    Funding maps symbol to rate at timestamp. All prices are trade-price proxies.
    """
    if initial<=0 or not 0<risk_fraction<=.01 or min(fee,slip)<0: raise ValueError("invalid configuration")
    cash=initial; active={}; trades=[]; marks=[]; peak=initial; dd=0.; previous=None
    def close(p,price,fraction):
        nonlocal cash
        fill=price*(1+slip)
        qty=p.qty*fraction
        pnl=qty*(p.entry-fill)-qty*fill*fee
        cash+=pnl; p.pnl+=pnl; p.remaining-=fraction
    for t,bars,funding,candidates,returns in minutes:
        if previous is not None and t!=previous+60: raise ValueError("minute gap")
        previous=t
        for symbol in set(active)|{c[0] for c in candidates}:
            o,h,l,c=bars[symbol]
            if not all(math.isfinite(x) for x in (o,h,l,c)) or not 0<l<=min(o,c)<=max(o,c)<=h: raise ValueError("invalid bar")
        for s,p in active.items():
            rate=funding.get(s,0.)
            if not math.isfinite(rate): raise ValueError("invalid funding")
            amount=p.qty*p.remaining*bars[s][0]*rate
            cash+=amount; p.pnl+=amount
        equity=cash+sum(p.qty*p.remaining*(p.entry-bars[s][0]) for s,p in active.items())
        for s,model,stop in sorted(candidates):
            if model not in ("G","F") or not admit(s,active,returns): continue
            entry=bars[s][0]*(1-slip); risk=stop-entry
            if not math.isfinite(stop) or risk<=0 or entry-5*risk<=0 or equity<=0: continue
            if (2*fee+2*slip)*entry/risk>.5: continue
            qty=min(equity*risk_fraction/risk,equity/3/entry)
            if sum(p.qty*p.remaining*bars[k][0] for k,p in active.items())+qty*entry>equity: continue
            p=Position(s,entry,stop,risk,qty,t)
            charge=qty*entry*fee; cash-=charge; p.pnl-=charge
            active[s]=p
        for s,p in list(active.items()):
            o,h,l,c=bars[s]
            if h>=p.stop:
                close(p,max(o,p.stop),p.remaining)
            else:
                while p.stage<3 and l<=p.entry-(2,3,5)[p.stage]*p.risk:
                    close(p,p.entry-(2,3,5)[p.stage]*p.risk,(.5,.25,.25)[p.stage])
                    p.stage+=1
                    if p.stage==1: p.stop=p.entry
                if p.remaining>0 and t-p.opened>=4319*60: close(p,c,p.remaining)
            if p.remaining<=1e-10:
                trades.append((s,t,p.pnl)); del active[s]
        equity=cash+sum(p.qty*p.remaining*(p.entry-bars[s][3]) for s,p in active.items())
        peak=max(peak,equity); dd=max(dd,(peak-equity)/peak)
        marks.append((t,equity))
        if equity<=0: break
    gains=sum(x[2] for x in trades if x[2]>0); losses=-sum(x[2] for x in trades if x[2]<0)
    return dict(equity=marks[-1][1] if marks else initial,max_drawdown=dd,profit_factor=gains/losses if losses else None,closed=trades,open_positions=len(active),marks=marks)
