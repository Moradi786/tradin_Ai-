"""Pure data-quality/confirmation helpers for the ten legacy alerts only."""
import math
import time


def finite(value):
    try:
        v=float(value)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError,OverflowError):
        return None


def closed_rows(rows, step, as_of=None, limit=None, minimum=1):
    """Return a contiguous, fresh tail of fully closed OHLCV rows, or []."""
    now=time.time() if as_of is None else float(as_of)
    step_ms=step*1000
    boundary=int(now//step)*step_ms
    indexed={}
    for row in rows or []:
        try:
            t=int(row[0]); o,h,l,c,v=map(finite,row[1:6])
        except (IndexError,TypeError,ValueError):
            continue
        if t%step_ms or t+step_ms>boundary:
            continue
        if any(x is None for x in (o,h,l,c,v)) or min(o,h,l,c)<=0 or v<0 or l>min(o,c) or h<max(o,c):
            continue
        if t in indexed and indexed[t]!=row:
            return []
        indexed[t]=row
    tail=[]
    t=boundary-step_ms
    while t in indexed and (limit is None or len(tail)<limit):
        tail.append(indexed[t]); t-=step_ms
    return list(reversed(tail)) if len(tail)>=minimum else []


def taker_ratio(row,step=900):
    """Some fallback adapters deliberately place zero in missing taker fields."""
    try:
        t,close=int(row[0]),int(row[6])
        trades=int(row[8]); quote=finite(row[7]); taker=finite(row[10])
        if close!=t+step*1000-1 or trades<=0 or quote is None or quote<=0 or taker is None or not 0<=taker<=quote:
            return None
        return taker/quote
    except (IndexError,ValueError,TypeError,OverflowError):
        return None


def volume_features(rows,lookback,atr_fn,trend,as_of=None):
    """Identical closed-candle construction in live scanning and historical replay."""
    if lookback<1:
        return None
    needed=max(30,lookback+4)
    data=closed_rows(rows,900,as_of,limit=needed,minimum=needed)
    if not data:
        return None
    c=data[-1]; previous=data[-lookback-1:-1]
    avg=sum(float(x[5]) for x in previous)/len(previous)
    price,op,high,low,vol=map(float,(c[4],c[1],c[2],c[3],c[5]))
    if avg<=0 or vol<=0:
        return None
    ratios=[taker_ratio(x) for x in data[-3:]]
    valid=ratios[-1] is not None
    quote=finite(c[7]) if len(c)>7 else None
    buy=ratios[-1] if valid else 0.5
    ts=int(c[0])//1000+900
    return {
        "quality_inputs":True,"candle_ts":ts,"audit_candle_ts":ts if valid else None,
        "price":price,"last_open":op,"last_high":high,"last_low":low,
        "close_location":(price-low)/(high-low) if high>low else .5,
        "recent_volume":[float(x[5]) for x in data[-6:]],
        "recent_taker_bias":[2*r-1 for r in ratios] if all(r is not None for r in ratios) else [],
        "taker_verified":valid,"closes":[float(x[4]) for x in data],
        "highs":[float(x[2]) for x in data[:-1]],"lows":[float(x[3]) for x in data[:-1]],
        "volume":vol,"quote_volume":quote or 0,"average_volume":avg,"volume_ratio":vol/avg,
        "price_move":100*(price/op-1),"taker_buy":(quote or 0)*buy if valid else 0,
        "taker_sell":(quote or 0)*(1-buy) if valid else 0,"buy_ratio":buy,
        "trend":trend,"atr":atr_fn(data),
    }


def pressure(volume,direction,threshold=.55):
    """Real taker share and persistent direction, not a synthetic zero."""
    if not volume or volume.get("taker_verified") is False:
        return False
    sign=1 if direction in ("LONG","BULLISH") else -1
    buy=finite(volume.get("buy_ratio"))
    if buy is None or not 0<=buy<=1 or (buy<threshold if sign==1 else buy>1-threshold):
        return False
    if volume.get("quality_inputs"):
        bias=[finite(x) for x in volume.get("recent_taker_bias",[])]
        if len(bias)!=3 or any(x is None for x in bias):
            return False
        return sum(x*sign>=.04 for x in bias)>=2 and sum(x*sign for x in bias)/3>=.04
    return True


def response(volume,direction,min_location=.55):
    """A closed-candle rejection/reclaim; no chasing an extended candle."""
    if not volume or not volume.get("quality_inputs"):
        return True
    p,o,loc,atr=map(finite,(volume.get("price"),volume.get("last_open"),volume.get("close_location"),volume.get("atr")))
    if any(v is None for v in (p,o,loc,atr)) or min(p,o,atr)<=0 or not 0<=loc<=1:
        return False
    if abs(p-o)>1.5*atr:
        return False
    return (p>o and loc>=min_location) if direction in ("LONG","BULLISH") else (p<o and loc<=1-min_location)


def flow_ratio(flow):
    if not flow:
        return None
    a,b,n=map(finite,(flow.get("inflow"),flow.get("outflow"),flow.get("netflow")))
    if any(x is None for x in (a,b,n)) or min(a,b)<0 or a+b<=0:
        return None
    if abs(n-(a-b))>max(1e-8,(a+b)*.005):
        return None
    return n/(a+b)


def oi_change(oi,volume=None):
    if not oi or oi.get("quality_ok") is False:
        return None
    change=finite(oi.get("change_pct"))
    if change is None:
        return None
    if volume and volume.get("quality_inputs"):
        ts=finite(oi.get("quality_ts")); candle=volume.get("candle_ts")
        if ts is None or not candle or abs(ts-candle)>1800:
            return None
    return change


def oi_history(rows,value_key,time_key,step,now=None):
    """Chronologically validated, contiguous, positive OI measurements."""
    now=time.time() if now is None else now
    points=[]
    for row in rows:
        try:
            t=float(row[time_key]); t=t/1000 if t>1e11 else t
            v=finite(row[value_key])
        except (KeyError,ValueError,TypeError):
            return None
        if v is None or v<=0 or not math.isfinite(t) or t>now+5:
            return None
        points.append((t,v))
    points.sort()
    if len(points)<2 or now-points[-1][0]>2*step:
        return None
    if any(abs(b[0]-a[0]-step)>5 for a,b in zip(points,points[1:])):
        return None
    return {"recent_oi":[v for _,v in points[-3:]],"quality_ok":True,"quality_ts":points[-1][0],
            "current":points[-1][1],"change_pct":100*(points[-1][1]/points[0][1]-1),"candles":len(points)}


def btc_reference(rows,as_of=None):
    data=closed_rows(rows,900,as_of,minimum=5,limit=5)
    if not data or any(taker_ratio(row) is None for row in data):
        return None
    return {"ts":int(data[-1][0])//1000+900,"closes":[float(row[4]) for row in data]}


def compact_body(volume,limit=1.0):
    p,o,atr=map(finite,(volume.get("price"),volume.get("last_open"),volume.get("atr")))
    return all(v is not None for v in (p,o,atr)) and min(p,o,atr)>0 and abs(p-o)<=limit*atr


def early_activity(volume):
    """Neutral activity warning; price need not close in flow direction."""
    atr,high,low,avg=map(finite,(volume.get("atr"),volume.get("last_high"),volume.get("last_low"),volume.get("average_volume")))
    recent=[finite(x) for x in volume.get("recent_volume",[])]
    if any(v is None for v in (atr,high,low,avg)) or min(atr,avg)<=0 or high<low:
        return False
    if len(recent)<3 or any(v is None or v<0 for v in recent[-3:]):
        return False
    return compact_body(volume,1.5) and high-low>=.5*atr and sum(recent[-3:-1])>=1.5*avg


def pre_response(volume,direction):
    """A pre-breakout setup needs containment, not a fully confirmed entry."""
    if not volume.get("quality_inputs"):
        return response(volume,direction)
    loc=finite(volume.get("close_location"))
    if loc is None or not 0<=loc<=1 or not compact_body(volume,1.0):
        return False
    return loc>=.5 if direction in ("LONG","BULLISH") else loc<=.5


def level_interaction(volume,level,side):
    """A neutral watch requires a recent approach or actual intrabar contact."""
    if not volume.get("quality_inputs"):
        return True
    p,low,high,atr=map(finite,(volume.get("price"),volume.get("last_low"),volume.get("last_high"),volume.get("atr")))
    closes=[finite(x) for x in volume.get("closes",[])[-5:]]
    if any(x is None for x in (p,low,high,atr)) or min(p,low,high,atr,level)<=0 or len(closes)!=5 or any(x is None or x<=0 for x in closes):
        return False
    # Contact within 0.2% or a quarter ATR, whichever is smaller.
    tolerance=min(.002*level,.25*atr)
    contact=(low<=level+tolerance) if side=="SUPPORT" else (high>=level-tolerance)
    # A preceding close was materially farther away; use only past closes.
    approach=abs(closes[0]-level)-abs(p-level)>=min(.001*level,.25*atr)
    return contact or approach
