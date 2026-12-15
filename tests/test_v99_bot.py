from collections import OrderedDict
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from fastapi import Response
import core
import tracker
import v99_bot as bot
import v99_shadow as shadow
import v99_telegram


class Standalone(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for ctx in (
            patch.multiple(tracker, TURSO_AUTH_TOKEN="", TURSO_DATABASE_URL="",
                           TRACKING_ENABLED=False, _local_path=None),
            patch.multiple(shadow, _ready=False, _persist=False, _cache=OrderedDict(),
                           _history_status={}, _cache_dir=Path(tmp.name)),
            patch.dict(os.environ, V99_DB_PATH=str(Path(tmp.name)/"test.sqlite"),
                       V99_TELEGRAM="0", V99_PERSIST_HISTORY="0"),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)
        await bot.initialize()

    async def test_paper_without_credentials(self):
        end=1800000
        shadow._cache["BTCUSDT"]=[(end-60*i,100,101,99,100,1000,-100)
                                  for i in range(18000,0,-1)]
        with patch.object(shadow.time,"time",return_value=end+5), \
             patch.object(core,"coinalyze_derivatives",AsyncMock(return_value={})), \
             patch.object(shadow,"detect",return_value=[("G",end,100,105)]), \
             patch.object(v99_telegram,"send",AsyncMock()) as send:
            await shadow.scan("BTCUSDT")
            await bot.initialize()
            await shadow.scan("BTCUSDT")
            send.assert_not_awaited()
        previews=await bot.recent()
        self.assertEqual(len(previews),1)
        self.assertIn("BTCUSDT",previews[0][0])
        self.assertEqual(previews[0][1],"PENDING")
        for table,count in [("v99_delivery",0),("v99_setups",1),("v99_signal_previews",1)]:
            self.assertEqual(await tracker._execute("SELECT count(*) FROM "+table),[[count]])

    async def test_readiness(self):
        response=Response()
        status=await bot.readiness(response)
        self.assertTrue(status["journal_available"])
        self.assertFalse(status["execution"])
        self.assertFalse(status["ready"])
        self.assertEqual(response.status_code,503)

    async def test_incomplete_configuration(self):
        with patch.dict(os.environ,V99_TELEGRAM="1"),patch.object(core,"TELEGRAM_CHAT_ID",""):
            with self.assertRaises(RuntimeError):
                await bot.initialize()

    async def test_partial_funding_stays_pending(self):
        await tracker._execute("INSERT INTO v99_setups(symbol,model,setup_time,observed,reference,stop) VALUES('BTCUSDT','G',3600,3610,100,105)")
        with patch.object(core,"binance_blocked",return_value=False), \
             patch.object(shadow,"history",AsyncMock(return_value=[None]*4320)), \
             patch.object(shadow,"paced_get",AsyncMock(return_value=[dict(fundingTime=7200000,fundingRate="0")])):
            await shadow.check_pending()
        self.assertEqual(await tracker._execute("SELECT result FROM v99_setups"),[[None]])

    def test_confirmed_reversal(self):
        outcome=shadow.evaluate([(0,100,101,89,101)],105,{})
        self.assertEqual(outcome[0],"SL")
        self.assertEqual(outcome[3],1)

    async def test_service_lifecycle(self):
        import asyncio
        async def idle():
            await asyncio.Event().wait()
        with patch.object(shadow,"worker",idle),patch.object(bot,"settle",idle):
            async with bot.lifespan(bot.app):
                self.assertTrue((await bot.health())["running"])
                self.assertEqual(await bot.recent(),[])
            self.assertFalse((await bot.health())["running"])
