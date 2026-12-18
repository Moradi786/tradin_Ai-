"""Seven-day, read-only shadow rule comparison. Never sends a Telegram message.

Only verified Binance-format completed 15m closes are used for matched outcomes.
One observation per symbol/candle; the two rule versions share the exact inputs.
This is candidate-level comparison, not a reconstruction of actual deliveries.
"""
import math
import os
import time

import core
import tracker
from legacy_reference import breakout as old_level, core_rules as old_core
from legacy_reference import premove as old_pre, weakening as old_weak

RUN = "legacy-ab-quality-v3-selective"
OLD = "0df406fdf9a9"
NEW = "quality-v3-selective"
KINDS = ("EARLY","PRE","ROT","DUMP","WEAK","LEVEL_EARLY","LEVEL_WATCH","BREAKOUT","LONG","SHORT")
HORIZONS = {"1h":3600,"4h":14400,"24h":86400}
DURATION = 7 * 86400
CAP = 200
_window = None
_pending = {}
_seen = {}
_last_update = 0
_last_report = 0
_drops = 0
_unverified = 0
_final_reported = False


def classify(kind, direction, move):
    """Fixed endpoint threshold; neutral and weakening rules are not trades."""
    if move is None:
        return None
    if kind in {"EARLY","LEVEL_WATCH"}:
        return "MOVE" if abs(move) >= 2.0 else "NO_MOVE"
    if kind == "WEAK":
        continuation = move if direction == "UP" else -move
        return "CONTINUATION" if continuation >= 1.5 else "NO_CONTINUATION"
    signed = -move if direction in {"SHORT","BEARISH"} else move
    return "WIN" if signed >= 1.5 else "LOSS" if signed <= -1.5 else "FLAT"


def active(now=None):
    now = time.time() if now is None else now
    return _window is not None and _window[0] <= now < _window[1] + 86400


async def init():
    global _window
    if not tracker.TRACKING_ENABLED or os.getenv("ALERT_AB_ENABLED","1") != "1":
        return
    statements = [
        """CREATE TABLE IF NOT EXISTS legacy_ab_runs (
           run TEXT PRIMARY KEY, started INTEGER NOT NULL, ended INTEGER NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS legacy_ab_frames (
           run TEXT NOT NULL, symbol TEXT NOT NULL, ts INTEGER NOT NULL,
           price REAL NOT NULL, has_flow INTEGER NOT NULL, has_oi INTEGER NOT NULL,
           has_market INTEGER NOT NULL, has_levels INTEGER NOT NULL, final_evaluated INTEGER NOT NULL,
           PRIMARY KEY(run,symbol,ts))""",
        """CREATE TABLE IF NOT EXISTS legacy_ab_alerts (
           run TEXT NOT NULL, version TEXT NOT NULL, kind TEXT NOT NULL,
           symbol TEXT NOT NULL, direction TEXT NOT NULL, ts INTEGER NOT NULL, price REAL NOT NULL,
           move_1h REAL, move_4h REAL, move_24h REAL,
           result_1h TEXT, result_4h TEXT, result_24h TEXT,
           PRIMARY KEY(run,version,kind,symbol,direction,ts))""",
    ]
    try:
        for stmt in statements:
            if await tracker._execute(stmt) is None:
                return
        now = int(time.time())
        if await tracker._execute(
            "INSERT OR IGNORE INTO legacy_ab_runs VALUES (?,?,?)", [RUN,now,now+DURATION]
        ) is None:
            return
        rows = await tracker._execute("SELECT started,ended FROM legacy_ab_runs WHERE run=?", [RUN])
        if rows:
            _window = (int(rows[0][0]),int(rows[0][1]))
            core.log.info("LEGACY_AB ready run=%s start=%s end=%s",RUN,*_window)
    except Exception as exc:
        core.log.warning("LEGACY_AB init failed: %s",type(exc).__name__)


def _candidate_map(early, pre, rot, dump, weak, level):
    out = {}
    if early:
        out["EARLY"] = ""
    for k,data in (("PRE",pre),("ROT",rot),("DUMP",dump),("WEAK",weak)):
        if data:
            out[k] = data.get("direction","")
    if level:
        k = {"EARLY":"LEVEL_EARLY","WATCH":"LEVEL_WATCH","BREAKOUT":"BREAKOUT"}.get(level.get("kind"))
        if k:
            out[k] = level.get("direction","")
    return out


async def begin(symbol,volume,lwc,flow,oi,market,levels,pre,rot,dump,weak,level):
    """Collect first comparable closed candle; bounded queue, no extra data fetch."""
    if not active():
        return None
    ts = volume.get("audit_candle_ts")
    price = float(volume.get("price") or 0)
    now = time.time()
    global _unverified
    if not ts or ts % 900 or not (0 <= now-ts <= 1800) or not math.isfinite(price) or price <= 0:
        _unverified += 1
        return None
    key = (symbol,ts)
    if _seen.get(symbol,0) >= ts or key in _pending:
        return None
    global _drops
    if len(_pending)>=CAP:
        _drops += 1
        return None
    frame = {"symbol":symbol,"ts":ts,"price":price,"flow":bool(flow),
             "oi":bool(oi),"market":bool((market or {}).get("long") or (market or {}).get("short")),
             "levels":len(levels or [])>=old_level.LEVEL_LOOKBACK+2,"final":False,"old":{},"new":{}}
    # Price-only observations continue one day after the seven-day candidate window.
    if ts < _window[1] and ts >= _window[0]:
        try:
            old = _candidate_map(
                old_core.early_watch(volume,lwc,flow,oi),
                old_pre.detect_premove(symbol,volume,flow,oi),
                old_pre.detect_rotation(symbol,volume,flow,oi,market),
                old_pre.detect_btc_dump(symbol,volume,flow,oi,market),
                await old_weak.detect_weakening(symbol,flow,oi,volume.get("closes"),trend=volume.get("trend","UNKNOWN")),
                await old_level.analyze(symbol,volume,rows=levels),
            )
            new = _candidate_map(core.early_watch(volume,lwc,flow,oi),pre,rot,dump,weak,level)
            frame.update(old=old,new=new,final=volume.get("volume_ratio",0)<core.VOLUME_MULTIPLIER)
        except Exception as exc:
            # Do not silently turn failed evaluation into a negative signal.
            core.log.warning("LEGACY_AB compare failed: %s",type(exc).__name__)
            return None
    _pending[key] = frame
    return frame


def _qualifies(direction,volume,frame_candidates,flow,oi,market,btc,strict,improved):
    if direction not in ("LONG","SHORT") or "WEAK" in frame_candidates:
        return False
    sides = {"LONG" if v in ("LONG","BULLISH") else "SHORT" for k,v in frame_candidates.items()
             if k in {"LEVEL_EARLY","BREAKOUT","PRE","ROT","DUMP"} and v in ("LONG","SHORT","BULLISH","BEARISH")}
    if len(sides)>1 or sides and direction not in sides:
        return False
    if improved:
        price,atr = float(volume.get("price") or 0),float(volume.get("atr") or 0)
        if price<=0 or atr<=0 or abs(float(volume.get("price_move") or 0))*price/100>1.5*atr:
            return False
    from pro_engine import assess
    return bool(assess(direction,volume,oi,core.flow_direction(flow),market,btc,strict)["eligible"])


def final(frame,rsi,volume,flow,btc,market,oi,fg,strict):
    if frame is None or frame["ts"]>=_window[1]:
        return
    try:
        ov,nv = dict(volume),dict(volume)
        a=old_core.detect_signal(rsi,ov,flow,btc,market,oi,fg,strict_analysis=strict)
        b=core.detect_signal(rsi,nv,flow,btc,market,oi,fg,strict_analysis=strict)
        if _qualifies(a,ov,frame["old"],flow,oi,market,btc,strict,False):
            frame["old"][a]=a
        if _qualifies(b,nv,frame["new"],flow,oi,market,btc,strict,True):
            frame["new"][b]=b
        frame["final"]=True
    except Exception as exc:
        core.log.warning("LEGACY_AB final unavailable: %s",type(exc).__name__)


async def _insert(table,columns,rows):
    if not rows:
        return True
    width=len(columns.split(","))
    for i in range(0,len(rows),30):
        batch=rows[i:i+30]
        stmt=f"INSERT OR IGNORE INTO {table} ({columns}) VALUES "+",".join(["("+",".join(["?"]*width)+")"]*len(batch))
        if await tracker._execute(stmt,[v for row in batch for v in row]) is None:
            return False
    return True


async def flush():
    global _last_update,_last_report,_final_reported
    if _window is None or _final_reported:
        return
    now=time.time()
    if not active() and now<_window[0]:
        return
    if not _pending and now-_last_report<3600 and now<_window[1]+86400:
        return
    frames=list(_pending.values())
    prices=[(RUN,f["symbol"],f["ts"],f["price"],int(f["flow"]),int(f["oi"]),
             int(f["market"]),int(f["levels"]),int(f["final"])) for f in frames]
    alerts=[(RUN,version,k,f["symbol"],d,f["ts"],f["price"]) for f in frames
            for version,which in ((OLD,"old"),(NEW,"new")) for k,d in f[which].items()]
    try:
        if not await _insert("legacy_ab_frames","run,symbol,ts,price,has_flow,has_oi,has_market,has_levels,final_evaluated",prices):
            return
        if not await _insert("legacy_ab_alerts","run,version,kind,symbol,direction,ts,price",alerts):
            return
        for f in frames:
            _pending.pop((f["symbol"],f["ts"]),None)
            _seen[f["symbol"]]=f["ts"]
        if len(_seen)>500:
            for k in sorted(_seen,key=_seen.get)[:-400]:
                _seen.pop(k,None)
        now=time.time()
        finished = now>=_window[1]+86400
        if now-_last_update>=900 or finished:
            await update_outcomes()
            _last_update=now
        if now-_last_report>=3600 or finished:
            await report()
            _last_report=now
        _final_reported=finished
        core.log.info("LEGACY_AB flushed frames=%d candidates=%d queue_drops=%d unverified_price_scans=%d finished=%s",len(frames),len(alerts),_drops,_unverified,finished)
    except Exception as exc:
        core.log.warning("LEGACY_AB flush failed: %s",type(exc).__name__)


async def update_outcomes():
    # Match the exact elapsed 15m close. Never substitute a later quote.
    # Rotation and BTC-dump score relative return to BTC, not absolute USDT return.
    for h,seconds in HORIZONS.items():
        await tracker._execute(f"""UPDATE legacy_ab_alerts AS a SET move_{h}=(
            SELECT CASE WHEN a.kind IN ('ROT','DUMP') THEN
               100.0*(q.price*b0.price/(a.price*b1.price)-1)
               ELSE 100.0*(q.price/a.price-1) END
            FROM legacy_ab_frames q
            LEFT JOIN legacy_ab_frames b0 ON b0.run=a.run AND b0.symbol='BTCUSDT' AND b0.ts=a.ts
            LEFT JOIN legacy_ab_frames b1 ON b1.run=a.run AND b1.symbol='BTCUSDT' AND b1.ts=a.ts+{seconds}
            WHERE q.run=a.run AND q.symbol=a.symbol AND q.ts=a.ts+{seconds}
            AND (a.kind NOT IN ('ROT','DUMP') OR (b0.price>0 AND b1.price>0))
        ) WHERE a.run=? AND a.move_{h} IS NULL AND a.ts+{seconds}<=?""", [RUN,int(time.time())])
        signed=f"CASE WHEN direction IN ('SHORT','BEARISH') THEN -move_{h} ELSE move_{h} END"
        await tracker._execute(f"""UPDATE legacy_ab_alerts SET result_{h}=CASE
          WHEN kind IN ('EARLY','LEVEL_WATCH') THEN CASE WHEN abs(move_{h})>=2 THEN 'MOVE' ELSE 'NO_MOVE' END
          WHEN kind='WEAK' THEN CASE WHEN (CASE WHEN direction='UP' THEN move_{h} ELSE -move_{h} END)>=1.5 THEN 'CONTINUATION' ELSE 'NO_CONTINUATION' END
          WHEN ({signed})>=1.5 THEN 'WIN' WHEN ({signed})<=-1.5 THEN 'LOSS' ELSE 'FLAT' END
          WHERE run=? AND result_{h} IS NULL AND move_{h} IS NOT NULL""",[RUN])


async def report():
    import json
    coverage=await tracker._execute("""SELECT count(*),sum(has_flow),sum(has_oi),sum(has_market),sum(has_levels),sum(final_evaluated)
      FROM legacy_ab_frames WHERE run=? AND ts>=? AND ts<?""",[RUN,*_window])
    columns=[]
    for h in HORIZONS:
        columns.extend([f"count(result_{h})",f"sum(CASE WHEN result_{h} IN ('WIN','MOVE','NO_CONTINUATION') THEN 1 ELSE 0 END)"])
    rows=await tracker._execute("SELECT version,kind,count(*),"+",".join(columns)+" FROM legacy_ab_alerts WHERE run=? GROUP BY version,kind",[RUN])
    if coverage is not None and rows is not None:
        core.log.info("LEGACY_AB report %s",json.dumps({"coverage_columns":["frames","flow","oi","market","levels","final_evaluated"],"coverage":coverage,"row_columns":["version","kind","candidates","scored_1h","positive_1h","scored_4h","positive_4h","scored_24h","positive_24h"],"rows":rows},separators=(",",":")))
