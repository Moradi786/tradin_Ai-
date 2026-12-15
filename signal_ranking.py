"""Read-only Telegram rankings. Every section has its own outcome definition."""
import asyncio
import time
import tracker

DAYS = (7, 30, 90)
LABELS = {
    "LONG": "🟢 LONG", "SHORT": "🔴 SHORT", "PRE": "🔥 PRE-MOVE",
    "ROT": "💱 ROTATION", "DUMP": "BTC DUMP ROTATION",
    "BREAKOUT": "BREAKOUT", "LEVEL_EARLY": "LEVEL EARLY",
    "EARLY": "⚡ EARLY", "LEVEL_WATCH": "LEVEL WATCH", "WEAK": "⚪ WEAKENING",
}
ALERTS = {"EARLY", "LEVEL_WATCH", "WEAK"}
LEGACY = """
SELECT kind, SUM(result_4h IS 'WIN'), SUM(result_4h IS 'LOSS'),
       SUM(result_4h IS 'FLAT'), SUM(result_4h IS NULL)
FROM signals WHERE ts >= ? AND ts <= ? GROUP BY kind
"""


def paper_sql(v99):
    table, key = ("v99_setups", "model") if v99 else ("v7_setups", "direction")
    targets = ("SUM(closed AND stage>=1), SUM(closed AND stage>=2), SUM(closed AND stage>=3)"
               if v99 else "SUM(closed AND result='TP'), 0, 0")
    return f"""
    WITH cohort AS (
        SELECT *, (result IN ('SL','TP','TIMEOUT') AND net_r IS NOT NULL) AS closed
        FROM {table} WHERE observed >= ? AND observed <= ?
    )
    SELECT {key}, SUM(closed AND net_r>0), SUM(closed AND net_r<0),
        SUM(closed AND net_r=0), SUM(result IS NULL),
        SUM(result IS NOT NULL AND NOT closed),
        SUM(CASE WHEN closed AND net_r>0 THEN net_r ELSE 0 END),
        SUM(CASE WHEN closed AND net_r<0 THEN -net_r ELSE 0 END),
        {targets}
    FROM cohort GROUP BY {key}
    """


def pct(n, d):
    return f"{100*n/d:.1f}%" if d else "—"


def rank(rows, names, alerts=False, paper=False):
    if rows is None:
        return ["⚠️ آمار این بخش در دسترس نیست."]
    entries = []
    for key, *values in rows:
        if key not in names:
            continue
        w, loss, flat, pending = (int(value or 0) for value in values[:4])
        total = w + loss + flat
        denom = total if alerts or paper else w + loss
        score = w / denom if denom else -1
        label = names[key]
        body = (f"<b>{label}</b>  ⁦{pct(w,denom)}⁩"
                f"  {'⚠️' if 0 < denom < 10 else ''}\n"
                f"✅ {w}   ❌ {loss}   ➖ {flat}   ⏳ {pending}")
        if paper:
            skipped, gains, losses, *hits = values[4:]
            gains, losses = float(gains or 0), float(losses or 0)
            pf = f"{gains/losses:.2f}" if losses else "—"
            if int(skipped or 0):
                body += f"   حذف‌شده {skipped}"
            if total:
                target_text = " · ".join(f"TP{i} {pct(int(n or 0),total)}"
                                        for i,n in enumerate(hits,1))
                if key not in ("F","G"):
                    target_text = target_text.split(" · ")[0]
                body += (f"\n⁦{target_text}⁩\n"
                         f"سود ⁦+{gains:.2f}R⁩ · زیان ⁦-{losses:.2f}R⁩"
                         f" · خالص ⁦{gains-losses:+.2f}R⁩ · ⁦PF {pf}⁩")
        entries.append((score, denom, key, body))
    entries.sort(key=lambda x: (-x[0], -x[1], x[2]))
    lines = []
    last = None
    for i, (score, _, _, body) in enumerate(entries, 1):
        if score != last:
            position = i
        prefix = f"{position}. " if score>=0 else ""
        lines.append(prefix+body)
        last = score
    return lines or ["هنوز موردی ثبت نشده است."]


async def report(days, now=None):
    if days not in DAYS:
        raise ValueError("Invalid ranking period")
    now = time.time() if now is None else now
    bounds = [now-days*86400, now]
    async def read(sql):
        try:
            return await tracker._execute(sql, bounds)
        except Exception as exc:
            tracker.log.warning("Ranking unavailable (%s)",type(exc).__name__)
            return None

    legacy, paper, v7 = await asyncio.gather(read(LEGACY), read(paper_sql(True)), read(paper_sql(False)))
    lines = [f"<b>🏆 رتبه‌بندی سیگنال‌ها | {days} روز گذشته</b>",
             "بر اساس زمان ثبت، از بیشترین نرخ به کمترین",
             "✅ برد یا تحقق · ❌ باخت · ➖ خنثی · ⏳ در انتظار",
             "⚠️ کمتر از ۱۰ نتیجه در محاسبه · — نامشخص",
             "\n<b>سیگنال‌های جهت‌دار | ۴ ساعت</b>",
             "نرخ برد از مجموع برد و باخت، بدون خنثی"]
    lines += rank(legacy, {k:v for k,v in LABELS.items() if k not in ALERTS})
    lines += ["\n<b>هشدارها | ۴ ساعت</b>", "نرخ تحقق از تمام نتایج نهایی، شامل خنثی"]
    lines += rank(legacy, {k:LABELS[k] for k in ALERTS}, alerts=True)
    lines += ["\n<b>معاملات آزمایشی V99 | ۷۲ ساعت</b>"]
    lines += rank(paper, {"F":"V99-F","G":"V99-G"}, paper=True)
    if v7 or v7 is None:
        lines += ["\n<b>آزمایشی V7 | ۴ ساعت</b>"]
        lines += rank(v7, {"LONG":"V7 LONG","SHORT":"V7 SHORT"}, paper=True)
    lines += ["\nدر معاملات آزمایشی، برد یعنی سود خالص مثبت. مبنای درصدها معاملات بسته‌شده است.",
              "R واحد ریسک اولیه است. PF مجموع سود تقسیم بر مجموع زیان است. بدون زیان، PF نمایش داده نمی‌شود.",
              "آمار ثبت‌شده لزوماً به معنی ارسال پیام نیست."]
    return "\n".join(lines)
