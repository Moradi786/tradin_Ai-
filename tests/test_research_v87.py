import unittest
from research_v87 import replay,summarize
class DiagnosticTests(unittest.TestCase):
    def test_matched(self):
        rows=[(i*60,100,100.5,99.8,100) for i in range(60)]
        t=replay(rows,[(0,1,99,"D",True)],[],2,1,0,3600)
        s=summarize(t)
        self.assertEqual([x["trades"] for x in s.values()],[1,1,1])
        self.assertAlmostEqual(s["0.002"]["net_R"],-.2)
        self.assertAlmostEqual(t[0]["mfe_R"],.5)
        self.assertAlmostEqual(t[0]["mae_R"],.2)
    def test_stop_first(self):
        rows=[(i*60,100,103,98,100) for i in range(60)]
        t=replay(rows,[(0,1,99,"D",True)],[],2,1,0,3600)
        self.assertEqual(t[0]["reason"],"SL")
