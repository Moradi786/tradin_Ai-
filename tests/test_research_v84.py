import unittest
from research_v84 import metrics, eligible, outcomes

class ResearchTests(unittest.TestCase):
    def test_empty(self):
        self.assertFalse(eligible(metrics([])))
    def test_gate(self):
        self.assertTrue(eligible(metrics([(i,2 if i%2 else -1,"TP" if i%2 else "SL") for i in range(300)])))
    def test_stop_first(self):
        rows=[(i*60,100,104,98,100) for i in range(240)]
        result=outcomes(rows,[(0,1,99,"B",True)],2,.002,.003,.02,"B",True,0,14400)
        self.assertEqual(result[0][2],"SL")
        self.assertAlmostEqual(result[0][1],-1.2)
