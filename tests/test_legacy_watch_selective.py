import unittest
from unittest.mock import patch
import core, breakout, premove, legacy_quality as q
from test_legacy_quality_v2 import T,row,volume,F,OI

class QualityV3Tests(unittest.IsolatedAsyncioTestCase):
    async def test_watch_contact_and_neutral(self):
        rows=[row(T-(21-i)*14400,100,102,100,101,step=14400) for i in range(21)]
        v=dict(volume(),buy_ratio=.5,taker_verified=True)
        a=await breakout.analyze("ALTUSDT",v,None,rows=rows)
        self.assertEqual((a["kind"],a["direction"]),("WATCH",""))
        no_contact=dict(v,last_low=100.35,closes=[100.4]*30)
        self.assertIsNone(await breakout.analyze("ALTUSDT",no_contact,None,rows=rows))
        rejected=dict(v,buy_ratio=.6,recent_taker_bias=[-.3,-.3,.2])
        self.assertIsNone(await breakout.analyze("ALTUSDT",rejected,F,rows=rows))
