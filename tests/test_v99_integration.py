import unittest
from v99_fallback import choose
from v99_derivatives import classify

class Integration(unittest.TestCase):
    def test_priority_and_missing(self):
        end=18000*60
        candles=[(i*60,10,11,9,10,100,None) for i in range(18000)]
        flow=[(i*60,100,-20) for i in range(18000-1260,18000)]
        good=(candles,[],flow)
        bad=(candles,[],flow[:-1])
        self.assertEqual(choose({"binance":bad,"okx":good,"bybit":good},end)[0],"okx")
        self.assertEqual(choose({"okx":bad,"bybit":good},end)[0],"bybit")
        self.assertEqual(choose({"binance":good,"okx":good},end)[0],"binance")
        self.assertIsNone(choose({"okx":bad},end)[0])
        self.assertIsNone(choose({"okx":(candles,flow,[(flow[0][0],100,20)])},end)[0])
    def test_context(self):
        x=classify({"funding_pct":.01,"liquidated_long_usd":300,"liquidated_short_usd":100})
        self.assertEqual(x["funding_bias"],"long_pays")
        self.assertEqual(x["liquidation_imbalance"],.5)
        self.assertEqual(classify({})["liquidation_bias"],"unknown")
        self.assertIsNone(classify({"funding_pct":float("nan")})["funding_pct"])
if __name__=="__main__": unittest.main()
