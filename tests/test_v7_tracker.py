import unittest
from v7_tracker import evaluate

class PaperTests(unittest.TestCase):
    def bars(self):
        return [[i*60000,100,100.5,99.5,100] for i in range(240)]
    def test_stop_first(self):
        rows=self.bars()
        rows[1]=[60000,100,104,98,100]
        self.assertEqual(evaluate("LONG",99,103,rows,0)[0],"SL")
    def test_short_target(self):
        rows=self.bars()
        rows[1]=[60000,100,100.5,96,97]
        result=evaluate("SHORT",101,97,rows,0)
        self.assertEqual(result[0],"TP")
        self.assertAlmostEqual(result[2],2.8)
    def test_missing(self):
        self.assertIsNone(evaluate("LONG",99,103,self.bars()[1:],0))
    def test_timeout(self):
        self.assertEqual(evaluate("LONG",99,103,self.bars(),0)[0],"TIMEOUT")
    def test_invalid_entry(self):
        self.assertEqual(evaluate("LONG",101,103,self.bars(),0)[0],"SKIPPED")
