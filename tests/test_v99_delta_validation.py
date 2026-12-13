import unittest
from v99_delta_validation import reconcile
class DeltaTest(unittest.TestCase):
    def test_match(self):
        rows=[(1000,10,2,"buy","a"),(2000,10,1,"sell","b")]
        result=reconcile(rows+rows,0,30,1)
        self.assertEqual(result["delta"],10)
        self.assertFalse(result["certified"])
    def test_missing(self):
        self.assertIsNone(reconcile([(1000,10,2,"buy","a")],0,30,1))
    def test_multiplier(self):
        self.assertIsNone(reconcile([],0,30,0))
