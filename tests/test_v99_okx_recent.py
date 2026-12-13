import unittest
from unittest.mock import patch,AsyncMock
from v99_okx_recent import recover
def trade(i,t):
    return {"tradeId":str(i),"ts":str(t),"px":"2","sz":"1","side":"buy"}
class RecentTest(unittest.IsolatedAsyncioTestCase):
    async def test_boundaries_and_gap(self):
        candles=[(60,2,2,2,2,2,None)]
        for data,expected in [([trade(3,120000),trade(2,90000),trade(1,59000)],1),([trade(3,119000),trade(2,90000),trade(1,59000)],0),([trade(4,120000),trade(2,90000),trade(1,59000)],0)]:
            with patch("v99_okx_recent.core.http_get",AsyncMock(return_value={"code":"0","data":data})):
                result=await recover("ADAUSDT",candles,1,max_pages=1)
                self.assertEqual(len(result),expected)
