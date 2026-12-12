import unittest
from v99_shadow import evaluate
class TestShadow(unittest.TestCase):
    def test_targets(self):
        x=evaluate([(0,100,101,49,50)],110,{})
        self.assertEqual(x[0],"TP")
        self.assertEqual(x[3],3)
        self.assertAlmostEqual(x[2],3-x[5])
    def test_stop_first(self):
        x=evaluate([(0,100,111,49,50)],110,{})
        self.assertEqual(x[0],"SL")
        self.assertEqual(x[3],0)
    def test_break_even(self):
        x=evaluate([(0,100,101,79,80),(60,80,101,79,100)],110,{})
        self.assertEqual(x[3],1)
        self.assertAlmostEqual(x[2],1-x[5])
