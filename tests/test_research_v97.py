import unittest
from research_v97 import fill
class FillTests(unittest.TestCase):
    def test_touch_not_fill(self):
        self.assertIsNone(fill([(0,100,101,99,100)],0,1,96,"limit"))
    def test_trade_through(self):
        self.assertEqual(fill([(0,100,101,98,100)],0,1,96,"limit"),(0,99))
    def test_stop_conflict(self):
        self.assertIsNone(fill([(0,100,101,95,100)],0,1,96,"limit"))
    def test_short(self):
        self.assertEqual(fill([(0,100,102,99,100)],0,-1,104,"limit"),(0,101))
