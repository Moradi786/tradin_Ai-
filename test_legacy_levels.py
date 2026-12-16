import asyncio
import sys
import types
import unittest
from unittest.mock import patch
import breakout

class LevelTests(unittest.TestCase):
    def run_level(self, price, buy, flow, close=100):
        rows = [[0,100,110,100,100,1] for _ in range(breakout.LEVEL_LOOKBACK)]
        rows += [[0,100,112,99,close,1],[0,100,112,99,close,1]]
        async def klines(*args):
            return rows
        core = types.SimpleNamespace(klines=klines, flow_direction=lambda x:x, atr_from_rows=lambda x:10)
        with patch.dict(sys.modules, {"core":core}):
            return asyncio.run(breakout.analyze("TESTUSDT", {"price":price,"buy_ratio":buy,"volume_ratio":2}, flow))
    def test_neutral(self):
        result = self.run_level(100.2,.5,"NEUTRAL")
        self.assertEqual(result["kind"],"WATCH")
        self.assertEqual(result["direction"],"")
    def test_early(self):
        self.assertEqual(self.run_level(100.2,.6,"BULLISH")["kind"],"EARLY")
    def test_breakout(self):
        self.assertEqual(self.run_level(112,.6,"BULLISH",112)["kind"],"BREAKOUT")
    def test_no_level(self):
        self.assertIsNone(self.run_level(105,.5,"NEUTRAL"))
    def test_flow_required(self):
        self.assertEqual(self.run_level(100.2,.6,"NEUTRAL")["kind"],"WATCH")

if __name__ == "__main__":
    unittest.main()
