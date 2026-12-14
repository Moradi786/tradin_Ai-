import unittest,os
from unittest.mock import patch,AsyncMock
import v99_signal_gate as g
import v99_delivery as d

class GateTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_and_invalid(self):
        with patch.object(g,"deliver",AsyncMock()) as send:
            with patch.dict(os.environ,{"V99_TELEGRAM":"0"}):
                self.assertFalse(await g.publish("BTCUSDT","G",0,100,105,[]))
            with patch.dict(os.environ,{"V99_TELEGRAM":"1"}),patch.object(g.time,"time",return_value=3600):
                self.assertFalse(await g.publish("BTCUSDT","G",3600,100,105,[]))
            send.assert_not_awaited()
    async def test_alternatives_denied_even_if_flagged_certified(self):
        with patch.dict(os.environ,{"V99_TELEGRAM":"1"}),patch.object(d.time,"time",return_value=3600):
            send=AsyncMock(return_value=1)
            for source in ("okx","bybit"):
                self.assertFalse(await d.deliver(source,"BTCUSDT","G",3600,"final",send,certified=True))
            send.assert_not_awaited()
