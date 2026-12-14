import unittest
from v100_research import features,regime_filter,admit,equity_drawdown
class V100Tests(unittest.TestCase):
    def test_causal(self):
        rows=[(i*60,100,101,99,100,10,-2) for i in range(18000)]
        end=18000*60
        f=features(rows,{end-60:.001,end:.9},{end:100})
        self.assertEqual(f["funding"],.001)
        self.assertIsNone(f["oi_change"])
        self.assertAlmostEqual(f["cvd_ratio"],-.2)
        self.assertTrue(regime_filter("G",f))
        self.assertFalse(regime_filter("F",f))
    def test_risk(self):
        a={i:i for i in range(40)}
        self.assertFalse(admit("B",["A"],{"A":a,"B":a}))
        self.assertFalse(admit("B",["A"],{}))
        self.assertTrue(admit("B",[],{}))
        self.assertAlmostEqual(equity_drawdown([100,120,90,110]),.25)
