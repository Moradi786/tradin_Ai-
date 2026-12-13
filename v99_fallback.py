"""Fail-closed alternative G/F research. Venue-specific results never enter Binance settlement."""
import math
from v99_cvd_window import build
def choose(windows,end):
    for source in ("binance","okx","bybit"):
        item=windows.get(source)
        if not item: continue
        candles,archive,live=item
        if len(candles)!=18000: continue
        if any(len(r)<6 or r[0]!=end-(18000-i)*60 or not all(math.isfinite(x) for x in r[:6]) or not 0<r[3]<=min(r[1],r[4])<=max(r[1],r[4])<=r[2] or r[5]<0 for i,r in enumerate(candles)): continue
        flow=build(candles,archive,live,end)
        if flow is not None: return source,[r[:5] for r in candles],[(r[1],r[2]) for r in flow]
    return None,[],[]
