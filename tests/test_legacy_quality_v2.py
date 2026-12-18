import unittest
from unittest.mock import patch
import core, breakout, premove, weakening, legacy_quality as q

T=14400*10000
def row(t,o=100,h=101,l=99,c=100,v=100,buy=.6,step=900):
    return [t*1000,o,h,l,c,v,(t+step)*1000-1,1000,30,0,1000*buy,0]
def candles(n=30):
    return [row(T-(n-i)*900) for i in range(n-1)]+[row(T-900,100,100.5,99.9,100.4,260)]
F={"inflow":70,"outflow":30,"netflow":40,"source":"binance-taker"}
S={"inflow":30,"outflow":70,"netflow":-40,"source":"binance-taker"}
OI={"change_pct":.8,"recent_oi":[100,100.3,100.8],"quality_ts":T,"quality_ok":True}
def volume():
    return q.volume_features(candles(),20,core.atr_from_rows,"UP",T)

class DataTests(unittest.TestCase):
    def test_exactly_thirty_closed_and_exclude_forming(self):
        v=q.volume_features(candles()+[row(T,c=100.9,v=9999)],20,core.atr_from_rows,"UP",T+10)
        self.assertEqual(len(v["closes"]),30);self.assertEqual(v["price"],100.4)
        self.assertAlmostEqual(v["volume_ratio"],2.6)
        self.assertIsNone(q.volume_features(candles(29),20,core.atr_from_rows,"UP",T))
    def test_gap_stale_and_duplicate_rejected(self):
        rows=candles()
        for bad in (rows[:-1],rows[:5]+rows[6:],rows+[row(T-900,c=100.1)]):
            self.assertIsNone(q.volume_features(bad,20,core.atr_from_rows,"UP",T))
    def test_missing_taker_is_not_sell_pressure(self):
        rows=candles();rows[-1][6]=0;rows[-1][8]=0;rows[-1][10]=0
        v=q.volume_features(rows,20,core.atr_from_rows,"UP",T)
        self.assertEqual(v["buy_ratio"],.5)
        self.assertFalse(q.pressure(v,"SHORT"));self.assertFalse(q.pressure(v,"LONG"))
        self.assertIsNone(v["audit_candle_ts"])
    def test_oi_history(self):
        data=[{"t":T-1800,"v":100},{"t":T-900,"v":102},{"t":T,"v":103}]
        self.assertAlmostEqual(q.oi_history(data[::-1],"v","t",900,T)["change_pct"],3)
        for bad in (data[::2],data+[dict(data[-1])],[{"t":T-3600,"v":100},{"t":T-2700,"v":101}],data+[{"t":T+900,"v":104}]):
            self.assertIsNone(q.oi_history(bad,"v","t",900,T))
        self.assertIsNone(q.oi_change(dict(OI,quality_ts=T-2700),volume()))
        self.assertIsNone(q.flow_ratio(dict(F,netflow=-40)))
    def test_pressure_and_response_reject_conflicts(self):
        v=volume();self.assertTrue(q.pressure(v,"LONG"));self.assertTrue(q.response(v,"LONG"))
        self.assertFalse(q.pressure(dict(v,recent_taker_bias=[-.3,-.3,.2]),"LONG"))
        self.assertFalse(q.response(dict(v,last_open=100.8),"LONG"))
        self.assertFalse(q.response(dict(v,atr=.01),"LONG"))

class RuleTests(unittest.IsolatedAsyncioTestCase):
    async def test_early(self):
        v=dict(volume(),last_high=101.1,last_low=99.9)
        with patch.object(core,"REQUIRE_TREND",True),patch.object(core,"EARLY_VOLUME_RATIO",2.5):
            self.assertTrue(core.early_watch(v,None,F,OI))
            self.assertFalse(core.early_watch(v,None,F,dict(OI,quality_ts=T-2700)))
            self.assertFalse(core.early_watch(dict(v,last_high=100.5,last_low=100.2),None,F,OI))
    async def test_pre_move_four_checks(self):
        v=dict(volume(),volume_ratio=1.6,highs=[102]*17+[100.7]*12,lows=[98]*17+[99.5]*12)
        with patch.object(core,"VOLUME_MULTIPLIER",2),patch.object(premove,"rsi",side_effect=[55,50]):
            self.assertIsNotNone(premove.detect_premove("ALTUSDT",v,F,OI))
        with patch.object(core,"VOLUME_MULTIPLIER",2),patch.object(premove,"rsi",side_effect=[55,50]):
            self.assertIsNone(premove.detect_premove("ALTUSDT",v,F,None))
    async def test_rotation_and_dump_aligned(self):
        v=dict(volume(),volume_ratio=1.6,closes=[100,100.1,100.2,100.2,100.4],btc_reference={"ts":T,"closes":[100,100,100,100,100]})
        market={"long_details":{"BTC.D":True},"short_details":{}}
        tickers={"ALTUSDT":{"priceChangePercent":2},"BTCUSDT":{"priceChangePercent":-1}}
        with patch.dict(core.tickers_cache,{"data":tickers}):
            self.assertIsNotNone(premove.detect_rotation("ALTUSDT",v,F,OI,market))
            self.assertIsNone(premove.detect_rotation("ALTUSDT",dict(v,btc_reference={"ts":T-900,"closes":[100]*5}),F,OI,market))
            self.assertIsNone(premove.detect_btc_dump("ALTUSDT",v,F,OI,market))
            dump=dict(v,btc_reference={"ts":T,"closes":[100,99.9,99.8,99.7,99.5]})
            self.assertIsNone(premove.detect_rotation("ALTUSDT",dump,F,OI,market))
            self.assertIsNotNone(premove.detect_btc_dump("ALTUSDT",dump,F,OI,market))
            self.assertIsNone(premove.detect_btc_dump("BTCUSDT",dump,F,OI,market))
    async def test_weakening_contraction_structure(self):
        v=dict(volume(),closes=[100]*27+[100.3,100.2,99.9],recent_volume=[100,100,100,80,80,80])
        with patch.object(weakening,"rsi",side_effect=[50,65]):
            w=await weakening.detect_weakening("ALTUSDT",S,dict(OI,change_pct=-.5),v["closes"],v["recent_volume"],volume=v)
            self.assertEqual(w["direction"],"UP")
        self.assertIsNone(await weakening.detect_weakening("ALTUSDT",S,dict(OI,change_pct=-.5),v["closes"],[100]*6,volume=v))
    async def test_level_early_watch_breakout(self):
        rows=[row(T-(21-i)*14400,100,102,100,101,step=14400) for i in range(21)]
        v=volume()
        result=await breakout.analyze("ALTUSDT",v,F,rows=rows)
        self.assertEqual(result["kind"],"EARLY")
        watch=await breakout.analyze("ALTUSDT",dict(v,taker_verified=False),None,rows=rows)
        self.assertEqual((watch["kind"],watch["direction"]),("WATCH",""))
        self.assertIsNone(await breakout.analyze("ALTUSDT",v,F,rows=rows[:-1]))
        rows[-1]=row(T-14400,101,103,101,102.8,step=14400)
        br=dict(v,price=102.9,last_open=102.5,close_location=.8,volume_ratio=2)
        result=await breakout.analyze("ALTUSDT",br,F,rows=rows)
        self.assertEqual(result["kind"],"BREAKOUT")
        self.assertIsNone(await breakout.analyze("ALTUSDT",br,S,rows=rows))
    async def test_final_long_short(self):
        v=volume()
        short=dict(v,trend="DOWN",buy_ratio=.4,recent_taker_bias=[-.2]*3,price=99.6,last_open=100,close_location=.2)
        with patch.multiple(core,STRICT_SIGNAL_MODE=False,REQUIRE_TREND=True),patch.object(core,"market_direction_confirmed",return_value=True):
            for direction,vol,flow,rsis,btc in [
                ("LONG",v,F,dict.fromkeys(("15m","1h","4h"),20),{"direction":"BULLISH"}),
                ("SHORT",short,S,dict.fromkeys(("15m","1h","4h"),80),{"direction":"BEARISH"})]:
                self.assertEqual(core.detect_signal(rsis,vol,flow,btc,{},OI),direction)
                self.assertIsNone(core.detect_signal(rsis,vol,flow,btc,{},None))
                self.assertIsNone(core.detect_signal(rsis,vol,S if flow is F else F,btc,{},OI))
