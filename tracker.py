"""
ردیابی عملکرد سیگنال‌ها (Turso / libSQL)
=========================================

هر سیگنال ارسال‌شده ذخیره می‌شود و بعد از ۱ و ۴ ساعت با قیمت
واقعی بایننس ارزیابی می‌شود. هر ۲۴ ساعت یک گزارش موفقیت به
telegram ارسال می‌شود.

اتصال از طریق HTTP Pipeline API تورسو است؛ بدون نیاز به پکیج اضافه.
اگر TURSO_DATABASE_URL / TURSO_AUTH_TOKEN ست نشده باشد، ردیابی
خاموش می‌ماند و بقیهٔ ربات بدون تغییر کار می‌کند.

قواعد ارزیابی (۴ ساعت بعد):
  LONG      : حرکت >= +WIN_MOVE_PCT  → WIN، <= -WIN_MOVE_PCT → LOSS
  SHORT     : آینه‌ای LONG
  PRE-MOVE  : مثل LONG/SHORT ولی با جهت BULLISH/BEARISH ذخیره می‌شود
  ROTATION  : ترکیب طلایی (BTC → ALT)؛ همیشه BULLISH
  EARLY     : |حرکت| >= EARLY_WIN_MOVE → WIN (حرکت بزرگ آمد)
  WEAKENING : حرکت متوقف/برگشت → WIN، ادامهٔ قوی در جهت قبلی → LOSS
"""

import os
import time
from typing import Optional

import core
from core import http_get, http_post, log, num

# ============================================================
# CONFIG
# ============================================================

def _float(name: str, default: str) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return float(default)


TURSO_DATABASE_URL = os.getenv("TURSO_DATABASE_URL", "").strip()
TURSO_AUTH_TOKEN = os.getenv("TURSO_AUTH_TOKEN", "").strip()

# حداقل حرکت قیمت (٪) برای موفق دانستن LONG/SHORT در ۴ ساعت.
TRACKER_WIN_MOVE = _float("TRACKER_WIN_MOVE", "1.5")
# برای EARLY: حرکت بزرگ در هر جهت یعنی هشدار درست بوده.
TRACKER_EARLY_WIN_MOVE = _float("TRACKER_EARLY_WIN_MOVE", "2.0")

CHECK_1H = 3600
CHECK_4H = 4 * 3600
REPORT_INTERVAL = 24 * 3600
REPORT_WINDOW = 24 * 3600

TRACKING_ENABLED = bool(TURSO_DATABASE_URL and TURSO_AUTH_TOKEN)

_last_report = 0.0
_init_done = False


# ============================================================
# TURSO HTTP API
# ============================================================

def _base_url() -> str:
    url = TURSO_DATABASE_URL
    if url.startswith("libsql://"):
        url = "https://" + url[len("libsql://"):]
    return url.rstrip("/")


def _arg(value) -> dict:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    return {"type": "text", "value": str(value)}


_db_usage={"requests":0,"errors":0,"rows_read":0,"rows_written":0,"reported":0}
_db_usage_log_at=0.0

def db_usage():
    return dict(_db_usage)

# Enabled explicitly by the standalone V99 service only.
_local_path = None


def use_local_journal(path):
    global _local_path, TRACKING_ENABLED
    if TURSO_DATABASE_URL or TURSO_AUTH_TOKEN:
        raise RuntimeError("Cannot mix local and Turso storage")
    _local_path = path
    TRACKING_ENABLED = True


def _local_statement(path, sql, args):
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        return [list(row) for row in db.execute(sql, args or ())]


async def _execute(sql: str, args: Optional[list] = None):
    """اجرای یک statement و برگرداندن ردیف‌ها (لیست لیستی)."""
    if _local_path is not None:
        import asyncio
        return await asyncio.to_thread(_local_statement, _local_path, sql, args)
    stmt = {"sql": sql}
    if args:
        stmt["args"] = [_arg(a) for a in args]

    global _db_usage_log_at
    _db_usage["requests"]+=1
    data = await http_post(
        f"{_base_url()}/v2/pipeline",
        {"requests": [{"type": "execute", "stmt": stmt},
                      {"type": "close"}]},
        {
            "Authorization": f"Bearer {TURSO_AUTH_TOKEN}",
            "content-type": "application/json",
        },
    )
    if not data:
        _db_usage['errors']+=1
        return None

    try:
        result = data["results"][0]
        if result.get("type") != "ok":
            log.warning("Turso error: %s", result.get("error"))
            return None
        stats=result["response"]["result"]
        for key in ("rows_read","rows_written"):
            try: _db_usage[key]+=max(0,int(stats.get(key,0)))
            except (TypeError,ValueError): pass
        if "rows_read" in stats and "rows_written" in stats: _db_usage["reported"]+=1
        if time.monotonic()-_db_usage_log_at>=300:
            _db_usage_log_at=time.monotonic()
            log.info("Turso process usage: %s",db_usage())
        rows = stats.get("rows", [])
        return [[cell.get("value") for cell in row] for row in rows]
    except (KeyError, IndexError, TypeError, AttributeError) as e:
        log.warning("Turso parse error: %s", e)
        return None


async def init_db() -> None:
    global _init_done
    if not TRACKING_ENABLED:
        log.info("TRACKER: disabled (set TURSO_DATABASE_URL + "
                 "TURSO_AUTH_TOKEN to enable)")
        return

    rows = await _execute(
        """
        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            symbol TEXT NOT NULL,
            direction TEXT DEFAULT '',
            price REAL NOT NULL,
            ts REAL NOT NULL,
            result_1h TEXT,
            move_1h REAL,
            result_4h TEXT,
            move_4h REAL
        )
        """
    )
    if rows is None:
        log.warning("TRACKER: Turso init failed (check URL/token)")
        return

    _init_done = True
    log.info("TRACKER: Turso connected, table ready")


# ============================================================
# RECORD / EVALUATE
# ============================================================


async def record_signal(kind: str, symbol: str, direction: str,
                        price: float) -> Optional[int]:
    if not (TRACKING_ENABLED and _init_done) or not price:
        return
    rows = await _execute(
        "INSERT INTO signals (kind, symbol, direction, price, ts)"
        " VALUES (?, ?, ?, ?, ?) RETURNING id",
        [kind, symbol, direction, float(price), time.time()],
    )
    return int(rows[0][0]) if rows else None


def _evaluate(kind: str, direction: str, move_pct: float) -> str:
    if kind == "LONG":
        if move_pct >= TRACKER_WIN_MOVE:
            return "WIN"
        if move_pct <= -TRACKER_WIN_MOVE:
            return "LOSS"
        return "FLAT"
    if kind == "SHORT":
        if move_pct <= -TRACKER_WIN_MOVE:
            return "WIN"
        if move_pct >= TRACKER_WIN_MOVE:
            return "LOSS"
        return "FLAT"
    if kind == "PRE":
        # هشدار قبل از حرکت؛ جهت به‌صورت BULLISH/BEARISH ذخیره شده.
        if direction == "BULLISH":
            if move_pct >= TRACKER_WIN_MOVE:
                return "WIN"
            if move_pct <= -TRACKER_WIN_MOVE:
                return "LOSS"
            return "FLAT"
        if direction == "BEARISH":
            if move_pct <= -TRACKER_WIN_MOVE:
                return "WIN"
            if move_pct >= TRACKER_WIN_MOVE:
                return "LOSS"
            return "FLAT"
        return "FLAT"
    if kind in {"ROT", "DUMP"}:
        # ترکیب طلایی؛ جهت همیشه BULLISH است.
        if move_pct >= TRACKER_WIN_MOVE:
            return "WIN"
        if move_pct <= -TRACKER_WIN_MOVE:
            return "LOSS"
        return "FLAT"
    if kind in {"BREAKOUT", "LEVEL_EARLY"}:
        if direction in {"LONG", "SHORT"}:
            return _evaluate(direction, direction, move_pct)
        return "FLAT"
    if kind == "LEVEL_WATCH":
        if direction not in ("LONG","SHORT"):
            return "FLAT"
        signed = move_pct if direction=="LONG" else -move_pct
        return "WIN" if signed>=TRACKER_EARLY_WIN_MOVE else "LOSS" if signed<=-TRACKER_EARLY_WIN_MOVE else "FLAT"
    if kind == "EARLY":
        # هشدار زودهنگام موفق است اگر حرکت بزرگ آمد (هر جهت).
        return "WIN" if abs(move_pct) >= TRACKER_EARLY_WIN_MOVE else "FLAT"
    if kind == "WEAK":
        # هشدار تضعیف موفق است اگر حرکت ادامهٔ قوی نداشت.
        if direction == "UP":
            if move_pct >= TRACKER_WIN_MOVE:
                return "LOSS"   # حرکت صعودی ادامه یافت
            return "WIN"        # متوقف/برگشت/ضعیف شد
        if direction == "DOWN":
            if move_pct <= -TRACKER_WIN_MOVE:
                return "LOSS"
            return "WIN"
    return "FLAT"


async def _current_price(symbol: str) -> Optional[float]:
    if not core.binance_blocked():
        data = await http_get(
            f"{core.BINANCE}/fapi/v1/ticker/price", {"symbol": symbol}
        )
        if data:
            price = num(data.get("price"))
            if price:
                return price
    # fallback Bybit هنگام بن بایننس
    data = await http_get(
        f"{core.BYBIT}/v5/market/tickers",
        {"category": "linear", "symbol": symbol},
    )
    if data and str(data.get("retCode")) == "0":
        rows = (data.get("result") or {}).get("list") or []
        if rows:
            price = num(rows[0].get("lastPrice"))
            return price or None
    return None


# Match old empty directions only against unique WATCH delivery events (UTC).
_watch_events = [[1798802510.632,"NEARUSDT","RESISTANCE"],[1798812530.379,"ADAUSDT","RESISTANCE"],[1798824025.577,"NEARUSDT","RESISTANCE"],[1798839440.902,"BTCUSDT","SUPPORT"],[1798839623.571,"ANTUSDT","SUPPORT"],[1798840166.988,"XRPUSDT","SUPPORT"],[1798841603.477,"BTCUSDT","SUPPORT"],[1798841661.166,"BNBUSDT","SUPPORT"],[1798841771.585,"INJUSDT","SUPPORT"],[1798845502.611,"SOLUSDT","SUPPORT"],[1798850064.705,"ETHUSDT","SUPPORT"],[1798850203.673,"BCHUSDT","SUPPORT"],[1798866233.699,"ETHUSDT","SUPPORT"],[1798867189.649,"BTCUSDT","SUPPORT"],[1798868230.915,"UNIUSDT","SUPPORT"],[1798868612.232,"DOGEUSDT","SUPPORT"],[1798872539.903,"UNIUSDT","SUPPORT"],[1798876250.939,"DOGEUSDT","SUPPORT"],[1798877167.089,"SOLUSDT","SUPPORT"],[1798877177.773,"FILUSDT","SUPPORT"],[1798879225.179,"SOLUSDT","SUPPORT"],[1798881448.163,"SOLUSDT","SUPPORT"],[1798882460.987,"BCHUSDT","SUPPORT"],[1798882884.904,"XRPUSDT","SUPPORT"],[1798885316.381,"BCHUSDT","SUPPORT"],[1798886168.288,"ETHUSDT","SUPPORT"],[1798889060.939,"ETHUSDT","SUPPORT"],[1798891079.144,"LINKUSDT","SUPPORT"]]
_cursor = _report_at = 0


async def historical_close(symbol, end):
    import math
    start = end - 59999
    sources = []
    if not core.binance_blocked():
        sources.append(("Binance",core.BINANCE+"/fapi/v1/klines",
                        dict(symbol=symbol,interval="1m",endTime=end,limit=1)))
    sources.extend([
        ("Bybit",core.BYBIT+"/v5/market/kline",
         dict(category="linear",symbol=symbol,interval="1",start=start,end=end,limit=1)),
        ("OKX",core.OKX+"/api/v5/market/history-candles",
         dict(instId=symbol[:-4]+"-USDT-SWAP",bar="1m",after=end+1,limit=1))])
    for name,url,args in sources:
        try:
            data = await http_get(url,args)
            if name=="Bybit":
                if data["retCode"]!=0 or data["result"]["symbol"]!=symbol:
                    continue
                data=data["result"]["list"]
            elif name=="OKX":
                if str(data["code"])!="0":
                    continue
                data=data["data"]
            r=data[0]
            if int(r[0])!=start or (name=="Binance" and int(r[6])!=end):
                continue
            if name=="OKX" and str(r[8])!="1":
                continue
            px=float(r[4])
            if math.isfinite(px) and px>0:
                return px,name
        except (TypeError,ValueError,KeyError,IndexError,OverflowError):
            continue
        except Exception as exc:
            log.warning("Historical %s unavailable: %s",name,type(exc).__name__)
    return None


async def check_pending():
    import asyncio
    global _cursor,_report_at
    if not (TRACKING_ENABLED and _init_done):
        return
    now=time.time()
    rows=await _execute("""SELECT id,kind,symbol,direction,price,ts,result_1h,result_4h
        FROM signals WHERE (result_1h IS NULL AND ts<=? OR result_4h IS NULL AND ts<=?)
        ORDER BY (id<=?),id LIMIT 12""",[now-CHECK_1H-60,now-CHECK_4H-60,_cursor])
    if rows is None:
        return
    saved={}
    missed=unknown=recovered=0
    deadline=time.monotonic()+12
    for ident,kind,symbol,side,price,ts,h1,h4 in rows:
        if time.monotonic()>=deadline:
            break
        _cursor=int(ident)
        ts=float(ts)
        price=float(price)
        if price<=0:
            continue
        if kind=="LEVEL_WATCH" and side not in ("LONG","SHORT"):
            hits=[(t,l) for t,s,l in _watch_events if s==symbol and abs(ts-t)<=2]
            if len(hits)!=1:
                unknown+=1
                continue
            t,level=hits[0]
            match=await _execute("""SELECT id FROM signals WHERE kind='LEVEL_WATCH'
                AND symbol=? AND ts BETWEEN ? AND ?""",[symbol,t-2,t+2])
            if not match or len(match)!=1 or int(match[0][0])!=_cursor:
                unknown+=1
                continue
            side="LONG" if level=="SUPPORT" else "SHORT"
            recovered+=1
        for horizon,col,done in ((CHECK_4H,"4h",h4),(CHECK_1H,"1h",h1)):
            if done is not None or now-ts<horizon+60:
                continue
            end=int((ts+horizon)//60)*60000-1
            try:
                hit=await asyncio.wait_for(historical_close(symbol,end),timeout=6)
            except asyncio.TimeoutError:
                hit=None
            if not hit:
                missed+=1
                continue
            px,source=hit
            move=round((px-price)/price*100,10)
            result=_evaluate(kind,side,move)
            updated=await _execute(f"""UPDATE signals SET result_{col}=?,move_{col}=?,direction=?
                WHERE id=? AND result_{col} IS NULL RETURNING id""",[result,move,side,_cursor])
            if updated:
                saved[source]=saved.get(source,0)+1
    if rows:
        log.info("Tracker historical saved=%s missing=%d unknown_side=%d matched=%d",saved,missed,unknown,recovered)
    if now>=_report_at or saved:
        for col in ("1h","4h"):
            counts=await _execute(f"""SELECT count(*),sum(result_{col}='WIN'),sum(result_{col}='LOSS'),
                sum(result_{col}='FLAT'),sum(result_{col} IS NULL) FROM signals""")
            if counts:
                log.info("Tracker %s total=%s WIN=%s LOSS=%s FLAT=%s pending=%s",col,
                         *[int(x or 0) for x in counts[0]])
        _report_at=now+900


# ============================================================
# STATS QUERIES (برای گزارش روزانه و منوی تلگرام)
# ============================================================


async def get_stats(since_ts: float):
    """
    آمار نتایج از یک زمان به بعد.
    برمی‌گرداند: (stats, pending)
      stats   : {kind: {"WIN": n, "LOSS": n, "FLAT": n}}  (ارزیابی‌شده‌ها)
      pending : {kind: n}  (هنوز ارزیابی نشده)
    """
    empty = ({}, {})
    if not (TRACKING_ENABLED and _init_done):
        return empty

    rows = await _execute(
        "SELECT kind, result_4h, COUNT(*) FROM signals"
        " WHERE ts >= ? AND result_4h IS NOT NULL"
        " GROUP BY kind, result_4h",
        [since_ts],
    )
    pend_rows = await _execute(
        "SELECT kind, COUNT(*) FROM signals"
        " WHERE ts >= ? AND result_4h IS NULL"
        " GROUP BY kind",
        [since_ts],
    )
    if rows is None and pend_rows is None:
        return empty

    stats: dict = {}
    for row in rows or []:
        try:
            kind, result = row[0], row[1]
            count = int(row[2])
        except (TypeError, ValueError, IndexError):
            continue
        stats.setdefault(kind, {"WIN": 0, "LOSS": 0, "FLAT": 0})
        stats[kind][result] = stats[kind].get(result, 0) + count

    pending: dict = {}
    for row in pend_rows or []:
        try:
            pending[row[0]] = int(row[1])
        except (TypeError, ValueError, IndexError):
            continue

    return stats, pending


async def get_recent(limit: int = 10) -> list:
    """آخرین سیگنال‌های ثبت‌شده (برای منوی تلگرام)."""
    if not (TRACKING_ENABLED and _init_done):
        return []
    rows = await _execute(
        "SELECT kind, symbol, direction, price, ts, result_4h, move_4h"
        " FROM signals ORDER BY id DESC LIMIT ?",
        [limit],
    )
    return rows or []


# ============================================================
# DAILY REPORT
# ============================================================

SEP = "━━━━━━━━━━━━━━━"
LRI = "⁦"
PDI = "⁩"


def _ltr(text) -> str:
    return f"{LRI}{text}{PDI}"


_KIND_LABEL = {
    "LONG": "🟢 LONG",
    "SHORT": "🔴 SHORT",
    "PRE": "🔥 PRE-MOVE",
    "ROT": "💱 ROTATION",
    "EARLY": "⚡ EARLY",
    "WEAK": "⚪ WEAKENING",
}


async def maybe_daily_report(telegram_fn) -> None:
    global _last_report
    if not (TRACKING_ENABLED and _init_done):
        return

    now = time.time()
    if now - _last_report < REPORT_INTERVAL:
        return

    stats, pending = await get_stats(now - REPORT_WINDOW)
    if not stats and not pending:
        # هیچ داده‌ای نیست؛ ولی برای اینکه هر ۲۴ ساعت گم نشود،
        # فقط وقتی گزارش بده که واقعاً چیزی برای گفتن هست.
        _last_report = now
        return

    _last_report = now

    lines = []
    total_win = total_decisive = 0
    for kind, label in _KIND_LABEL.items():
        s = stats.get(kind)
        wait = pending.get(kind, 0)
        if not s and not wait:
            continue
        win, loss, flat = s["WIN"], s["LOSS"], s["FLAT"]
        decisive = win + loss
        total_win += win
        total_decisive += decisive
        pct = f"{win / decisive * 100:.0f}%" if decisive else "—"
        line = (
            f"{label} ┆ {_ltr(f'{win + loss + flat}')} سیگنال"
            f" · ✅ {_ltr(str(win))} · ❌ {_ltr(str(loss))}"
            f" · ➖ {_ltr(str(flat))} · موفقیت <b>{_ltr(pct)}</b>"
        )
        if wait:
            line += f" · ⏳ {_ltr(str(wait))}"
        lines.append(line)

    overall = (
        f"{total_win / total_decisive * 100:.0f}%" if total_decisive else "—"
    )

    await telegram_fn(
        "<b>📊 گزارش عملکرد ۲۴ ساعت گذشته</b>\n"
        f"{SEP}\n"
        + "\n".join(lines)
        + f"\n{SEP}\n"
        f"🎯 موفقیت کلی: <b>{_ltr(overall)}</b>\n"
        f"{SEP}\n"
        "ℹ️ بر اساس قیمت ۴ ساعت بعد از هر سیگنال"
        " · ⏳ = هنوز ارزیابی نشده"
    )
    log.info("TRACKER: daily report sent")

