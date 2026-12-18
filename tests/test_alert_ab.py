import os
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

import alert_ab as a
import breakout
import tracker
from legacy_reference import breakout as old


class AlertABTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=os.path.join(self.temp.name,"test.sqlite")
        self.patch=patch.multiple(tracker,_local_path=self.path,TRACKING_ENABLED=True)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.addCleanup(self.temp.cleanup)
        a._window=None
        a._pending.clear()
        a._seen.clear()
        with patch.dict(os.environ,{"ALERT_AB_ENABLED":"1"}):
            await a.init()

    async def test_level_has_neutral_only_in_new(self):
        rows=[[0,100,110,100,105,1]]*22+[None]
        v={"price":100.5,"volume_ratio":1.3,"buy_ratio":0.5}
        o=await old.analyze("X",v,rows=rows)
        n=await breakout.analyze("X",v,None,rows=rows)
        self.assertEqual(o["direction"],"LONG")
        self.assertEqual(n["kind"],"WATCH")

    async def test_exact_time_and_relative_rotation(self):
        ts=int(time.time())//900*900-86400
        # Exact horizons only: 4h is intentionally missing, 24h exists.
        frames=[]
        for symbol,start,end in (("ALTUSDT",100,104),("BTCUSDT",100,102)):
            for t,p in ((ts,start),(ts+3600,end),(ts+14400+900,end),(ts+86400,end)):
                frames.append((a.RUN,symbol,t,p,1,1,1,1,1))
        self.assertTrue(await a._insert("legacy_ab_frames","run,symbol,ts,price,has_flow,has_oi,has_market,has_levels,final_evaluated",frames))
        alerts=[(a.RUN,a.OLD,"ROT","ALTUSDT","BULLISH",ts,100),
                (a.RUN,a.NEW,"LEVEL_WATCH","ALTUSDT","",ts,100),
                (a.RUN,a.NEW,"SHORT","ALTUSDT","SHORT",ts,100)]
        self.assertTrue(await a._insert("legacy_ab_alerts","run,version,kind,symbol,direction,ts,price",alerts))
        await a.update_outcomes()
        rows=await tracker._execute("SELECT kind,move_1h,result_1h,result_4h,result_24h FROM legacy_ab_alerts ORDER BY kind")
        d={r[0]:r[1:] for r in rows}
        self.assertAlmostEqual(d["ROT"][0],100*(1.04/1.02-1))
        self.assertEqual(d["ROT"][1:],[ "WIN",None,"WIN"])
        self.assertEqual(d["LEVEL_WATCH"][1:],[ "MOVE",None,"MOVE"])
        self.assertEqual(d["SHORT"][1:],[ "LOSS",None,"LOSS"])

    async def test_idempotent_storage(self):
        ts=int(time.time())//900*900
        row=(a.RUN,a.OLD,"EARLY","ALTUSDT","",ts,100)
        for _ in range(2):
            await a._insert("legacy_ab_alerts","run,version,kind,symbol,direction,ts,price",[row])
        count=await tracker._execute("SELECT count(*) FROM legacy_ab_alerts")
        self.assertEqual(count,[[1]])

    def test_scoring_is_not_directional_for_neutral(self):
        self.assertEqual(a.classify("EARLY","",-2.1),"MOVE")
        self.assertEqual(a.classify("LEVEL_WATCH","",1.9),"NO_MOVE")
        self.assertEqual(a.classify("WEAK","UP",2),"CONTINUATION")
        self.assertEqual(a.classify("WEAK","DOWN",2),"NO_CONTINUATION")
        self.assertIsNone(a.classify("SHORT","SHORT",None))
