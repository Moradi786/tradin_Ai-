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
    targets:tuple=(2.,3.,5.)
    stage:int=0
    remaining:float=1.
    pnl:float=0.

def replay(minutes, initial=10000., risk_fraction=.005, fee=.0015, slip=.0005, liquidate=False, policy=None):
    """minutes yields (timestamp, bars, funding, candidates, causal_returns).
    bars maps symbol to (open,high,low,close); candidates are (symbol,model,stop).
    Funding maps symbol to rate at timestamp. All prices are trade-price proxies.
    """
    if initial<=0 or not 0<risk_fraction<=.01 or min(fee,slip)<0: raise ValueError("invalid configuration")
    fees=slippage=funding_net=0.
    reversals=0
    cash=initial; active={}; trades=[]; marks=[]; peak=initial; dd=0.; previous=None
    def close(p,price,fraction):
        nonlocal cash,fees,slippage
        fill=price*(1+slip)
        qty=p.qty*fraction
        fees+=qty*fill*fee
        slippage+=qty*(fill-price)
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
            funding_net+=amount; cash+=amount; p.pnl+=amount
        equity=cash+sum(p.qty*p.remaining*(p.entry-bars[s][0]) for s,p in active.items())
        for s,model,stop in sorted(candidates):
            if model not in ("G","F") or not admit(s,active,returns): continue
            entry=bars[s][0]*(1-slip); risk=stop-entry
            if not math.isfinite(stop) or risk<=0 or entry-5*risk<=0 or equity<=0: continue
            targets=(2.,3.,5.)
            budget=.5
            if policy is not None:
                targets,budget=policy(s,t,model)
            if (2*fee+2*slip)*entry/risk>budget: continue
            qty=min(equity*risk_fraction/risk,equity/3/entry)
            if sum(p.qty*p.remaining*bars[k][0] for k,p in active.items())+qty*entry>equity: continue
            p=Position(s,entry,stop,risk,qty,t,targets=targets)
            slippage+=qty*(bars[s][0]-entry)
            charge=qty*entry*fee; fees+=charge; cash-=charge; p.pnl-=charge
            active[s]=p
        for s,p in list(active.items()):
            o,h,l,c=bars[s]
            if h>=p.stop:
                close(p,max(o,p.stop),p.remaining)
            else:
                while p.stage<3 and l<=p.entry-p.targets[p.stage]*p.risk:
                    close(p,p.entry-p.targets[p.stage]*p.risk,(.5,.25,.25)[p.stage])
                    p.stage+=1
                    if p.stage==1:
                        p.stop=p.entry
                        # OHLC cannot order later touches. Assume a return to
                        # entry before crediting any further targets if possible.
                        if h>=p.stop:
                            close(p,p.stop,p.remaining)
                            reversals+=1
                            break
                if p.remaining>0 and t-p.opened>=4319*60: close(p,c,p.remaining)
            if p.remaining<=1e-10:
                trades.append((s,t,p.pnl)); del active[s]
        equity=cash+sum(p.qty*p.remaining*(p.entry-bars[s][3]) for s,p in active.items())
        peak=max(peak,equity); dd=max(dd,(peak-equity)/peak)
        marks.append((t,equity))
        if equity<=0: break
    # Close remaining shorts at the last close with full exit costs.
    forced=len(active) if liquidate else 0
    if forced:
        for s,p in active.items():
            close(p,bars[s][3],p.remaining)
            trades.append((s,t,p.pnl))
        active.clear()
        marks[-1]=(t,cash)
        dd=max(dd,(peak-cash)/peak)
    gains=sum(x[2] for x in trades if x[2]>0); losses=-sum(x[2] for x in trades if x[2]<0)
    final=marks[-1][1] if marks else initial
    wins=sum(x[2]>0 for x in trades)
    return dict(net_return=float(final/initial-1),wins=int(wins),
                win_rate=float(wins/len(trades)) if trades else None,
                gross_profit=float(gains),gross_loss=float(losses),
                fees=float(fees),slippage=float(slippage),funding_net=float(funding_net),
                trading_cost=float(fees+slippage),net_cost=float(fees+slippage-funding_net),
                forced_exits=forced,same_bar_reversals=reversals,
                equity=marks[-1][1] if marks else initial,max_drawdown=dd,profit_factor=gains/losses if losses else None,closed=trades,open_positions=len(active),marks=marks)
