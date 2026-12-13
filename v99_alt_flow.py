"""Research only: never substitute these trades for Binance model inputs."""
import math
def normalize(source,trade):
    if source=="bybit":
        t=int(trade["T"]); p=float(trade["p"]); size=float(trade["v"]); side=trade["S"].lower(); ident=str(trade["i"])
    elif source=="okx":
        t=int(trade["ts"]); p=float(trade["px"]); size=float(trade["sz"]); side=trade["side"].lower(); ident=str(trade["tradeId"])
    else: raise ValueError("unsupported source")
    if side not in ("buy","sell") or not ident or not all(math.isfinite(x) and x>0 for x in (p,size)): raise ValueError("invalid trade")
    # OKX size is contracts, not base asset. Caller must supply verified multiplier.
    return t,p,size,side,ident
def imbalance(source,trades,contract_multiplier=None):
    if source=="okx" and (contract_multiplier is None or not math.isfinite(contract_multiplier) or contract_multiplier<=0):
        raise ValueError("verified base contract multiplier required")
    factor=contract_multiplier if source=="okx" else 1
    seen=set(); quote=delta=0.
    for trade in trades:
        t,p,size,side,ident=normalize(source,trade)
        if ident in seen: continue
        seen.add(ident)
        q=p*size*factor
        quote+=q; delta+=q if side=="buy" else -q
    return quote,delta
