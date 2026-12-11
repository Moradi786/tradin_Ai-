import unittest
from research_v86 import replay, MONTHS
class TestReplay(unittest.TestCase):
    def test_months(self):
        self.assertEqual(len(MONTHS),36)
    def test_funding(self):
        rows=[(i*60,100,100.1,99.9,100) for i in range(240)]
        for side in (1,-1):
            t=replay(rows,[(0,side,100-side,"D",True)],[(3600,.001)],2,"D",True,side,0,14400,.002)
            self.assertAlmostEqual(t[0][1],-.2-side*.1)
    def test_stop_first(self):
        rows=[(i*60,100,103,98,100) for i in range(240)]
        t=replay(rows,[(0,1,99,"D",True)],[],2,"D",True,1,0,14400,.002)
        self.assertEqual(t[0][2],"SL")
