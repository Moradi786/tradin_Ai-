"""Paper signals with optional Telegram notifications. No orders."""
import os,time,math,asyncio,json,gzip,logging
log=logging.getLogger(__name__)
from pathlib import Path
from bisect import bisect_right
import core,tracker
from v99_archive import seed
import v99_stream
import v99_alt_stream
import v99_flow_store
import v99_history_store
import v99_price_research
_persist=False
from v99_structure import aggregate,pivots,candidates
SYMBOLS=set("BTC ETH SOL BCH BNB XRP ADA DOGE LINK LTC AVAX DOT TRX ATOM ETC NEAR FIL APT OP ARB".split())
_ready=False

async def init(*, standalone=False):
    global _ready,_persist
    _ready=_persist=False
    if not (standalone or os.getenv("V99_ENABLED","0")=="1") or not tracker.TRACKING_ENABLED: return
    _ready=await tracker._execute("""CREATE TABLE IF NOT EXISTS v99_setups (
    symbol TEXT, model TEXT, setup_time INTEGER, observed INTEGER, reference REAL,
    stop REAL, result TEXT, entry REAL, net_r REAL, stage INTEGER, funding_r REAL, cost_r REAL, target1 REAL, target2 REAL, target3 REAL,
    PRIMARY KEY(symbol,model,setup_time))""") is not None
    if _ready:
        await tracker._execute("""CREATE TABLE IF NOT EXISTS v99_derivative_context (
        symbol TEXT, model TEXT, setup_time INTEGER, observed INTEGER,
        funding_pct REAL, liquidated_long_usd REAL, liquidated_short_usd REAL,
        PRIMARY KEY(symbol,model,setup_time))""")
    if _ready and os.getenv("V99_PERSIST_HISTORY","0")=="1":
        _persist=await v99_history_store.init()
    log.info('V99 Turso history enabled=%s ready=%s',os.getenv('V99_PERSIST_HISTORY','0'),_persist)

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

from collections import OrderedDict
_cache=OrderedDict()
_history_status={}
def trim_cache():
    while len(_cache)>2:
        _cache.popitem(last=False)

async def primary_history(symbol):
    rows=_cache.get(symbol)
    if rows is not None: return rows
    local=await asyncio.to_thread(load_cache,symbol)
    if _persist:
        remote=await v99_history_store.load(symbol)
        if remote and (not local or remote[-1][0]>local[-1][0]): return remote
    return local

_cache_dir=Path(os.getenv("V99_CACHE_DIR","./v99-cache"))
def load_cache(symbol):
    try:
        with gzip.open(_cache_dir/(symbol+".json.gz"),"rt") as f: rows=json.load(f)
        if len(rows)>18000 or any(len(x)!=7 or not all(math.isfinite(v) for v in x) for x in rows): return []
        if any(b[0]-a[0]!=60 for a,b in zip(rows,rows[1:])): return []
        return rows
    except (OSError,ValueError,TypeError): return []

def save_cache(symbol,rows):
    _cache_dir.mkdir(parents=True,exist_ok=True)
    path=_cache_dir/(symbol+".json.gz")
    tmp=path.with_suffix(".tmp")
    with gzip.open(tmp,"wt") as f: json.dump(rows,f,separators=(",",":"))
    os.replace(tmp,path)

_next_request=0.
_request_lock=asyncio.Lock()
async def paced_get(url,params):
    global _next_request
    async with _request_lock:
        await asyncio.sleep(max(0,_next_request-time.monotonic()))
        if core.binance_blocked(): return None
        _next_request=time.monotonic()+2
        return await core.http_get(url,params)
_lock=asyncio.Lock()
async def history(symbol,start,end,max_pages=None):
    out=[]
    pages=0
    while start<end:
        if max_pages is not None and pages>=max_pages: break
        pages+=1
        if core.binance_blocked(): return None
        data=await paced_get(f"{core.BINANCE}/fapi/v1/klines",{"symbol":symbol,"interval":"1m","startTime":start*1000,"endTime":end*1000-1,"limit":1000})
        if not isinstance(data,list) or not data: return None
        for r in data:
            t=int(r[0])//1000
            if t!=start or t>=end: return None
            o,h,l,c=map(float,r[1:5]); q,b= float(r[7]),float(r[10])
            if not all(math.isfinite(x) for x in (o,h,l,c,q,b)) or not 0<l<=min(o,c)<=max(o,c)<=h or not 0<=b<=q: return None
            out.append((t,o,h,l,c,q,2*b-q)); start+=60
        await asyncio.sleep(.25)
    return out

async def scan(symbol):
    if not _ready or symbol.removesuffix("USDT") not in SYMBOLS : return
    end=int(time.time()//3600)*3600
    async with _lock:
        old=await primary_history(symbol)
        if symbol in _cache: _cache.move_to_end(symbol)
        start=end-300*3600
        if old: _cache[symbol]=old
        if not old or old[-1][0]+60<=start:
            archived=await asyncio.to_thread(seed,symbol,start,end)
            if archived:
                old=archived
                _cache[symbol]=old
                await asyncio.to_thread(save_cache,symbol,old)
                if _persist: await v99_history_store.save(symbol,old)
                log.info("V99 archive %s: %s candles",symbol,len(old))
        # Extend stale archive prefixes when another UTC day becomes available.
        if old and old[-1][0]+60 < end//86400*86400:
            cursor=old[-1][0]+60
            extra=await asyncio.to_thread(seed,symbol,cursor,end)
            if extra and extra[0][0]==cursor:
                old=[x for x in old+extra if x[0]>=start]
                _cache[symbol]=old
                await asyncio.to_thread(save_cache,symbol,old)
                if _persist: await v99_history_store.save(symbol,old)
        if old and _persist: await v99_history_store.save(symbol,old)
        if old and len(old)==18000 and old[0][0]==start and old[-1][0]+60==end:
            data=old
        elif old and old[0][0]<=start and start<old[-1][0]+60<=end:
            new=v99_stream.contiguous(symbol,old[-1][0]+60,end)
            cursor=old[-1][0]+60+60*len(new)
            if cursor<end and not core.binance_blocked():
                extra=await history(symbol,cursor,end,max_pages=2)
                if extra: new.extend(extra)
            if not new: return
            data=[x for x in old+new if x[0]>=start]
        else:
            data=v99_stream.contiguous(symbol,start,end)
            if not data and not core.binance_blocked():
                data=await history(symbol,start,end,max_pages=2)
        if not data: return
        if any(x[0]!=data[0][0]+60*i for i,x in enumerate(data)): return
        _cache[symbol]=data
        await asyncio.to_thread(save_cache,symbol,data)
        if _persist:
            await v99_history_store.save(symbol,data)
        log.info("V99 %s cache %s/18000",symbol,len(data))
        if len(data)!=18000 or data[0][0]!=start or data[-1][0]+60!=end: return
        if time.time()-end>300: return
        from v99_sources import validate
        if not validate(data,end): return
        from v99_signal_registry import register
        for m,t,ref,stop in await asyncio.to_thread(detect,[x[:5] for x in data],[x[5:] for x in data]):
            pending=await tracker._execute("SELECT COUNT(*) FROM v99_setups WHERE symbol=? AND model=? AND result IS NULL",[symbol,m])
            if not pending or int(pending[0][0])>0: continue
            registered=await register('binance',symbol,m,t,ref,stop)
            observed=int(time.time())
            saved=await tracker._execute("INSERT OR IGNORE INTO v99_setups(symbol,model,setup_time,observed,reference,stop) VALUES(?,?,?,?,?,?)",[symbol,m,t,observed,ref,stop])
            if saved is None:
                log.error("V99 setup storage unavailable: %s %s",symbol,m)
                continue
            # A registry entry may predate a failed setup insert. The gate
            # rechecks source, prices and freshness; delivery claims are unique.
            if registered or os.getenv("V99_TELEGRAM","0")=="1":
                try:
                    from v99_signal_gate import publish
                    await publish(symbol,m,t,ref,stop,data)
                except Exception:
                    log.exception('V99 delivery gate failed: %s',symbol)
            try:
                from v99_derivatives import record
                await record('binance',symbol,m,t)
                context=await core.coinalyze_derivatives(symbol)
                values=[context.get(k) for k in ("funding_pct","liquidated_long_usd","liquidated_short_usd")]
                values=[v if isinstance(v,(int,float)) and math.isfinite(v) else None for v in values]
                await tracker._execute("INSERT OR IGNORE INTO v99_derivative_context VALUES(?,?,?,?,?,?,?)",[symbol,m,t,int(time.time()),*values])
                log.info("V99 derivatives %s %s: funding=%s long_liq=%s short_liq=%s",symbol,m,*values)
            except Exception:
                log.exception("V99 derivative context unavailable: %s",symbol)

def evaluate(rows,stop,funding,cost=.003):
    entry=rows[0][1]; risk=stop-entry
    if risk<=0 or cost*entry/risk>.5: return ("SKIPPED",entry,None,0,None,None,None,None,None)
    targets=[entry-r*risk for r in (2,3,5)]
    if min(targets)<=0: return ("SKIPPED",entry,None,0,None,None,None,None,None)
    remaining=1.; gross=fees=fund=0.; stage=0
    def close(price,size):
        nonlocal remaining,gross,fees
        remaining-=size; gross+=size*(entry-price)/risk
        fees+=size*cost*(entry+price)/(2*risk)
    for i,(t,o,h,l,c,*_) in enumerate(rows):
        if i and t in funding: fund-=remaining*funding[t]*o/risk
        if h>=stop:
            close(max(o,stop),remaining); reason="SL"; break
        while stage<3 and l<=targets[stage]:
            close(targets[stage],(.5,.25,.25)[stage]); stage+=1
            if stage==1: stop=entry
        if stage==3: reason="TP"; break
        if stage and c>=stop:
            close(stop,remaining); reason="SL"; break
    else:
        close(rows[-1][4],remaining); reason="TIMEOUT"
    return (reason,entry,gross-fees-fund,stage,fund,fees,*targets)

async def check_pending():
    if not _ready or core.binance_blocked(): return
    pending=await tracker._execute("SELECT symbol,model,setup_time,observed,stop FROM v99_setups WHERE result IS NULL AND observed<? ORDER BY observed LIMIT 4",[int(time.time())-72*3600-120])
    for symbol,m,t,observed,stop in pending or []:
        start=(int(observed)//60+1)*60; end=start+72*3600
        rows=await history(symbol,start,end)
        if not rows or len(rows)!=4320: continue
        rates=await paced_get(f"{core.BINANCE}/fapi/v1/fundingRate",{"symbol":symbol,"startTime":start*1000,"endTime":end*1000-1,"limit":1000})
        if not isinstance(rates,list) or not rates: continue
        funding={int(x["fundingTime"])//60000*60:float(x["fundingRate"]) for x in rates}
        stamps=sorted(funding)
        if (len(stamps)!=len(rates) or not all(math.isfinite(v) for v in funding.values())
                or stamps[0]<start or stamps[-1]>=end
                or any(b-a>28800 for a,b in zip([start]+stamps,stamps+[end]))):
            continue
        outcome=evaluate(rows,float(stop),funding)
        await tracker._execute("UPDATE v99_setups SET result=?,entry=?,net_r=?,stage=?,funding_r=?,cost_r=?,target1=?,target2=?,target3=? WHERE symbol=? AND model=? AND setup_time=? AND result IS NULL",[*outcome,symbol,m,t])

async def worker():
    if not _ready: return
    from v99_delivery import init as init_delivery
    if not await init_delivery(): log.warning('V99 delivery audit table unavailable; sending disabled')
    stream=asyncio.create_task(v99_stream.run([s+"USDT" for s in sorted(SYMBOLS)]))
    alternatives=[asyncio.create_task(v99_alt_stream.run(s,[b+"USDT" for b in sorted(SYMBOLS)])) for s in ("bybit","okx")] if os.getenv("V99_ALT_RESEARCH","0")=="1" else []
    if os.getenv("V99_OKX_STRUCTURE","0")=="1":
        alternatives.append(asyncio.create_task(v99_price_research.run([s+"USDT" for s in sorted(SYMBOLS)])))
    if alternatives and os.getenv("V99_STORE_SAMPLES","0")=="1":
        alternatives.append(asyncio.create_task(v99_flow_store.run()))
    from v99_runtime import run as runtime_heartbeat
    alternatives.append(asyncio.create_task(runtime_heartbeat()))
    try:
        await scan_loop()
    finally:
        for task in [stream,*alternatives]: task.cancel()
        await asyncio.gather(stream,*alternatives,return_exceptions=True)

async def scan_loop():
    if not _ready:
        log.warning("V99 disabled or database unavailable")
        return
    log.info("V99 worker started: %s symbols",len(SYMBOLS))
    while True:
        if core.binance_blocked():
            log.info("V99 waiting: Binance REST blocked")
        for base in sorted(SYMBOLS):
            try:
                await scan(base+"USDT")
            except Exception:
                log.exception("V99 scan failed: %s",base)
            finally:
                rows=_cache.get(base+"USDT",[])
                if rows: _history_status[base+"USDT"]=(len(rows),rows[-1][0])
                trim_cache()
                rows=None
            await asyncio.sleep(1)
        # Linux RSS telemetry for diagnosing Render memory pressure without secrets.
        try:
            with open("/proc/self/status") as status:
                rss=next((line.strip() for line in status if line.startswith("VmRSS:")), "VmRSS: unavailable")
            log.info("V99 memory %s primary_candles=%s alt_buffers=%s alt_trade_samples=%s V7_ENABLED=%s",rss,sum(len(rows) for rows in _cache.values()),len(v99_alt_stream.minutes),sum(len(samples) for samples in v99_alt_stream.trades.values()),os.getenv("V7_ENABLED","0"))
        except OSError:
            pass
        await asyncio.sleep(60)

async def stats():
    if not _ready: return None
    return await tracker._execute("SELECT model,COALESCE(result,'PENDING'),COUNT(*),AVG(net_r) FROM v99_setups GROUP BY model,result")

def status_text():
    now=int(time.time())
    fresh=sum(1 for buf in v99_stream.buffers.values() if buf and now-max(buf)<180)
    end=now//3600*3600
    ready=sum(1 for count,last in _history_status.values() if count==18000 and last+60==end)
    return (f"موتور: {'فعال' if _ready else 'غیرفعال یا دیتابیس آماده نیست'}\n"
            f"Binance REST: {'مسدود' if core.binance_blocked() else 'بدون مسدودیت ثبت‌شده'}\n"
            f"WebSocket تازه: {fresh}/{len(SYMBOLS)}\n"
            f"تاریخچه کامل: {ready}/{len(SYMBOLS)}\n"
            f"Bybit research: {v99_alt_stream.fresh('bybit')}/{len(SYMBOLS)}\n"
            f"OKX research: {v99_alt_stream.fresh('okx')}/{len(SYMBOLS)}\n"
            "حالت آزمایشی — بدون سفارش واقعی")
