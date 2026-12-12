"""Shadow only. No Telegram signals or orders."""
import os,time,math
from bisect import bisect_right
import core,tracker
from v99_structure import aggregate,pivots,candidates
SYMBOLS=set("BTC ETH SOL BCH BNB XRP ADA DOGE LINK LTC AVAX DOT TRX ATOM ETC NEAR FIL APT OP ARB".split())
_ready=False

async def init():
    global _ready
    if os.getenv("V99_ENABLED","0")!="1" or not tracker.TRACKING_ENABLED: return
    _ready=await tracker._execute("""CREATE TABLE IF NOT EXISTS v99_setups (
    symbol TEXT, model TEXT, setup_time INTEGER, observed INTEGER, reference REAL,
    stop REAL, result TEXT, entry REAL, net_r REAL, stage INTEGER,
    PRIMARY KEY(symbol,model,setup_time))""") is not None

def detect(rows,flow):
    bars=aggregate(rows,3600)
    if len(bars)<300: return []
    t=bars[-1][0]+3600
    if rows[-1][0]+60!=t: return []
    ps=[p for p in pivots(bars,2) if p[2]==-1]
    if not ps: return []
    stop=ps[-1][3]*1.0001
    if stop<=bars[-1][4]: return []
    if not any(e[0]==t and e[1]==-1 and e[3]=="B" for e in candidates(rows,15,60)): return []
    v=sum(q for q,d in flow[-60:]); delta=sum(d for q,d in flow[-60:])
    avg=sum(q for q,d in flow[-1260:-60])/20
    old=bars[-11:-6]; recent=bars[-6:]
    a=sum(d for q,d in flow[-660:-360]); c=sum(d for q,d in flow[-360:])
    models=[]
    if avg>0 and v>=1.5*avg and v>0 and -delta/v>=.10: models.append("F")
    if max(b[2] for b in recent)>max(b[2] for b in old) and c<a: models.append("G")
    return [(m,t,bars[-1][4],stop) for m in models]

async def scan(symbol):
    # Explicitly Binance futures only: fallback candles lack verified taker data.
    if not _ready or symbol.removesuffix("USDT") not in SYMBOLS or core.binance_blocked(): return
    # 300 hours warmup, paginated; intentionally not scheduled until cache exists.
    return

async def stats():
    if not _ready: return None
    return await tracker._execute("SELECT model,COALESCE(result,'PENDING'),COUNT(*),AVG(net_r) FROM v99_setups GROUP BY model,result")
