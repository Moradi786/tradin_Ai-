import os
import sqlite3
import unittest
from unittest.mock import patch, AsyncMock

import v99_probe as probe


class ProbeTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        async def execute(sql,args=()):
            with db:
                return db.execute(sql,args).fetchall()
        self.send=AsyncMock(return_value=111)
        for ctx in (patch.dict(os.environ,V99_TEST_ID="test-one",V99_TELEGRAM="0"),
                    patch.multiple(probe.core,TELEGRAM_BOT_TOKEN="mock",TELEGRAM_CHAT_ID="mock"),
                    patch.multiple(probe.tracker,TRACKING_ENABLED=True,_execute=execute),
                    patch.object(probe.v99_telegram,"send",self.send)):
            ctx.start()
            self.addCleanup(ctx.stop)

    async def test_only_once(self):
        for _ in range(2):
            self.assertEqual(await probe.run(),"accepted")
        self.send.assert_awaited_once()
        self.assertIn("TEST ONLY",self.send.await_args.args[0])

    async def test_off(self):
        with patch.dict(os.environ,V99_TEST_ID=""):
            self.assertEqual(await probe.run(),"off")
        self.send.assert_not_awaited()

    async def test_ambiguous(self):
        self.send.return_value=None
        for _ in range(2):
            self.assertEqual(await probe.run(),"unknown")
        self.send.assert_awaited_once()
