import asyncio
import json
from unittest.mock import patch
from run_fake_breakout import download
import v7_service as v7

def aggregate(rows, seconds):
    out=[]
    for r in rows:
        t=r["timestamp"]//seconds*seconds*1000
        if not out or out[-1][0]!=t:
            out.append([t,r["open"],r["high"],r["low"],r["close"],0])
        else:
            b=out[-1]
            b[2]=max(b[2],r["high"])
            b[3]=min(b[3],r["low"])
            b[4]=r["close"]
    return out

async def main():
    # 5m archive cannot reconstruct 1m structure: explicitly run a proxy replay.
    from bisect import bisect_right
    data={s:download(s) for s in ("BTCUSDT","ETHUSDT","SOLUSDT")}
    frames={s:{tf:aggregate(rows,max(300,sec)) for tf,sec in v7.FRAMES.items()} for s,rows in data.items()}
    stamps={s:{tf:[r[0] for r in bars] for tf,bars in fs.items()} for s,fs in frames.items()}
    results=[]
    for symbol,rows in data.items():
        trades=[]
        next_allowed=0
        for i in range(60*288,len(rows)-48):
            now=rows[i]["timestamp"]+300
            if now<next_allowed: continue
            async def klines(sym,tf,limit):
                end=bisect_right(stamps[sym][tf],(now-max(300,v7.FRAMES[tf]))*1000)
                return frames[sym][tf][max(0,end-limit):end]
            with patch.object(v7.core,"klines",klines),patch.object(v7.time,"time",return_value=now),patch.dict("os.environ",{"MARKET_WS_ENABLED":"0"}):
                d=(await v7.snapshot(symbol))["decision"]
            if d["status"]!="READY": continue
            entry=rows[i+1]["open"]
            sign=1 if d["direction"]=="LONG" else -1
            risk=sign*(entry-d["stop"])
            if risk<=0 or sign*(d["target"]-entry)<=0: continue
            exit=rows[i+48]["close"]
            for j in range(i+1,i+49):
                b=rows[j]
                if (b["low"]<=d["stop"] if sign==1 else b["high"]>=d["stop"]):
                    exit=min(d["stop"],b["open"]) if sign==1 else max(d["stop"],b["open"])
                    break
                if (b["high"]>=d["target"] if sign==1 else b["low"]<=d["target"]):
                    exit=d["target"]
                    break
            trades.append((sign*(exit-entry)-entry*.002)/risk)
            next_allowed=now+48*300
        results.append({"symbol":symbol,"trades":len(trades),"mean_net_r":sum(trades)/len(trades) if trades else None,"positive_fraction":sum(x>0 for x in trades)/len(trades) if trades else None})
    report={"limitations":"5m proxy for 1m, zero volume, not full V7 validation; fixed 4h nonoverlap, 0.2% costs","results":results}
    print(json.dumps(report,indent=2))
    with open("v7_replay_results.json","w") as f: json.dump(report,f,indent=2)

if __name__=="__main__":
    asyncio.run(main())
