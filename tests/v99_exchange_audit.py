import asyncio,time
from v99_bybit_history import history as bybit
from v99_okx_history import history as okx
async def main():
    end=int(time.time()//3600)*3600
    start=end-300*3600
    for name,fetch in (("bybit",bybit),("okx",okx)):
        rows=await fetch("BTCUSDT",start,end)
        complete=len(rows)==18000 and all(r[0]==start+i*60 for i,r in enumerate(rows))
        print(name,len(rows),"complete",complete,"delta unavailable",all(r[6] is None for r in rows),flush=True)
        if not complete: raise RuntimeError(name+" incomplete history")
if __name__=="__main__": asyncio.run(main())
