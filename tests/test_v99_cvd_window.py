import unittest
from v99_cvd_window import build
class WindowTest(unittest.TestCase):
    def test_merge(self):
        candles=[(t,1,1,1,1,2,None) for t in (0,60,120)]
        a=[(0,2,1),(60,2,-1)]
        l=[(60,2,-1),(120,2,2)]
        self.assertEqual([r[3] for r in build(candles,a,l,180,3)],[1,0,2])
        self.assertIsNone(build(candles,a,l[:1],180,3))
        self.assertIsNone(build(candles,a,[(60,2,1),(120,2,2)],180,3))
