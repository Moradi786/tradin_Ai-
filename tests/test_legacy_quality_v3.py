import unittest
from unittest.mock import patch
import core, breakout, premove, legacy_quality as q
from test_legacy_quality_v2 import T,row,volume,F,OI

class QualityV3Tests(unittest.IsolatedAsyncioTestCase):
    async def test_neutral_early_not_directional_entry(self):
        v=dict(volume(),last_high=101.1,last_low=99.9,close_location=.2,last_open=100.6)
        with patch.object(core,"REQUIRE_TREND",True),patch.object(core,"EARLY_VOLUME_RATIO",2.5):
            self.assertTrue(core.early_watch(v,None,F,OI))
            self.assertFalse(core.early_watch(dict(v,recent_volume=[1]*5+[260]),None,F,OI))
            self.assertFalse(core.early_watch(dict(v,taker_verified=False),None,F,OI))
    async def test_pre_controlled_volume_and_distance(self):
        v=dict(volume(),volume_ratio=2.2,highs=[103]*17+[101.1]*12,lows=[98]*17+[99.5]*12)
        with patch.object(core,"VOLUME_MULTIPLIER",2),patch.object(premove,"rsi",side_effect=[55,50]):
            self.assertIsNotNone(premove.detect_premove("ALTUSDT",v,F,OI))
        with patch.object(core,"VOLUME_MULTIPLIER",2),patch.object(premove,"rsi",side_effect=[55,50]):
            self.assertIsNone(premove.detect_premove("ALTUSDT",dict(v,last_open=98),F,OI))
    async def test_watch_contact_and_neutral(self):
        rows=[row(T-(21-i)*14400,100,102,100,101,step=14400) for i in range(21)]
        v=dict(volume(),buy_ratio=.5,taker_verified=True)
        a=await breakout.analyze("ALTUSDT",v,None,rows=rows)
        self.assertEqual((a["kind"],a["direction"]),("WATCH",""))
        no_contact=dict(v,last_low=100.35,closes=[100.4]*30)
        self.assertIsNone(await breakout.analyze("ALTUSDT",no_contact,None,rows=rows))
        rejected=dict(v,buy_ratio=.6,recent_taker_bias=[-.3,-.3,.2])
        self.assertIsNone(await breakout.analyze("ALTUSDT",rejected,F,rows=rows))
