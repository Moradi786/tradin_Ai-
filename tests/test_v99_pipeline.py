import os,sqlite3,unittest
from unittest.mock import patch,AsyncMock
import v99_signal_gate as gate
import v99_signal_registry as registry
import v99_shadow
import v99_telegram
import tracker

class PipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_registry_gate_delivery(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        async def execute(sql,args=()):
            cur=db.execute(sql,args)
            result=cur.fetchall()
            db.commit()
            return result
        end=1800000
        rows=[[end-(18000-i)*60,100,101,99,100,1000,-200] for i in range(18000)]
        candidate=("G",end,100,105)
        send=AsyncMock(return_value=12345)
        with patch.object(tracker,"_execute",execute),patch.dict(os.environ,{"V99_TELEGRAM":"1"}),patch.object(gate.time,"time",return_value=end+10),patch.object(gate.core,"coinalyze_derivatives",AsyncMock(return_value={})),patch.object(v99_shadow,"detect",return_value=[candidate]),patch.object(v99_telegram,"send",send):
            self.assertTrue(await registry.register("binance","BTCUSDT",*candidate))
            self.assertTrue(await gate.publish("BTCUSDT",*candidate,rows))
            self.assertFalse(await gate.publish("BTCUSDT",*candidate,rows))
            self.assertFalse(await gate.publish("BTCUSDT",*candidate,rows[:-1]))
            send.assert_awaited_once()
            self.assertIn("هشدار سیگنال",send.call_args.args[0])
            self.assertEqual(db.execute("SELECT state,message_id FROM v99_delivery").fetchone(),("sent","12345"))
