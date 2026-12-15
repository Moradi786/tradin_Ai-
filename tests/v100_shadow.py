"""Forward-only observation journal. Public market data only, no trading or delivery."""
import json, math, sqlite3, time, urllib.parse, urllib.request
from v100_research import features, passes


def public(path, **params):
    url="https://fapi.binance.com/"+path+"?"+urllib.parse.urlencode(params)
    with urllib.request.urlopen(url,timeout=20) as response:
        rows=json.load(response)
    if not isinstance(rows,list):
        raise ValueError("invalid market response")
    return rows


def journal(db,symbol,rows,setups,funding,oi,now):
    end=rows[-1][0]+60
    if end%3600 or not end<=now<end+3600:
        raise ValueError("stale or future observation")
    f=features(rows,funding,oi)
    if any(t!=end or not math.isfinite(stop) for _,t,_,stop in setups):
        raise ValueError("invalid setup")
    payload=json.dumps(dict(features=f,setups=[
        dict(model=m,stop=stop,reference=ref,accepted=passes(m,f))
        for m,t,ref,stop in setups]),allow_nan=False)
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS observations(
          symbol TEXT, setup_time INTEGER, observed INTEGER, earliest_entry INTEGER,
          payload TEXT, PRIMARY KEY(symbol,setup_time))""")
        db.execute("INSERT OR IGNORE INTO observations VALUES(?,?,?,?,?)",
                   (symbol,end,now,(now//60+1)*60,payload))


def observe(db,symbol,end):
    from v99_sources import validate
    from v99_shadow import detect
    start=end-18000*60
    rows=[]
    for cursor in range(start,end,1000*60):
        page=public("fapi/v1/klines",symbol=symbol,interval="1m",
                    startTime=cursor*1000,endTime=end*1000-1,limit=1000)
        for x in page:
            q=float(x[7])
            rows.append((int(x[0])//1000,*map(float,x[1:5]),q,2*float(x[10])-q))
        time.sleep(.25)
    if not validate(rows,end):
        raise ValueError("incomplete or invalid candles")
    setups=detect([r[:5] for r in rows],[r[5:] for r in rows])
    funding={}; oi={}
    if setups:
        params=dict(symbol=symbol,startTime=(end-86400)*1000,endTime=end*1000-1,limit=500)
        rates=public("fapi/v1/fundingRate",**params)
        points=public("futures/data/openInterestHist",period="5m",**params)
        funding={int(r["fundingTime"])//1000:float(r["fundingRate"]) for r in rates}
        oi={int(r["timestamp"])//1000:float(r["sumOpenInterest"]) for r in points}
    journal(db,symbol,rows,setups,funding,oi,int(time.time()))


def scan():
    from v99_shadow import SYMBOLS
    end=int(time.time()//3600)*3600
    with sqlite3.connect("v100-shadow.sqlite") as db:
        for base in sorted(SYMBOLS):
            observe(db,base+"USDT",end)
        print("Shadow windows",db.execute("SELECT COUNT(*) FROM observations").fetchone()[0])


if __name__=="__main__":
    import sys
    while True:
        scan()
        if "--watch" not in sys.argv: break
        time.sleep(3605-time.time()%3600)
