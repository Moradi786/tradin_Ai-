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
    def test_reversal(self):
        r=replay([(0,{"A":(100,101,89,101)},{},[("A","G",105)],{})],fee=0,slip=0)
        self.assertEqual(r["open_positions"],0)
        self.assertEqual(r["equity"],10050)
        self.assertEqual(r["win_rate"],1)
        self.assertEqual(r["same_bar_reversals"],1)

    def test_costs_and_final_exit(self):
        r=replay([(0,{"A":(100,101,99,100)},{},[("A","G",105)],{})],
                 fee=.001,slip=.001,liquidate=True)
        self.assertAlmostEqual(10000-r["equity"],r["trading_cost"])
        self.assertAlmostEqual(r["fees"],r["slippage"])
        self.assertEqual(r["forced_exits"],1)
        self.assertEqual(r["win_rate"],0)
        self.assertEqual(r["profit_factor"],0)

    def test_combined_metrics(self):
        r=replay([(0,{"A":(100,106,99,100)},{},[("A","G",105)],{}),
                  (60,{"A":(100,101,99,100)},{},[("A","F",105)],{}),
                  (120,{"A":(99,99,74,75)},{"A":.001},[],{})],fee=0,slip=0)
        self.assertEqual(r["win_rate"],.5)
        self.assertAlmostEqual(r["funding_net"],9.95*99*.001)
        self.assertAlmostEqual(r["profit_factor"],(9.95*15+r["funding_net"])/50)
        self.assertAlmostEqual(r["equity"],10000+sum(x[2] for x in r["closed"]))
