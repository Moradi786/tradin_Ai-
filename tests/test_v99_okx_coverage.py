import unittest
from v99_okx_coverage import report
class CoverageTest(unittest.TestCase):
    def test_gap_and_overlap(self):
        a=[(0,2,1),(60,2,1)]
        l=[(60,2,1),(180,2,1)]
        r=report(a,l,240,4)
        self.assertEqual(r["missing"],1)
        self.assertEqual(r["first_missing"],120)
        self.assertEqual(r["overlap"],1)
        self.assertFalse(r["signal_ready"])
        l.append((120,2,1))
        self.assertTrue(report(a,l,240,4)["research_complete"])
        self.assertFalse(report(a,l,240,4)["signal_ready"])
