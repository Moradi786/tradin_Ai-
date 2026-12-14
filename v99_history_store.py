import json,math,gzip,base64,logging,asyncio,hashlib
log=logging.getLogger(__name__)
_saved={}
import tracker
async def init():
    rows=await tracker._execute("SELECT symbol FROM v99_history LIMIT 1")
    if rows is not None: return True
    await tracker._execute("CREATE TABLE IF NOT EXISTS v99_history (symbol TEXT PRIMARY KEY, last_minute INTEGER NOT NULL, candles TEXT NOT NULL)")
    return await tracker._execute("SELECT symbol FROM v99_history LIMIT 1") is not None
def valid(rows):
    return isinstance(rows,list) and 0<len(rows)<=18000 and all(len(r)==7 and all(math.isfinite(x) for x in r) and r[0]%60==0 and 0<r[3]<=min(r[1],r[4])<=max(r[1],r[4])<=r[2] and r[5]>=abs(r[6]) for r in rows) and all(b[0]-a[0]==60 for a,b in zip(rows,rows[1:]))
def fingerprint(rows):
    return hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).digest()

def encode(rows):
    return 'gz:'+base64.b64encode(gzip.compress(json.dumps(rows,separators=(',',':')).encode(),mtime=0)).decode()

async def save(symbol,rows):
    if not valid(rows):
        log.warning('V99 history %s rejected by validation',symbol)
        return False
    marker=await asyncio.to_thread(fingerprint,rows)
    if _saved.get(symbol)==marker: return True
    payload=await asyncio.to_thread(encode,rows)
    ok=await tracker._execute("INSERT INTO v99_history VALUES(?,?,?) ON CONFLICT(symbol) DO UPDATE SET last_minute=excluded.last_minute,candles=excluded.candles WHERE excluded.last_minute>=v99_history.last_minute",[symbol,int(rows[-1][0]),payload]) is not None
    if ok: _saved[symbol]=marker
    log.info("V99 Turso history %s: %s (%s candles, %s bytes)",symbol,"saved" if ok else "write failed",len(rows),len(payload))
    return ok
async def load(symbol):
    result=await tracker._execute("SELECT candles FROM v99_history WHERE symbol=?",[symbol])
    try:
        payload=result[0][0]
        rows=await asyncio.to_thread(lambda: json.loads(gzip.decompress(base64.b64decode(payload[3:])) if payload.startswith('gz:') else payload))
        if not valid(rows): return []
        _saved[symbol]=await asyncio.to_thread(fingerprint,rows)
        return rows
    except (TypeError,ValueError,IndexError,OSError): return []
