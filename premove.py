"""
سیگنال چهارم: PRE-MOVE (گرفتن کوین قبل از حرکت)
=============================================

هدف: کوین‌هایی که هنوز حرکت نکرده‌اند اما نشانه‌های تجمیع دارند
را زودتر از حرکت اصلی پیدا کند.

چهار نشانهٔ تجمیع (امتیازی — حداقل ۳ از ۴ لازم است؛ مقدار پیش‌فرض ۳):
  1. حجم در حال رشد است (ولی هنوز انفجار نکرده)
  2. OI صعودی = حجم پوزیشن‌های باز در حال افزایش است (به‌تنهایی جهت پول را ثابت نمی‌کند)
  3. جریان پول (taker flow) یک‌طرفه شده
  4. RSI در جهت سیگنال حرکت می‌کند (صعودی برای LONG و نزولی برای SHORT)

جهت احتمالی از علامت netflow و buy_ratio تعیین می‌شود.

سیگنال پنجم: GOLDEN ROTATION (چرخش احتمالی)
  BTC.D نزولی + ALT/BTC قوی‌تر + OI و FLOW هم‌جهت
  + حجم رشد کرده، در حالی که حرکت قیمت هنوز محدود است.

سیگنال ششم: BTC DUMP ROTATION (چرخش هنگام ریزش بیت)
  وقتی BTC نزولی و BTC.D هم نزولی است، آلت‌هایی که نسبت به
  BTC بهتر عمل می‌کنند و جریان خرید دارند هشدار می‌گیرند؛
  این برتری نسبی به معنی صعود آلت در برابر USDT نیست.

این ماژول توسط main.py ایمپورت می‌شود. منطق داده در core.py است.
"""

import os
from typing import Optional

import core
import legacy_quality as lq
from core import log, num, rsi

# ============================================================
# CONFIG
# ============================================================


def _float(name: str, default: str) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return float(default)


# با PREMOVE_ENABLED=false کامل غیرفعال می‌شود.
PREMOVE_ENABLED = os.getenv("PREMOVE_ENABLED", "true").strip().lower() in (
    "1", "true", "yes",
)

# حجم: بین این مقدار و VOLUME_MULTIPLIER (رشد کرده، ولی هنوز منفجر نشده).
PREMOVE_VOLUME_MIN = _float("PREMOVE_VOLUME_MIN", "1.2")

# قیمت نباید بیشتر از این حرکت کرده باشد (٪) — هدف «قبل از حرکت» است.
PREMOVE_MAX_PRICE_MOVE = _float("PREMOVE_MAX_PRICE_MOVE", "0.8")

# حداقل رشد OI (٪) به‌عنوان نشانهٔ ورود پول به پوزیشن‌ها.
PREMOVE_OI_MIN = _float("PREMOVE_OI_MIN", "0.5")

# حداقل نسبت یک‌طرفه بودن جریان پول (taker).
PREMOVE_FLOW_RATIO = _float("PREMOVE_FLOW_RATIO", "0.05")

# چند کندل قبل برای مقایسهٔ جهت RSI.
PREMOVE_RSI_LOOKBACK = int(os.getenv("PREMOVE_RSI_LOOKBACK", "3"))

# حداقل امتیاز لازم از ۴ نشانه.
PREMOVE_MIN_SCORE = max(1, min(4, int(os.getenv("PREMOVE_MIN_SCORE", "3"))))

# ------------------------------------------------------------
# GOLDEN ROTATION (ترکیب طلایی: چرخش پول از BTC به آلت)
# ------------------------------------------------------------

# با ROTATION_ENABLED=false غیرفعال می‌شود.
ROTATION_ENABLED = os.getenv("ROTATION_ENABLED", "true").strip().lower() in (
    "1", "true", "yes",
)

# حداقل/حداکثر برتری ۲۴ ساعتهٔ آلت نسبت به BTC (٪).
ROTATION_REL_MIN = _float("ROTATION_REL_MIN", "0.5")
# ضد تعقیب قیمت: از کوینی که جهش بزرگی کرده دیر وارد نشو.
ROTATION_REL_MAX = _float("ROTATION_REL_MAX", "8.0")
ROTATION_ALT_MAX_24H = _float("ROTATION_ALT_MAX_24H", "8.0")

# ------------------------------------------------------------
# BTC DUMP ROTATION (سیگنال ششم: ریزش BTC + ریزش BTC.D)
# ------------------------------------------------------------

# با BTCDUMP_ENABLED=false غیرفعال می‌شود.
BTCDUMP_ENABLED = os.getenv("BTCDUMP_ENABLED", "true").strip().lower() in (
    "1", "true", "yes",
)

# تغییر ۲۴ ساعتهٔ BTC باید حداکثر اینقدر باشد (٪) — یعنی بیت نزولی.
BTCDUMP_BTC_MAX = _float("BTCDUMP_BTC_MAX", "-0.5")

# حداقل برتری آلت نسبت به BTC (٪) — یعنی پیر ALT/BTC صعودی.
BTCDUMP_REL_MIN = _float("BTCDUMP_REL_MIN", "1.0")

# حداقل نسبت حجم برای تأیید توجه بازار به آلت.
BTCDUMP_VOLUME_MIN = _float("BTCDUMP_VOLUME_MIN", "1.3")
BTCDUMP_REL_MAX = _float("BTCDUMP_REL_MAX", "12.0")
BTCDUMP_ALT_MAX_24H = _float("BTCDUMP_ALT_MAX_24H", "12.0")

# Conservative 15m pre-move filter: price must be near a recent range edge.
PREMOVE_LEVEL_LOOKBACK = int(os.getenv("PREMOVE_LEVEL_LOOKBACK", "12"))
PREMOVE_LEVEL_DISTANCE_PCT = _float("PREMOVE_LEVEL_DISTANCE_PCT", "0.5")
PREMOVE_VOLUME_MAX = _float("PREMOVE_VOLUME_MAX", "2.5")


# ============================================================
# DETECTION
# ============================================================


def detect_premove(symbol: str, volume: Optional[dict],
                   flow: Optional[dict],
                   oi: Optional[dict]) -> Optional[dict]:
    """
    اگر نشانه‌های تجمیع قبل از حرکت دیده شود دیکشنری برمی‌گرداند:
      {
        "direction": "BULLISH" | "BEARISH",
        "score": 3 | 4,
        "checks": {"volume": bool, "oi": bool, "flow": bool, "rsi": bool},
        "rsi": {"current": float, "previous": float} | None
      }
    در غیر این صورت None.

    نکته: هیچ درخواست جدیدی به بایننس نمی‌زند — همهٔ ورودی‌ها
    از scan_symbol پاس داده می‌شوند (مهم برای rate-limit).
    """
    if not PREMOVE_ENABLED or not volume:
        return None

    closes = volume.get("closes") or []

    # Conservative mode: reject candles already expanding or chasing a volume spike.
    if abs(num(volume.get("price_move"))) > PREMOVE_MAX_PRICE_MOVE:
        return None
    if num(volume.get("volume_ratio")) > PREMOVE_VOLUME_MAX:
        return None

    checks = {}

    # ۱) حجم در حال رشد (ولی زیر آستانهٔ سیگنال نهایی)
    checks["volume"] = PREMOVE_VOLUME_MIN <= volume["volume_ratio"] <= PREMOVE_VOLUME_MAX
    if volume["volume_ratio"] >= core.VOLUME_MULTIPLIER:
        # A controlled volume expansion may precede a break, but only
        # while price remains compressed. No chase of the expanding bar.
        checks["volume"] = checks["volume"] and lq.compact_body(volume,.5)

    # ۲) OI صعودی = افزایش پوزیشن‌های باز؛ به‌تنهایی جهت پول را ثابت نمی‌کند
    change=lq.oi_change(oi,volume)
    checks["oi"] = change is not None and change >= max(PREMOVE_OI_MIN, 0.5)

    # ۳) جریان پول یک‌طرفه
    ratio=lq.flow_ratio(flow)
    flow_ratio_ok=ratio is not None and abs(ratio)>=PREMOVE_FLOW_RATIO
    checks["flow"] = flow_ratio_ok

    # ۴) RSI در حال حرکت در جهت سیگنال (صعودی یا نزولی)
    rsi_data = None
    checks["rsi"] = False
    if len(closes) >= 30:
        current = rsi(closes)
        previous = rsi(closes[:-max(1, PREMOVE_RSI_LOOKBACK)])
        if current is not None and previous is not None:
            rsi_data = {"current": current, "previous": previous}
            checks["rsi"] = abs(current - previous) >= 1.0

    score = sum(checks.values())
    if score < PREMOVE_MIN_SCORE:
        return None

    # --- جهت احتمالی از پول و خریدارها ---
    netflow = num(flow.get("netflow")) if flow else 0.0
    buy_ratio = volume.get("buy_ratio", 0.5)

    if not rsi_data or not all(checks.values()):
        return None
    if netflow > 0 and buy_ratio >= 0.55 and rsi_data["current"] > rsi_data["previous"]:
        direction = "BULLISH"
    elif netflow < 0 and buy_ratio <= 0.45 and rsi_data["current"] < rsi_data["previous"]:
        direction = "BEARISH"
    else:
        # پول، نسبت خرید و مومنتوم باید هم‌جهت باشند.
        return None

    if not lq.pressure(volume,direction) or not lq.pre_response(volume,direction):
        return None

    # --- فیلتر روند EMA200: حالت محافظه‌کار فقط هم‌جهت روند ---
    trend = volume.get("trend")
    if core.REQUIRE_TREND:
        if direction == "BULLISH" and trend != "UP":
            return None
        if direction == "BEARISH" and trend != "DOWN":
            return None

    # --- نقطهٔ آماده‌سازی: نزدیک سقف/کف ۱۲ کندل قبلی، قبل از شکست ---
    highs = volume.get("highs") or []
    lows = volume.get("lows") or []
    lookback = max(3, PREMOVE_LEVEL_LOOKBACK)
    if len(highs) < 2*lookback or len(lows) < 2*lookback:
        return None
    recent_high = max(num(x) for x in highs[-lookback:])
    recent_low = min(num(x) for x in lows[-lookback:])
    price = num(volume.get("price"))
    if price <= 0 or recent_high <= 0 or recent_low <= 0:
        return None
    # Require recent range compression relative to the preceding window.
    if len(highs) >= 2 * lookback and len(lows) >= 2 * lookback:
        previous_range = max(num(x) for x in highs[-2*lookback:-lookback]) - min(num(x) for x in lows[-2*lookback:-lookback])
        if previous_range <= 0 or recent_high - recent_low > previous_range:
            return None
    # Absolute cap remains small; ATR adapts the near-level distance to
    # the symbol without calling any external endpoint.
    atr=lq.finite(volume.get("atr"))
    distance_limit=PREMOVE_LEVEL_DISTANCE_PCT
    if volume.get("quality_inputs") and atr is not None and atr>0:
        distance_limit=max(distance_limit,min(.8,atr/price*100))
    if direction == "BULLISH":
        distance_pct = (recent_high - price) / price * 100
        if price >= recent_high or distance_pct > distance_limit:
            return None
    else:
        distance_pct = (price - recent_low) / price * 100
        if price <= recent_low or distance_pct > distance_limit:
            return None

    return {
        "setup": "NEAR_BREAKOUT" if direction == "BULLISH" else "NEAR_BREAKDOWN",
        "level": recent_high if direction == "BULLISH" else recent_low,
        "distance_pct": distance_pct,
        "direction": direction,
        "score": score,
        "checks": checks,
        "rsi": rsi_data,
    }


def _cached_btc_returns():
    # Reuse only fresh, already available closed 15m candles.
    import time
    candidates = [(stamp, rows) for (symbol, interval, limit), (stamp, rows) in core._candle_cache.items()
                  if symbol == "BTCUSDT" and interval == "15m" and len(rows) >= 6
                  and time.monotonic() - stamp <= 120]
    if not candidates:
        return None
    rows = max(candidates, key=lambda item: item[0])[1][:-1]
    return [num(row[4]) for row in rows[-5:]]


def _aligned_btc(volume):
    if volume.get("quality_inputs"):
        ref=volume.get("btc_reference") or {}
        if ref.get("ts") != volume.get("candle_ts"):
            return None
        return ref.get("closes")
    # Compatibility for older callers without validated candle metadata.
    return _cached_btc_returns()


def _relative_intraday(volume, btc_closes):
    alt = (volume.get("closes") or [])[-5:]
    if len(alt) != 5 or not btc_closes or len(btc_closes)!=5:
        return False
    values=[lq.finite(x) for x in alt+btc_closes]
    if any(v is None or v<=0 for v in values):
        return False
    # Ignore tiny relative fluctuations (0.10% over 15m; 0.25% over 1h).
    return all((alt[-1]/alt[-1-n])/(btc_closes[-1]/btc_closes[-1-n])-1 >= threshold
               for n,threshold in ((1,.001),(4,.0025)))


def _ticker_returns(symbol):
    if symbol=="BTCUSDT":
        return None
    tickers = core.tickers_cache.get("data") or {}
    alt,btc=tickers.get(symbol),tickers.get("BTCUSDT")
    if not alt or not btc:
        return None
    ac,bc=lq.finite(alt.get("priceChangePercent")),lq.finite(btc.get("priceChangePercent"))
    if ac is None or bc is None or min(ac,bc)<=-100:
        return None
    return ac,bc


def detect_rotation(symbol: str, volume: Optional[dict],
                    flow: Optional[dict], oi: Optional[dict],
                    market: Optional[dict]) -> Optional[dict]:
    """
    ترکیب طلایی: نشانه‌های چرخش نسبی به سمت این آلت دیده می‌شود؛
    این داده‌ها به‌تنهایی انتقال قطعی سرمایه را ثابت نمی‌کنند.

    هر ۵ شرط باید همزمان برقرار باشد:
      1. BTC.D نزولی است (از market_alignment)
      2. تغییر ۲۴ساعتهٔ آلت از BTC بهتر است (از کش tickers — درخواست اضافه نمی‌زند)
      3. OI صعودی = پول جدید وارد پوزیشن‌ها
      4. جریان پول مثبت (ورود پول)
      5. حجم رشد کرده ولی قیمت هنوز نپریده
    """
    if not ROTATION_ENABLED or not volume or not market:
        return None

    # فرصت زودهنگام فقط با روند صعودی تأییدشده.
    if core.REQUIRE_TREND and volume.get("trend") != "UP":
        return None
    if not lq.pressure(volume,"BULLISH") or not lq.response(volume,"BULLISH"):
        return None

    # ۵) حجم رشد کرده ولی قیمت هنوز حرکت نکرده
    if not (PREMOVE_VOLUME_MIN <= volume["volume_ratio"]):
        return None
    if abs(volume.get("price_move", 0)) > PREMOVE_MAX_PRICE_MOVE:
        return None

    # ۱) BTC.D نزولی و USDT.D رو به افزایش نباشد؛ افزایش USDT.D
    # معمولاً با فرار سرمایه به استیبل‌کوین‌ها سازگارتر است.
    details = market.get("long_details", {})
    short_details = market.get("short_details", {})
    if not details.get("BTC.D") or short_details.get("USDT.D"):
        return None

    # ۲) عملکرد واقعی جفت ALT/BTC از کش تیکرها (بدون درخواست اضافه).
    returns=_ticker_returns(symbol)
    if returns is None: return None
    alt_change,btc_change=returns
    btc_factor = 1.0 + btc_change / 100.0
    if btc_factor <= 0:
        return None
    rel = ((1.0 + alt_change / 100.0) / btc_factor - 1.0) * 100.0
    # جلوگیری از هشدار پس از جهش بزرگ؛ عملکرد نسبی با بازده واقعی محاسبه می‌شود.
    if rel < ROTATION_REL_MIN or rel > ROTATION_REL_MAX:
        return None
    if alt_change > ROTATION_ALT_MAX_24H:
        return None

    btc_closes=_aligned_btc(volume)
    if not _relative_intraday(volume,btc_closes):
        return None
    # Separate normal rotation from the BTC-dump regime.
    if btc_closes[-1]/btc_closes[0]-1<=-.003:
        return None

    # ۳) OI صعودی
    change=lq.oi_change(oi,volume)
    if change is None or change<PREMOVE_OI_MIN:
        return None

    # ۴) جریان پول مثبت
    if not flow:
        return None
    ratio=lq.flow_ratio(flow)
    if ratio is None or ratio<PREMOVE_FLOW_RATIO:
        return None

    return {
        "direction": "BULLISH",
        "rel_btc": rel,
        "alt_change": alt_change,
        "btc_change": btc_change,
    }


def detect_btc_dump(symbol: str, volume: Optional[dict],
                    flow: Optional[dict], oi: Optional[dict],
                    market: Optional[dict]) -> Optional[dict]:
    """
    سیگنال ششم: BTC DUMP ROTATION.

    سناریو: BTC نزولی است و BTC.D هم نزولی؛ آلت نسبت به BTC
    مقاوم‌تر عمل می‌کند. این لزوماً به معنی ورود قطعی پول به آلت نیست.
    کوین‌هایی که پیر ALT/BTC شان صعودی باشد هشدار می‌گیرند.

    شرط‌ها:
      1. BTC.D نزولی (از market_alignment)
      2. تغییر ۲۴ ساعتهٔ BTC <= BTCDUMP_BTC_MAX (بیت نزولی)
      3. برتری آلت نسبت به BTC >= BTCDUMP_REL_MIN (پیر صعودی)
      4. حجم آلت >= BTCDUMP_VOLUME_MIN (توجه واقعی بازار)
      5. جریان پول باید موجود و مثبت باشد؛ OI نیز باید موجود و رو به رشد باشد

    همهٔ داده‌ها از کش/ورودی scan_symbol می‌آید؛ درخواست جدیدی
    به صرافی زده نمی‌شود (rate-limit).
    """
    if not BTCDUMP_ENABLED or not volume or not market:
        return None

    # هشدار صعودی است؛ فقط روند صعودیِ تأییدشده پذیرفته می‌شود.
    if core.REQUIRE_TREND and volume.get("trend") != "UP":
        return None
    # قدرت جفت ALT/BTC باید با فشار خرید خود آلت هم سازگار باشد.
    if not lq.pressure(volume,"BULLISH") or not lq.response(volume,"BULLISH"):
        return None

    # ۱) BTC.D نزولی باشد و USDT.D نشانهٔ واضح صعود نداشته باشد.
    details = market.get("long_details", {})
    short_details = market.get("short_details", {})
    if not details.get("BTC.D") or short_details.get("USDT.D"):
        return None

    # ۲ و ۳) از کش tickers — BTC نزولی و پیر ALT/BTC صعودی
    returns=_ticker_returns(symbol)
    if returns is None: return None
    alt_change,btc_change=returns
    if btc_change > BTCDUMP_BTC_MAX:
        return None
    # محاسبهٔ بازده واقعی جفت ALT/BTC، نه صرفاً تفریق دو درصد.
    btc_factor = 1.0 + btc_change / 100.0
    if btc_factor <= 0:
        return None
    rel = ((1.0 + alt_change / 100.0) / btc_factor - 1.0) * 100.0
    if rel < BTCDUMP_REL_MIN or rel > BTCDUMP_REL_MAX:
        return None
    if alt_change > BTCDUMP_ALT_MAX_24H:
        return None

    # Avoid chasing an already extended short-term move.
    if abs(num(volume.get("price_move"))) > PREMOVE_MAX_PRICE_MOVE:
        return None

    btc_closes = _aligned_btc(volume)
    if not _relative_intraday(volume, btc_closes) or btc_closes[-1] / btc_closes[0] - 1 > -0.003:
        return None

    # ۴) حجم آلت رشد کرده باشد
    if volume["volume_ratio"] < BTCDUMP_VOLUME_MIN:
        return None

    # جریان پول و OI هر دو باید موجود باشند؛ دادهٔ ناقص تأیید نیست.
    change=lq.oi_change(oi,volume)
    if change is None or change<max(PREMOVE_OI_MIN,0.5):
        return None
    if not flow:
        return None
    ratio=lq.flow_ratio(flow)
    if ratio is None or ratio<max(PREMOVE_FLOW_RATIO,0.05):
        return None

    return {
        "direction": "BULLISH",
        "rel_btc": rel,
        "btc_change": btc_change,
        "alt_change": alt_change,
    }


# ============================================================
# MESSAGE
# ============================================================

SEP = "━━━━━━━━━━━━━━━"
FOOTER = "⚠️ <i>فقط سیگنال — بدون اجرای معامله</i>"

# جداکننده‌های جهت یونیکد (LRI...PDI) برای ترکیب درست فارسی/لاتین.
LRI = "⁦"
PDI = "⁩"


def ltr(text) -> str:
    return f"{LRI}{text}{PDI}"


def rotation_message(result: dict, symbol: str, volume: dict,
                     flow: Optional[dict], oi: Optional[dict],
                     flow_text_fn, oi_text_fn, btc_line="") -> str:
    return f"""
<b>🔥 GOLDEN ROTATION</b>
🪙 <b>#{ltr(symbol)}</b> ┆ 💵 <code>{volume['price']:,.8g}</code>
{btc_line}
💱 نشانه‌های چرخش احتمالی به سمت این آلت (تأیید قطعی جریان سرمایه نیست)
{SEP}
📉 BTC.D ┆ نزولی · USDT.D صعودی نیست
💪 ALT/BTC ┆ <b>{ltr(f"{result['rel_btc']:+.2f}%")}</b> عملکرد بهتر در ۲۴ ساعت
📊 ALT/USDT ┆ <b>{ltr(f"{result.get('alt_change', 0):+.2f}%")}</b> تغییر ۲۴ ساعته
📉 BTC/USDT ┆ <b>{ltr(f"{result.get('btc_change', 0):+.2f}%")}</b> تغییر ۲۴ ساعته
📦 OI ┆ {oi_text_fn(oi)}
💰 FLOW ┆ {flow_text_fn(flow)}
📈 VOL ┆ {ltr(f"{volume['volume_ratio']:.2f}x · {volume['price_move']:+.2f}%")}
{SEP}
🟡 شرایط نسبی چرخش دیده شده؛ قبل از ورود، تأیید قیمت را بررسی کن.
{FOOTER}
"""


def btcdump_message(result: dict, symbol: str, volume: dict,
                    flow: Optional[dict], oi: Optional[dict],
                    flow_text_fn, oi_text_fn, btc_line="") -> str:
    return f"""
<b>🩸 BTC DUMP ROTATION</b>
🪙 <b>#{ltr(symbol)}</b> ┆ 💵 <code>{volume['price']:,.8g}</code>
{btc_line}
🟢 جهت نسبی: <b>آلت از BTC قوی‌تر است</b>؛ صعود مطلق تضمین نیست
{SEP}
📉 BTC/USDT ┆ {ltr(f"{result['btc_change']:+.2f}%")} در ۲۴ ساعت
📉 BTC.D ┆ نزولی · USDT.D صعودی نیست
💪 ALT/BTC ┆ <b>{ltr(f"{result['rel_btc']:+.2f}%")}</b> عملکرد بهتر در ۲۴ ساعت
📊 ALT/USDT ┆ <b>{ltr(f"{result.get('alt_change', 0):+.2f}%")}</b> تغییر ۲۴ ساعته
📈 VOL ┆ {ltr(f"{volume['volume_ratio']:.2f}x · {volume['price_move']:+.2f}%")}
📦 OI ┆ {oi_text_fn(oi)}
💰 FLOW ┆ {flow_text_fn(flow)}
{SEP}
🟡 آلت نسبت به بیت مقاوم‌تر است؛ با این حال ممکن است در برابر USDT هم افت کند.
{FOOTER}
"""


def premove_message(result: dict, symbol: str, volume: dict,
                    flow: Optional[dict], oi: Optional[dict],
                    flow_text_fn, oi_text_fn, btc_line="") -> str:
    checks = result["checks"]
    rsi_data = result.get("rsi")

    if result["direction"] == "BULLISH":
        dir_line = "🟢 جهت احتمالی: <b>صعودی</b>"
    else:
        dir_line = "🔴 جهت احتمالی: <b>نزولی</b>"

    # چک‌لیست چهار نشانه در یک خط
    marks = (
        f"{'✅' if checks['volume'] else '❌'} حجم"
        f" {'✅' if checks['oi'] else '❌'} OI"
        f" {'✅' if checks['flow'] else '❌'} پول"
        f" {'✅' if checks['rsi'] else '❌'} RSI"
    )

    rsi_line = ""
    if rsi_data:
        rsi_line = (
            "\n📊 RSI ┆ "
            + ltr(
                f"{rsi_data['previous']:.1f} → {rsi_data['current']:.1f}"
                f" ({rsi_data['current'] - rsi_data['previous']:+.1f})"
            )
        )

    setup = "نزدیک شکست مقاومت" if result.get("direction") == "BULLISH" else "نزدیک شکست حمایت"
    level = result.get("level")
    level_line = (
        f"🧱 سطح کلیدی ┆ <code>{level:.8g}</code> · فاصله <b>{result.get('distance_pct', 0):.2f}%</b>"
        if level is not None else ""
    )
    return f"""
<b>🔥 PRE-MOVE</b>
🪙 <b>#{ltr(symbol)}</b> ┆ 💵 <code>{volume['price']:,.8g}</code>
{btc_line}
{dir_line} · <b>{setup}</b>
{SEP}
🧪 نشانه‌ها ┆ {marks} <b>({result['score']}/4)</b>
📈 VOL ┆ {ltr(f"{volume['volume_ratio']:.2f}x · {volume['price_move']:+.2f}%")} · خرید <b>{ltr(f"{volume['buy_ratio'] * 100:.1f}%")}</b>
{level_line}
📦 OI ┆ {oi_text_fn(oi)}
💰 FLOW ┆ {flow_text_fn(flow)}{rsi_line}
{SEP}
🟡 نشانه‌های احتمالی پیش از حرکت دیده شده؛ هنوز شکست یا برگشت قیمت تأیید نشده است.
{FOOTER}
"""
