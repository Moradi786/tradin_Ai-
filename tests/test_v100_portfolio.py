import unittest
from v100_portfolio import replay

class PortfolioTests(unittest.TestCase):
    def test_open_mark_and_funding(self):
        r=replay([(0,{"A":(100,101,99,100)},{},[("A","G",105)],{}),(60,{"A":(100,101,97,98)},{"A":.001},[],{})],fee=0,slip=0)
        self.assertEqual(r["open_positions"],1)
        self.assertAlmostEqual(r["equity"],10021)
    def test_stop_first(self):
        r=replay([(0,{"A":(100,106,70,90)},{},[("A","G",105)],{})],fee=0,slip=0)
        self.assertEqual(r["open_positions"],0)
        self.assertAlmostEqual(r["equity"],9950)
        self.assertAlmostEqual(r["max_drawdown"],.005)
    def test_gap(self):
        with self.assertRaises(ValueError):
            replay([(0,{}, {},[],{}),(120,{}, {},[],{})])
