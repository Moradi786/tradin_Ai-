import unittest
from research_v95 import select
from portfolio_v95 import portfolio
class ValidationTests(unittest.TestCase):
    def test_selection(self):
        t=dict(gross_R=1,funding_R=0,cost_unit_R=1)
        self.assertIsNone(select({"a":[t]*29}))
        self.assertEqual(select({"a":[t]*30}),"a")
    def test_overlap(self):
        t=dict(entry_time=1,exit_time=10,symbol="BTC",gross_R=1,funding_R=0,cost_unit_R=1)
        result,_=portfolio([t,t])
        self.assertEqual(result["accepted"],1)
        self.assertEqual(result["skipped"],1)
