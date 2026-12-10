import asyncio
import json
from unittest.mock import patch
from urllib.request import urlopen
import csv, io, zipfile, hashlib

def download(symbol):
    rows=[]
    for year,month in [(2025,11),(2025,12)]+[(2026,m) for m in range(1,11)]:
        url=f"https://data.binance.vision/data/futures/um/monthly/klines/{symbol}/1m/{symbol}-1m-{year}-{month:02}.zip"
        with urlopen(url,timeout=90) as f: data=f.read()
        with urlopen(url+".CHECKSUM",timeout=90) as f: expected=f.read().decode().split()[0]
        if hashlib.sha256(data).hexdigest()!=expected: raise ValueError(url)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            with z.open(z.namelist()[0]) as f:
                for r in csv.reader(io.TextIOWrapper(f)):
                    if r and r[0].isdigit():
                        rows.append(dict(zip(("timestamp","open","high","low","close","volume"),[int(r[0])//1000]+list(map(float,r[1:6])))))
    rows.sort(key=lambda r:r["timestamp"])
    if len(rows)!=365*1440 or any(b["timestamp"]-a["timestamp"]!=60 for a,b in zip(rows,rows[1:])): raise ValueError("Incomplete history")
    return rows
import v7_service as v7

def aggregate(rows, seconds):
    out=[]
    for r in rows:
        t=r["timestamp"]//seconds*seconds*1000
        if not out or out[-1][0]!=t:
            out.append([t,r["open"],r["high"],r["low"],r["close"],r["volume"]])
        else:
            b=out[-1]
            b[2]=max(b[2],r["high"])
            b[3]=min(b[3],r["low"])
            b[4]=r["close"]
            b[5]+=r["volume"]
    return out

async def main():
    # Evaluate at five-minute closes using only completed candles.
    from bisect import bisect_right
    data={s:download(s) for s in ("BTCUSDT","ETHUSDT","SOLUSDT")}
    frames={s:{tf:aggregate(rows,sec) for tf,sec in v7.FRAMES.items()} for s,rows in data.items()}
    stamps={s:{tf:[r[0] for r in bars] for tf,bars in fs.items()} for s,fs in frames.items()}
    results=[]
    for symbol,rows in data.items():
        trades=[]
        next_allowed=0
        for i in range(60*1440+4,len(rows)-240,5):
            now=rows[i]["timestamp"]+60
            if now<next_allowed: continue
            async def klines(sym,tf,limit):
                end=bisect_right(stamps[sym][tf],(now-v7.FRAMES[tf])*1000)
                return frames[sym][tf][max(0,end-limit):end]
            with patch.object(v7.core,"klines",klines),patch.object(v7.time,"time",return_value=now),patch.dict("os.environ",{"MARKET_WS_ENABLED":"0"}):
                d=(await v7.snapshot(symbol))["decision"]
            if d["status"]!="READY": continue
            entry=rows[i+1]["open"]
            sign=1 if d["direction"]=="LONG" else -1
            risk=sign*(entry-d["stop"])
            if risk<=0 or sign*(d["target"]-entry)<=0: continue
            exit=rows[i+240]["close"]
            for j in range(i+1,i+241):
                b=rows[j]
                if (b["low"]<=d["stop"] if sign==1 else b["high"]>=d["stop"]):
                    exit=min(d["stop"],b["open"]) if sign==1 else max(d["stop"],b["open"])
                    break
                if (b["high"]>=d["target"] if sign==1 else b["low"]<=d["target"]):
                    exit=d["target"]
                    break
            trades.append((sign*(exit-entry)-entry*.002)/risk)
            next_allowed=now+240*60
        results.append({"symbol":symbol,"trades":len(trades),"mean_net_r":sum(trades)/len(trades) if trades else None,"positive_fraction":sum(x>0 for x in trades)/len(trades) if trades else None})
    report={"limitations":"Actual 1m OHLCV; fixed 4h nonoverlap, 0.2% costs; no funding or out-of-sample validation","results":results}
    print(json.dumps(report,indent=2))
    with open("v7_replay_results.json","w") as f: json.dump(report,f,indent=2)

if __name__=="__main__":
    asyncio.run(main())
