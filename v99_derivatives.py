"""Independent Binance derivatives context, not a calibrated trading rule."""
import math
def classify(context):
    def number(key,nonnegative=False):
        x=context.get(key)
        if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or (nonnegative and x<0): return None
        return x
    f=number("funding_pct")
    l=number("liquidated_long_usd",True)
    s=number("liquidated_short_usd",True)
    ratio=(l-s)/(l+s) if l is not None and s is not None and l+s>0 else None
    return {"funding_pct":f,"long_usd":l,"short_usd":s,"liquidation_imbalance":ratio,
            "funding_bias":"unknown" if f is None else "long_pays" if f>0 else "short_pays" if f<0 else "neutral",
            "liquidation_bias":"unknown" if ratio is None else "long_dominant" if ratio>0 else "short_dominant" if ratio<0 else "balanced"}
async def record(source,symbol,model,setup_time):
    import core,tracker,time
    result=classify(await core.coinalyze_derivatives(symbol) or {})
    if await tracker._execute("CREATE TABLE IF NOT EXISTS v99_derivative_analysis(source TEXT,symbol TEXT,model TEXT,setup_time INTEGER,observed INTEGER,context_source TEXT,funding_pct REAL,long_usd REAL,short_usd REAL,liquidation_imbalance REAL,funding_bias TEXT,liquidation_bias TEXT,PRIMARY KEY(source,symbol,model,setup_time))") is None: return False
    return await tracker._execute("INSERT OR IGNORE INTO v99_derivative_analysis VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",[source,symbol,model,setup_time,int(time.time()),"coinalyze_binance",*result.values()]) is not None
