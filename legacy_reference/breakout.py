"""Early directional signals near support/resistance, before breakout confirmation."""
import os

LEVEL_LOOKBACK = max(8, int(os.getenv("LEVEL_LOOKBACK", "20")))
LEVEL_NEAR_PCT = max(0.1, float(os.getenv("LEVEL_NEAR_PCT", "0.8")))
LEVEL_WATCH_VOLUME_RATIO = max(1.0, float(os.getenv("LEVEL_WATCH_VOLUME_RATIO", "1.2")))
LEVEL_WATCH_COOLDOWN = max(60, int(os.getenv("LEVEL_WATCH_COOLDOWN", "1800")))
BREAKOUT_VOLUME_RATIO = max(1.0, float(os.getenv("BREAKOUT_VOLUME_RATIO", "1.5")))
BREAKOUT_BUFFER_PCT = max(0.0, float(os.getenv("BREAKOUT_BUFFER_PCT", "0.05")))
BREAKOUT_COOLDOWN = max(60, int(os.getenv("BREAKOUT_COOLDOWN", "1800")))
SEP = "━━━━━━━━━━━━━━━"


def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


async def analyze(symbol, volume, *, rows):
    """Use 4h support/resistance for early directional signals; breakout is secondary."""
    if not rows or len(rows) < LEVEL_LOOKBACK + 2:
        return None

    last_closed = rows[-2]
    prior = rows[-(LEVEL_LOOKBACK + 2):-2]
    if len(prior) < LEVEL_LOOKBACK:
        return None

    resistance = max(_num(row[2]) for row in prior)
    support = min(_num(row[3]) for row in prior)
    close = _num(last_closed[4])
    price = _num((volume or {}).get("price")) or close
    vol_ratio = _num((volume or {}).get("volume_ratio"))
    buy_ratio = _num((volume or {}).get("buy_ratio"), 0.5)
    if not support or not resistance or not price or not close:
        return None

    support_distance = abs(price - support) / support * 100
    resistance_distance = abs(resistance - price) / resistance * 100

    # Send directional signals BEFORE a breakout. Require volume expansion and
    # a directional buying/selling bias; the signal does not wait for candle close
    # beyond support/resistance.
    if vol_ratio >= LEVEL_WATCH_VOLUME_RATIO:
        if support_distance <= LEVEL_NEAR_PCT and price >= support and buy_ratio >= 0.50:
            return {"kind": "EARLY", "direction": "LONG", "level_type": "SUPPORT",
                    "support": support, "resistance": resistance, "price": price,
                    "distance_pct": support_distance, "volume_ratio": vol_ratio,
                    "buy_ratio": buy_ratio, "close": close}
        if resistance_distance <= LEVEL_NEAR_PCT and price <= resistance and buy_ratio <= 0.50:
            return {"kind": "EARLY", "direction": "SHORT", "level_type": "RESISTANCE",
                    "support": support, "resistance": resistance, "price": price,
                    "distance_pct": resistance_distance, "volume_ratio": vol_ratio,
                    "buy_ratio": buy_ratio, "close": close}

    # Optional later confirmation remains available if price moves beyond a level.
    buffer = BREAKOUT_BUFFER_PCT / 100.0
    if close > resistance * (1 + buffer) and vol_ratio >= BREAKOUT_VOLUME_RATIO and buy_ratio >= 0.52:
        return {"kind": "BREAKOUT", "direction": "LONG", "support": support,
                "resistance": resistance, "price": price, "close": close,
                "volume_ratio": vol_ratio, "buy_ratio": buy_ratio}
    if close < support * (1 - buffer) and vol_ratio >= BREAKOUT_VOLUME_RATIO and buy_ratio <= 0.48:
        return {"kind": "BREAKOUT", "direction": "SHORT", "support": support,
                "resistance": resistance, "price": price, "close": close,
                "volume_ratio": vol_ratio, "buy_ratio": buy_ratio}
    return None

