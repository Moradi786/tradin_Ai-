import unittest
from v99_alt_flow import imbalance
class AltFlowTest(unittest.TestCase):
    def test_bybit(self):
        a=dict(T=1000,p="100",v="2",S="Buy",i="a")
        b=dict(T=1001,p="100",v="1",S="Sell",i="b")
        self.assertEqual(imbalance("bybit",[a,a,b]),(300,100))
    def test_okx(self):
        a=dict(ts="1000",px="100",sz="2",side="sell",tradeId="a")
        with self.assertRaises(ValueError): imbalance("okx",[a])
        self.assertEqual(imbalance("okx",[a],.01),(2,-2))
