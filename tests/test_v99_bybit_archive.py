import io
import unittest
from v99_bybit_archive import aggregate_day

class ArchiveTest(unittest.TestCase):
    def test_signed_quote(self):
        rows=io.StringIO("timestamp,symbol,side,size,price\n60.1,ADAUSDT,Buy,2,3\n61,ADAUSDT,Sell,1,2\n")
        self.assertEqual(aggregate_day(rows,"ADAUSDT",0),{60:[8.,4.,2]})
    def test_wrong_symbol(self):
        with self.assertRaises(ValueError):
            aggregate_day(io.StringIO("timestamp,symbol,side,size,price\n60,BTCUSDT,Buy,2,3\n"),"ADAUSDT",0)
