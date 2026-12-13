"""Read-only universe audit using the actual production archive downloader."""
import asyncio,time
import core
from v99_okx_backfill import download
from v99_okx_archive import reconcile
from v99_okx_history import history
SYMBOLS="BTC ETH SOL BCH BNB XRP ADA DOGE LINK LTC AVAX DOT TRX ATOM ETC NEAR FIL APT OP ARB".split()
async def main():
    day=int(time.time()//86400)*86400-3*86400
    data=await core.http_get("https://www.okx.com/api/v5/public/instruments",{"instType":"SWAP"})
    instruments={x["instId"]:x for x in data["data"]}
    failed=[]
    print('Streaming archive regression audit',flush=True)
    for base in SYMBOLS:
        try:
            item=instruments[base+"-USDT-SWAP"]
            assert item["ctValCcy"]==base and item["ctType"]=="linear"
            factor=float(item["ctVal"])*float(item.get("ctMult") or 1)
            candles=await history(base+"USDT",day,day+86400,max_pages=6)
            assert len(candles)==1440,"incomplete candles"
            totals=await asyncio.to_thread(download,base+"USDT",day,factor)
            rows=reconcile(totals,candles,day,day+86400)
            assert rows is not None,"turnover mismatch"
            print(base,"PASS",len(rows),flush=True)
        except Exception as exc:
            failed.append(base)
            print(base,"FAIL",repr(exc),flush=True)
        await asyncio.sleep(2)
    print("Universe passed",len(SYMBOLS)-len(failed),"of",len(SYMBOLS),"failed",failed,flush=True)
    assert not failed
if __name__=="__main__": asyncio.run(main())
