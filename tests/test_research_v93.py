import unittest
from research_v93 import prefix,features
class FlowTests(unittest.TestCase):
    def test_prefix(self):
        self.assertEqual(prefix([3,-2,4]),[0,3,1,5])
    def test_closed(self):
        rows=[(i*60,100,102,99,101) for i in range(300)]
        flow=[(100,0)]*299+[(300,100)]
        get=features(rows,flow,rows,1)
        self.assertIn("flow",get(18000,1))
        self.assertNotIn("flow",get(17940,1))
        self.assertNotIn("flow",get(18000,-1))
        self.assertNotIn("btc",get(18000,1))
