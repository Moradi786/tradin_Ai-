"""Closed-candle structural analysis. Liquidity values are volume proxies, not orders."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Candle:
    high: float
    low: float
    close: float
    volume: float

def analyze(rows, pivot=3, tolerance=.0015, limit=20):
    # Exchange rows must already be closed, ordered and normalized.
    bars = [Candle(float(r[2]), float(r[3]), float(r[4]), float(r[5])) for r in rows]
    levels, gaps, events = [], [], []
    last = {"BSL": None, "SSL": None}
    pending = None
    for i, b in enumerate(bars):
        for level in levels[:]:
            side, price = level["side"], level["price"]
            hit = b.high > price if side == "BSL" else b.low < price
            if hit:
                levels.remove(level)
                sweep = b.close < price if side == "BSL" else b.close > price
                if sweep:
                    direction = "SHORT" if side == "BSL" else "LONG"
                    key = last["SSL" if side == "BSL" else "BSL"]
                    events.append({"bar": i, "type": "SWEEP", "direction": direction, "price": price})
                    if key is not None and (key < b.close if direction == "SHORT" else key > b.close):
                        pending = {"direction": direction, "key": key, "stop": b.high if direction == "SHORT" else b.low, "bar": i, "stage": "KEY BREAK"}
        if pending and i > pending["bar"]:
            short = pending["direction"] == "SHORT"
            invalid = b.high >= pending["stop"] if short else b.low <= pending["stop"]
            if invalid or i - pending["bar"] > 30:
                pending = None
            elif pending["stage"] == "KEY BREAK" and (b.close < pending["key"] if short else b.close > pending["key"]):
                pending["stage"] = "RETEST"
                pending["break_bar"] = i
                events.append({"bar": i, "type": "KEY_BREAK", "direction": pending["direction"]})
            elif pending["stage"] == "RETEST" and i > pending["break_bar"]:
                key = pending["key"]
                if (b.high >= key and b.close < key) if short else (b.low <= key and b.close > key):
                    events.append({"bar": i, "type": "RETEST", "direction": pending["direction"], "entry_reference": b.close, "stop_reference": pending["stop"]})
                    pending = None
        for g in gaps[:]:
            if g["side"] == 1 and b.close < g["bottom"] or g["side"] == -1 and b.close > g["top"]:
                if g["inverted"]:
                    gaps.remove(g)
                else:
                    g["side"] *= -1
                    g["inverted"] = True
                    g["fill"] = 0.0
                continue
            depth = (g["top"] - b.low) if g["side"] == 1 else (b.high - g["bottom"])
            g["fill"] = max(g["fill"], min(1., max(0., depth / (g["top"] - g["bottom"]))))
        if i >= 2:
            old = bars[i-2]
            if b.low > old.high:
                gaps.append({"side": 1, "top": b.low, "bottom": old.high, "fill": 0., "inverted": False})
            elif b.high < old.low:
                gaps.append({"side": -1, "top": old.low, "bottom": b.high, "fill": 0., "inverted": False})
        gaps = gaps[-limit:]
        if i >= 2*pivot:
            j = i-pivot
            center = bars[j]
            neighbors = bars[j-pivot:j] + bars[j+1:i+1]
            for side, price, valid in (
                ("BSL", center.high, all(center.high > x.high for x in neighbors)),
                ("SSL", center.low, all(center.low < x.low for x in neighbors)),
            ):
                if not valid:
                    continue
                last[side] = price
                match = next((x for x in levels if x["side"] == side and abs(x["price"]-price) <= price*tolerance), None)
                if match:
                    match["touches"] += 1
                    match["volume_proxy"] += center.volume
                else:
                    levels.append({"side": side, "price": price, "touches": 1, "volume_proxy": center.volume, "confirmed_bar": i})
        levels = levels[-limit:]
    return {"levels": levels, "gaps": gaps, "events": events[-30:], "setup": pending}
