import unittest
from research_v89 import trade
class ManagementTests(unittest.TestCase):
    def run_policy(self,policy,rows):
        return trade(rows,[r[0] for r in rows],[],[],0,1,99,2,len(rows),policy)[1]
    def test_partial(self):
        rows=[(0,100,101.1,99.5,101),(60,101,102.1,100.5,102)]
        self.assertAlmostEqual(self.run_policy("partial50",rows)["gross_R"],1.5)
    def test_be(self):
        rows=[(0,100,101.1,99.5,101),(60,101,101.2,99.5,100)]
        self.assertAlmostEqual(self.run_policy("be1",rows)["gross_R"],0)
    def test_stop_first(self):
        rows=[(0,100,103,98,101)]
        self.assertAlmostEqual(self.run_policy("partial50",rows)["gross_R"],-1)
