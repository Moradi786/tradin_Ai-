"""Shadow previews only: never sends Telegram messages."""
import math,time
import tracker,core
from v99_derivatives import classify

def render(source,symbol,model,setup_time,reference,stop,context):
    risk=stop-reference
    if not math.isfinite(risk) or not 0<reference<stop or reference-5*risk<=0 or .003*reference/risk>.5:
        return None
    def fmt(x):
        return "ناموجود" if x is None else format(x,".8g")
    targets=[reference-r*risk for r in (2,3,5)]
    return "\n".join([
        "V99 | "+model+" | SHORT | آزمایشی",
        symbol+" | "+source.upper(),
        time.strftime("%Y-%m-%d %H:%M UTC",time.gmtime(setup_time)),
        "Reference: "+fmt(reference)+" | SL: "+fmt(stop),
        "TP1 (50%): "+fmt(targets[0]),
        "TP2 (25%): "+fmt(targets[1]),
        "TP3 (25%): "+fmt(targets[2]),
        "پس از TP1: حد ضرر به نقطه ورود؛ حداکثر 72 ساعت",
        "Funding (Binance / Coinalyze): "+fmt(context["funding_pct"])+" %",
        "Long liquidation USD: "+fmt(context["long_usd"]),
        "Short liquidation USD: "+fmt(context["short_usd"]),
        "Liquidation bias: "+context["liquidation_bias"],
        "قیمت مرجع، نه ورود تأییدشده؛ بدون سفارش واقعی"
    ])

async def prepare(source,symbol,model,setup_time,reference,stop):
    try:
        context=classify(await core.coinalyze_derivatives(symbol) or {})
    except Exception:
        context=classify({})
    message=render(source,symbol,model,setup_time,reference,stop,context)
    if message is None: return False
    if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_signal_previews(symbol TEXT,model TEXT,setup_time INTEGER,source TEXT,observed INTEGER,message TEXT,PRIMARY KEY(symbol,model,setup_time))") is None:
        return False
    return await tracker._execute("INSERT INTO v99_signal_previews VALUES(?,?,?,?,?,?) ON CONFLICT(symbol,model,setup_time) DO UPDATE SET source=excluded.source,observed=excluded.observed,message=excluded.message WHERE (CASE excluded.source WHEN 'binance' THEN 0 WHEN 'okx' THEN 1 ELSE 2 END)<(CASE v99_signal_previews.source WHEN 'binance' THEN 0 WHEN 'okx' THEN 1 ELSE 2 END)",[symbol,model,setup_time,source,int(time.time()),message]) is not None
