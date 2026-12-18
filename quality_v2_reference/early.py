"""Current production EARLY rule, pinned to 4036c2e9c012."""
from core import *
def early_watch(volume: Optional[dict], lwc: Optional[dict],
                flow: Optional[dict], oi: Optional[dict] = None) -> bool:
    """Strict early warning: require aligned trend, volume, flow and OI."""
    if not volume:
        return False
    if volume.get("volume_ratio", 0) < max(EARLY_VOLUME_RATIO, 1.8):
        return False
    if abs(volume.get("price_move", 0)) > min(MAX_PRICE_MOVE, 1.0):
        return False
    if REQUIRE_TREND and volume.get("trend") not in ("UP", "DOWN"):
        return False
    if not oi or num(oi.get("change_pct")) < 0.5:
        return False
    history = oi.get("recent_oi") or []
    if len(history) != 3 or not (0 < history[0] <= history[1] < history[2]):
        return False
    if not flow:
        return False
    total = num(flow.get("inflow")) + num(flow.get("outflow"))
    if total <= 0:
        return False
    ratio = num(flow.get("netflow")) / total
    if abs(ratio) < max(flow_threshold(flow, EARLY_FLOW_RATIO), 0.08):
        return False
    buy_ratio = num(volume.get("buy_ratio"), 0.5)
    if ratio > 0 and buy_ratio < 0.55:
        return False
    if ratio < 0 and buy_ratio > 0.45:
        return False
    biases = volume.get("recent_taker_bias") or []
    if len(biases) != 3 or sum(b * ratio > 0 for b in biases) < 2:
        return False
    if REQUIRE_TREND:
        if ratio > 0 and volume["trend"] != "UP":
            return False
        if ratio < 0 and volume["trend"] != "DOWN":
            return False
    return True

