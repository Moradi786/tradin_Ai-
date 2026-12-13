"""Real archive versus independent OKX candle turnover audit."""
import asyncio,datetime,urllib.request,zipfile,tempfile,shutil,io
import core
from v99_okx_archive import aggregate,reconcile
from v99_okx_history import history
async def main():
    day=datetime.datetime.now(datetime.timezone.utc).date()-datetime.timedelta(days=2)
    start=int(datetime.datetime.combine(day,datetime.time(),datetime.timezone.utc).timestamp())
    end=start+86400
    inst="ADA-USDT-SWAP"
    data=await core.http_get("https://www.okx.com/api/v5/public/instruments",{"instType":"SWAP","instId":inst})
    item=next(x for x in data["data"] if x["instId"]==inst)
    assert item["ctValCcy"]=="ADA" and item["ctType"]=="linear"
    factor=float(item["ctVal"])*float(item.get("ctMult") or 1)
    candles=await history("ADAUSDT",start,end,max_pages=6)
    assert len(candles)==1440, "Incomplete independent candles"
    totals={}
    for offset in (-1,0,1):
        date=day+datetime.timedelta(days=offset)
        url=f"https://static.okx.com/cdn/okex/traderecords/trades/daily/{date:%Y%m%d}/{inst}-trades-{date}.zip"
        with tempfile.TemporaryFile() as tmp:
            with urllib.request.urlopen(url,timeout=30) as response:
                shutil.copyfileobj(response,tmp)
            with zipfile.ZipFile(tmp) as archive:
                names=[n for n in archive.namelist() if n.lower().endswith(".csv")]
                assert len(names)==1
                with archive.open(names[0]) as raw:
                    part=aggregate(io.TextIOWrapper(raw,encoding="utf-8-sig"),inst,start,end,factor)
                print("File",date,"UTC minutes",len(part),"first",min(part,default=None),"last",max(part,default=None),flush=True)
                assert not totals.keys() & part.keys(), "Overlapping archive minutes require trade-level deduplication"
                totals.update(part)
    matched=sum(abs(totals.get(r[0],(0,0,0))[0]-r[5])<=max(1e-8,r[5]*.001) for r in candles)
    print("Combined UTC minutes",len(totals),"matched",matched,"of",len(candles),flush=True)
    assert reconcile(totals,candles,start,end) is not None, "UTC day turnover mismatch"
    print("Full UTC day reconciled; research only")
if __name__=="__main__": asyncio.run(main())
