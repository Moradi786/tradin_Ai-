import unittest
import market_ws as ws

class CacheTests(unittest.TestCase):
    def setUp(self):
        ws.cache.clear()
        ws.symbols=("BTCUSDT",)
    def tearDown(self):
        ws.cache.clear()
        ws.symbols=()
    def test_contiguous(self):
        ws.ingest("binance","BTCUSDT","1m",[0,1])
        ws.ingest("binance","BTCUSDT","1m",[60000,2])
        self.assertEqual(ws.read("BTCUSDT","1m",2,now=120),[[0,1],[60000,2]])
        self.assertIsNone(ws.read("BTCUSDT","1m",2,now=180))
    def test_no_mixing(self):
        ws.ingest("binance","BTCUSDT","1m",[0,1])
        ws.ingest("bybit","BTCUSDT","1m",[60000,2])
        self.assertIsNone(ws.read("BTCUSDT","1m",2,now=120))
    def test_open_ignored(self):
        ws.parse("binance",{"k":{"x":False}})
        self.assertFalse(ws.cache)
    def test_okx_closed(self):
        ws.parse("okx",{"arg":{"channel":"candle1m","instId":"BTC-USDT-SWAP"},"data":[["0","100","101","99","100","2","3","300","1"]]})
        self.assertEqual(ws.read("BTCUSDT","1m",1,now=60)[0][4],"100")
    def test_bybit_closed(self):
        ws.parse("bybit",{"topic":"kline.1.BTCUSDT","data":[{"start":0,"open":"100","high":"101","low":"99","close":"100","volume":"3","turnover":"300","confirm":True}]})
        self.assertEqual(ws.read("BTCUSDT","1m",1,now=60)[0][4],"100")
