import sqlite3
import unittest
from unittest.mock import patch,AsyncMock
import telemenu as menu
import signal_ranking as r


class RankingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
        CREATE TABLE signals(kind TEXT,ts REAL,result_4h TEXT);
        CREATE TABLE v99_setups(model TEXT,observed INTEGER,result TEXT,net_r REAL,stage INTEGER);
        CREATE TABLE v7_setups(direction TEXT,observed REAL,result TEXT,net_r REAL);
        """)
        async def execute(sql,args):
            return [[None if v is None else str(v) for v in row]
                    for row in self.db.execute(sql,args)]
        mocked=patch.object(r.tracker,"_execute",execute)
        mocked.start()
        self.addCleanup(mocked.stop)

    async def test_paper(self):
        self.db.executemany("INSERT INTO v99_setups VALUES(?,0,?,?,?)",[
            ("G","SL",1,1),("G","TIMEOUT",-1,0),("G","TP",3,3),
            ("G","SKIPPED",None,0),("G",None,None,None),("F","SL",-.5,0)])
        body=await r.report(7,1)
        self.assertLess(body.index("V99-G"),body.index("V99-F"))
        for part in ("TP1 66.7%","TP2 33.3%","TP3 33.3%","PF 4.00","+3.00R","⏳ 1","حذف‌شده 1"):
            self.assertIn(part,body)

    async def test_windows(self):
        for age in (1,9,38,100,-1):
            self.db.execute("INSERT INTO signals VALUES('DUMP',?,'WIN')",(-age*86400,))
        for days,count in ((7,1),(30,2),(90,3)):
            self.assertIn("✅ "+str(count),await r.report(days,0))
        with self.assertRaises(ValueError):
            await r.report(8,0)

    async def test_alert_rate_and_pending(self):
        self.db.executescript("""
        INSERT INTO signals VALUES('EARLY',0,'WIN'),('EARLY',0,'FLAT'),('BREAKOUT',0,NULL);
        INSERT INTO v7_setups VALUES('SHORT',0,'TP',1);
        """)
        body=await r.report(7,0)
        self.assertIn("50.0%",body)
        self.assertIn("BREAKOUT",body)
        self.assertIn("V7 SHORT",body)
        self.assertIn("TP1 100.0%",body)
        self.assertIn("BREAKOUT",menu.stats_text("test",{},{"BREAKOUT":2}))

    async def test_order_and_empty(self):
        self.assertIn("هنوز",await r.report(7,0))
        self.db.executescript("""
        INSERT INTO signals VALUES('SHORT',0,'WIN'),('LONG',0,'LOSS'),('SHORT',0,'FLAT');
        INSERT INTO v99_setups VALUES('F',0,NULL,NULL,NULL);
        """)
        body=await r.report(7,0)
        self.assertLess(body.index("SHORT"),body.index("LONG"))
        self.assertIn("100.0%",body)
        self.assertIn("V99-F",body)

    async def test_menu(self):
        with patch.object(menu,"ALLOWED_CHAT","5"),patch.object(menu,"_send",AsyncMock()) as send,patch.object(menu,"_answer_callback",AsyncMock()):
            await menu._handle_message({"chat":{"id":6},"text":"/rank"})
            send.assert_not_awaited()
            await menu._handle_message({"chat":{"id":5},"text":"/rank"})
            self.assertIn("7 روز",send.await_args.args[1])
            for days in r.DAYS:
                await menu._handle_callback({"message":{"chat":{"id":5}},"data":f"rank_{days}"})
                self.assertIn(f"{days} روز",send.await_args.args[1])
            self.assertEqual(send.await_count,4)

    async def test_message_size_and_failure(self):
        for kind in r.LABELS:
            self.db.execute("INSERT INTO signals VALUES(?,0,'WIN')",(kind,))
        self.db.executescript("""
        INSERT INTO v7_setups VALUES('LONG',0,'TP',1),('SHORT',0,'SL',-1);
        INSERT INTO v99_setups VALUES('G',0,'TP',3,3),('F',0,'TP',3,3);
        """)
        self.assertLess(len((await r.report(90,1)).encode("utf-16-le"))//2,4096)
        self.db.execute("DROP TABLE signals")
        result=await r.report(90,1)
        self.assertIn("در دسترس نیست",result)
        self.assertIn("V99-G",result)
