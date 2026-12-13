import asyncio,time
import core
from v99_bybit_history import history as bybit
from v99_okx_history import history as okx
async def main():
    end=int(time.time()//3600)*3600
    start=end-300*3600
    failed=[]
    try:
        for name,fetch in (("bybit",bybit),("okx",okx)):
            try:
                rows=await fetch("BTCUSDT",start,end)
                complete=len(rows)==18000 and all(r[0]==start+i*60 for i,r in enumerate(rows))
                print(name,len(rows),"complete",complete,"delta unavailable",flush=True)
                if not complete: failed.append(name)
            except Exception as exc:
                print(name,type(exc).__name__,flush=True)
                failed.append(name)
    finally:
        session=await core.get_session()
        await session.close()
    if failed: raise RuntimeError("Unverified sources: "+", ".join(failed))
if __name__=="__main__": asyncio.run(main())
