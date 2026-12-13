import unittest
import v99_stream as s
class StreamTest(unittest.TestCase):
    def test_closed_and_gap(self):
        s.buffers.clear()
        k=dict(s="BTCUSDT",t=60000,i="1m",x=False,o="100",h="102",l="99",c="101",q="1000",Q="400")
        s.ingest({"k":k})
        self.assertEqual(s.contiguous("BTCUSDT",60,120),[])
        k["x"]=True
        s.ingest({"k":k})
        self.assertEqual(s.contiguous("BTCUSDT",60,180),[(60,100,102,99,101,1000,-200)])
        self.assertEqual(s.contiguous("BTCUSDT",0,180),[])
