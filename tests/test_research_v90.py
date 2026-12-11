import unittest
from research_v90 import staged
class V90Tests(unittest.TestCase):
    def test_long(self):
        rows=[(0,100,105,99.5,105)]
        self.assertAlmostEqual(staged(rows,0,1,99,1,[],[])[1]["gross_R"],3)
    def test_short(self):
        rows=[(0,100,100.5,95,95)]
        self.assertAlmostEqual(staged(rows,0,-1,101,1,[],[])[1]["gross_R"],3)
    def test_be(self):
        rows=[(0,100,102,99.5,102),(60,102,102.5,99.5,100)]
        self.assertAlmostEqual(staged(rows,0,1,99,2,[],[])[1]["gross_R"],1)
    def test_stop_first(self):
        rows=[(0,100,105,98,105)]
        self.assertAlmostEqual(staged(rows,0,1,99,1,[],[])[1]["gross_R"],-1)
