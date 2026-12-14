import os,time,sqlite3,unittest
from unittest.mock import patch,AsyncMock
import v99_delivery as delivery
from v99_signal_preview import render
from v99_derivatives import classify

class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db=sqlite3.connect(":memory:")
        async def execute(sql,args=()):
            cur=self.db.execute(sql,args)
            rows=cur.fetchall()
            self.db.commit()
            return rows
        self.p=patch.object(delivery.tracker,"_execute",execute)
        self.p.start()
        self.addCleanup(self.p.stop)
        self.addCleanup(self.db.close)
        self.env=patch.dict(os.environ,{"V99_TELEGRAM":"1"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.t=int(time.time())
    async def call(self,send,source="binance",certified=True,t=None,message="final"):
        return await delivery.deliver(source,"BTCUSDT","G",self.t if t is None else t,message,send,certified=certified)
    async def test_guards(self):
        send=AsyncMock(return_value=123)
        self.assertFalse(await self.call(send,certified=False))
        self.assertFalse(await self.call(send,t=self.t-301))
        self.assertFalse(await self.call(send,message="آزمایشی"))
        with patch.dict(os.environ,{"V99_TELEGRAM":"0"}):
            self.assertFalse(await self.call(send))
        send.assert_not_awaited()
    async def test_cross_source_duplicate(self):
        send=AsyncMock(return_value=123)
        self.assertTrue(await self.call(send))
        self.assertFalse(await self.call(send,source="okx"))
        send.assert_awaited_once()
        self.assertEqual(self.db.execute("SELECT state,message_id FROM v99_delivery").fetchone(),("sent","123"))
    async def test_ambiguous_no_retry(self):
        send=AsyncMock(side_effect=TimeoutError)
        self.assertFalse(await self.call(send))
        self.assertFalse(await self.call(send))
        send.assert_awaited_once()
        self.assertEqual(self.db.execute("SELECT state FROM v99_delivery").fetchone()[0],"unknown")
    def test_preview(self):
        msg=render("okx","BTCUSDT","G",self.t,100,105,classify({}))
        self.assertIn("OKX",msg)
        self.assertIn("Binance / Coinalyze",msg)
        self.assertIn("آزمایشی",msg)
        self.assertIsNone(render("okx","BTCUSDT","G",self.t,100,100.1,classify({})))
