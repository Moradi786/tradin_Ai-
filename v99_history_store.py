import json,math
import tracker
async def init():
    return await tracker._execute("CREATE TABLE IF NOT EXISTS v99_history (symbol TEXT PRIMARY KEY, last_minute INTEGER NOT NULL, candles TEXT NOT NULL)") is not None
def valid(rows):
    return isinstance(rows,list) and 0<len(rows)<=18000 and all(len(r)==7 and all(math.isfinite(x) for x in r) and r[0]%60==0 and 0<r[3]<=min(r[1],r[4])<=max(r[1],r[4])<=r[2] and r[5]>=abs(r[6]) for r in rows) and all(b[0]-a[0]==60 for a,b in zip(rows,rows[1:]))
async def save(symbol,rows):
    if not valid(rows): return False
    return await tracker._execute("INSERT INTO v99_history VALUES(?,?,?) ON CONFLICT(symbol) DO UPDATE SET last_minute=excluded.last_minute,candles=excluded.candles WHERE excluded.last_minute>=v99_history.last_minute",[symbol,int(rows[-1][0]),json.dumps(rows,separators=(",",":"))]) is not None
async def load(symbol):
    result=await tracker._execute("SELECT candles FROM v99_history WHERE symbol=?",[symbol])
    try:
        rows=json.loads(result[0][0])
        return rows if valid(rows) else []
    except (TypeError,ValueError,IndexError): return []
