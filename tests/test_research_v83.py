import unittest
from research_v83 import pivots,aggregate,evaluate

class ResearchTests(unittest.TestCase):
    def test_pivot_confirmation(self):
        rows=[(i*60,10,h,5,10) for i,h in enumerate([11,12,15,12,11])]
        self.assertIn((4,2,-1,15),pivots(rows,2))
        self.assertEqual(pivots(rows[:-1],2),[])
    def test_aggregate(self):
        rows=[(i*60,100,101,99,100) for i in range(6)]
        self.assertEqual(len(aggregate(rows,300)),1)
    def test_stop_first(self):
        rows=[(i*60,100,103,98,100) for i in range(240)]
        result=evaluate(rows,[(0,1,99,"B",True)],"B",2,True,0,14400)
        self.assertEqual(result["trades"],1)
        self.assertAlmostEqual(result["net_R"],-1.2)
    def test_holdout_boundary(self):
        rows=[(i*60,100,103,98,100) for i in range(240)]
        self.assertEqual(evaluate(rows,[(0,1,99,"B",True)],"B",2,True,60,14400)["trades"],0)
