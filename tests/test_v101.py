import unittest
from v101_rules import choose,select,PLANS
from v100_portfolio import replay


class V101Tests(unittest.TestCase):
    def setUp(self):
        self.bars=[(101,102,99,100)]*1440+[(100,100.5,99.5,99.8)]*5
        self.ctx=dict(regime="range",cvd_ratio=-.1,oi_change=.02,funding=.001)
        self.base=[("A","G",104),("A","F",104)]

    def picks(self):
        return select(self.base,self.ctx,self.bars,1440,"balanced")

    def test_confirmation_is_causal(self):
        expected=self.picks()
        self.assertEqual(expected,[("A","G",104.45)])
        self.bars.extend([(1,999,1,1)]*10)
        self.assertEqual(self.picks(),expected)

    def test_rebound_and_missing_context(self):
        self.bars[-1]=(100,101,99,101)
        self.assertFalse(self.picks())
        self.bars[-1]=(100,100.5,99,100)
        self.ctx["oi_change"]=None
        self.assertFalse(self.picks())

    def test_regime(self):
        self.ctx["regime"]="bear"
        self.assertFalse(self.picks())
        self.bars[-1]=(100,101,98,98.9)
        self.assertEqual(self.picks()[0][1],"F")
        self.ctx["regime"]="bull"
        self.base=self.base[1:]
        self.assertFalse(self.picks())

    def test_budget(self):
        data=[(0,{"A":(100,100.5,99,100)},{},[("A","F",101)],{})]
        self.assertEqual(replay(data)["open_positions"],1)
        self.assertEqual(replay(data,policy=lambda *_:((2,3,5),.3))["open_positions"],0)

    def test_targets(self):
        data=[(0,{"A":(100,101,92,95)},{},[("A","G",105)],{})]
        self.assertEqual(replay(data,fee=0,slip=0,policy=lambda *_:(PLANS["balanced"][1],.3))["equity"],10037.5)

    def test_selection(self):
        self.assertEqual(choose([dict(closed_count=9,plan="early")]),"structure")
        self.assertEqual(choose([dict(closed_count=12,net_return=.03,max_drawdown=.02,plan="balanced"),
                              dict(closed_count=12,net_return=.04,max_drawdown=.05,plan="early")]),"balanced")
