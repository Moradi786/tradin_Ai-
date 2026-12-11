import unittest
from research_v91 import compare
class AuditTests(unittest.TestCase):
    def test_matched(self):
        rows=[(i*60,100,105,99.5,100) for i in range(60)]
        times=[r[0] for r in rows]
        result=compare(rows,times,[],[],[(0,1,99,"A",True)],0,3601,1,None)
        self.assertEqual([len(x) for x in result.values()],[1]*4)
        self.assertAlmostEqual(result["staged235"][0]["gross_R"],3)
    def test_cost_filter(self):
        rows=[(i*60,100,101,99,100) for i in range(60)]
        result=compare(rows,[r[0] for r in rows],[],[],[(0,1,99.9,"A",True)],0,3601,1,.5)
        self.assertTrue(all(not x for x in result.values()))
