import unittest
from liquidity_v7 import analyze

def row(h,l,c,v=10):
    return [0,c,h,l,c,v]

class LiquidityTests(unittest.TestCase):
    def test_confirmed_pivot(self):
        rows=[row(10,8,9),row(12,9,11),row(11,8,9)]
        self.assertEqual(analyze(rows[:2],pivot=1)["levels"],[])
        self.assertTrue(any(x["price"]==12 for x in analyze(rows,pivot=1)["levels"]))
    def test_sweep_removes_level(self):
        rows=[row(10,8,9),row(12,9,11),row(11,8,9),row(13,9,11)]
        result=analyze(rows,pivot=1)
        self.assertTrue(any(x["type"]=="SWEEP" and x["direction"]=="SHORT" for x in result["events"]))
        self.assertFalse(any(x["price"]==12 for x in result["levels"]))
    def test_gap_inversion(self):
        rows=[row(10,8,9),row(12,10,11),row(14,12,13),row(13,8,9)]
        self.assertTrue(any(x["inverted"] and x["side"]==-1 for x in analyze(rows)["gaps"]))
    def test_empty(self):
        self.assertEqual(analyze([])["levels"],[])

if __name__=="__main__":
    unittest.main()
