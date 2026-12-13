import unittest
from v99_sources import select
class SourceTest(unittest.TestCase):
    def test_fallback(self):
        rows=[[0,10,12,9,11,100,20],[60,11,12,10,11,100,-20]]
        self.assertEqual(select({"binance":rows[:1],"bybit":rows},120,("binance","bybit"),2)[0],"bybit")
        self.assertIsNone(select({"bybit":rows},120,count=2)[0])
    def test_gap(self):
        self.assertIsNone(select({"binance":[[0,10,12,9,11,100,20],[120,11,12,10,11,100,-20]]},180,count=2)[0])
