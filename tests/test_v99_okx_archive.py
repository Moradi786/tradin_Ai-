import unittest,io
from v99_okx_archive import aggregate,reconcile
class ArchiveTest(unittest.TestCase):
    def test_signed(self):
        s=io.StringIO("instrument_name,trade_id,side,price,size,created_time,source\nADA-USDT-SWAP,1,buy,2,3,1000,0\nADA-USDT-SWAP,2,sell,2,1,2000,0\n")
        a=aggregate(s,"ADA-USDT-SWAP",0,120,10)
        self.assertEqual(a,{0:[80.,40.,2]})
        self.assertIsNotNone(reconcile(a,[(0,2,2,2,2,80),(60,2,2,2,2,0)],0,120))
        self.assertIsNone(reconcile(a,[(0,2,2,2,2,80),(60,2,2,2,2,1)],0,120))
if __name__=="__main__": unittest.main()
