from core import *

def detect_signal(rsi_data, volume, flow, btc, market,
                  oi=None, fg=None, strict_analysis=None) -> Optional[str]:
    if not rsi_data or not volume:
        return None

    r15, r1h, r4h = rsi_data["15m"], rsi_data["1h"], rsi_data["4h"]
    if None in (r15, r1h, r4h):
        return None

    flow_dir = flow_direction(flow)

    # ---------------- MARKET CONFLUENCE ----------------
    # EMA score and the independent 5-indicator alignment must agree.
    # If score history is missing, the helper preserves the legacy 3-of-5 rule.
    market_long_ok = market_direction_confirmed(
        market, "LONG", MARKET_SCORE_ENABLED, MARKET_SCORE_LONG,
        MARKET_SCORE_SHORT, MARKET_SCORE_MIN_ALIGNMENT,
    )
    market_short_ok = market_direction_confirmed(
        market, "SHORT", MARKET_SCORE_ENABLED, MARKET_SCORE_LONG,
        MARKET_SCORE_SHORT, MARKET_SCORE_MIN_ALIGNMENT,
    )

    # ---------------- TREND (EMA200 1H) ----------------
    # In quality-first mode, missing/unknown trend is not treated as confirmation.
    trend = volume.get("trend") or "UNKNOWN"
    trend_ok_long = trend_ok_short = True
    if REQUIRE_TREND:
        trend_ok_long = trend == "UP"
        trend_ok_short = trend == "DOWN"

    # ---------------- OI / SENTIMENT ----------------
    # پیش‌فرض غیرفعال‌اند تا سیگنال بیش از حد سخت‌گیرانه نشود.

    oi_ok_long = oi_ok_short = True
    if REQUIRE_OI_RISING and oi:
        oi_ok_long = oi["change_pct"] > 0
        oi_ok_short = oi["change_pct"] > 0

    fg_ok_long = fg_ok_short = True
    if fg:
        if FEAR_GREED_MAX_LONG > 0:
            fg_ok_long = fg["value"] < FEAR_GREED_MAX_LONG
        if FEAR_GREED_MIN_SHORT > 0:
            fg_ok_short = fg["value"] > FEAR_GREED_MIN_SHORT

    # ---------------- LONG ----------------
    if all([
        r15 <= LONG_RSI_15M and r1h <= LONG_RSI_1H and r4h <= LONG_RSI_4H,
        volume["volume_ratio"] >= VOLUME_MULTIPLIER,
        flow_dir == "BULLISH" or volume["buy_ratio"] >= 0.55,
        btc["direction"] == "BULLISH",
        market_long_ok,
        trend_ok_long,
        oi_ok_long,
        fg_ok_long,
    ]):
        candidate = "LONG"
    else:
        candidate = None

    if candidate == "LONG":
        if not STRICT_SIGNAL_MODE:
            return candidate
        quality = strict_signal_quality(candidate, rsi_data, volume, flow, btc, market, oi, strict_analysis or {})
        if quality["score"] >= STRICT_MIN_SCORE and quality["passed"] >= STRICT_MIN_CONFIRMATIONS and quality["mandatory"]:
            volume["strict_quality"] = quality
            volume.update(apply_atr_risk_levels(candidate, volume))
            return candidate

    # ---------------- SHORT ----------------
    if all([
        r15 >= SHORT_RSI_15M and r1h >= SHORT_RSI_1H and r4h >= SHORT_RSI_4H,
        volume["volume_ratio"] >= VOLUME_MULTIPLIER,
        flow_dir == "BEARISH" or volume["buy_ratio"] <= 0.45,
        btc["direction"] == "BEARISH",
        market_short_ok,
        trend_ok_short,
        oi_ok_short,
        fg_ok_short,
    ]):
        candidate = "SHORT"
    else:
        candidate = None

    if candidate is None:
        return None
    if not STRICT_SIGNAL_MODE:
        return candidate
    quality = strict_signal_quality(candidate, rsi_data, volume, flow, btc, market, oi, strict_analysis or {})
    if quality["score"] < STRICT_MIN_SCORE or quality["passed"] < STRICT_MIN_CONFIRMATIONS or not quality["mandatory"]:
        return None
    volume["strict_quality"] = quality
    volume.update(apply_atr_risk_levels(candidate, volume))
    return candidate

