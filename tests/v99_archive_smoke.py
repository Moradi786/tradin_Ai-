"""Replay a previously detected BTC window. No real Telegram transport or credentials."""
import asyncio,datetime,os,tempfile
from pathlib import Path
from unittest.mock import patch,AsyncMock
import core,tracker,v99_bot,v99_shadow,v99_telegram
from v99_three_year import archive


async def run():
    # Known dual G/F setup at 2026-01-19 00:00 UTC. No expiring CI artifact.
    for end in (1768780800,):
        start=end-18000*60
        months=sorted({datetime.datetime.fromtimestamp(t,datetime.timezone.utc).strftime("%Y-%m")
                       for t in (start,end-1)})
        rows=[]
        for month in months:
            for x in archive("BTCUSDT","klines",month):
                if not x[0].isdigit(): continue
                t=int(x[0])//1000
                if start<=t<end:
                    q=float(x[7])
                    rows.append((t,*map(float,x[1:5]),q,2*float(x[10])-q))
        assert len(rows)==18000
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ,V99_DB_PATH=tmp+"/paper.sqlite",V99_TELEGRAM="1"), \
             patch.object(core,"TELEGRAM_BOT_TOKEN","mock"),patch.object(core,"TELEGRAM_CHAT_ID","mock"), \
             patch.object(core,"coinalyze_derivatives",AsyncMock(return_value={})), \
             patch.object(v99_shadow,"_cache_dir",Path(tmp)), \
             patch.object(v99_shadow.time,"time",return_value=end+30), \
             patch.object(v99_telegram,"send",AsyncMock(return_value=123)) as send:
            await v99_bot.initialize()
            v99_shadow._cache["BTCUSDT"]=rows
            await v99_shadow.scan("BTCUSDT")
            assert send.await_count==2
            assert len(await v99_bot.recent())==2
            count=send.await_count
            await v99_shadow.scan("BTCUSDT")
            assert send.await_count==count
            assert all("BTCUSDT" in c.args[0] and "TP3" in c.args[0] for c in send.await_args_list)
            assert await tracker._execute("SELECT COUNT(*) FROM v99_delivery WHERE state='sent'")==[[count]]
            print("Historical BTC setup UTC",end,"simulated sends",count,"duplicate sends",0)
            return
    raise RuntimeError("No eligible BTC setup found")


if __name__=="__main__": asyncio.run(run())
