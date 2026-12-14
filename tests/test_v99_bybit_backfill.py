import sqlite3,unittest
from unittest.mock import patch,AsyncMock
import v99_archive_backfill as b

class BackfillTests(unittest.IsolatedAsyncioTestCase):
    async def test_reconcile_and_batch(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE v99_delta_research(source TEXT,symbol TEXT,minute INTEGER,quote REAL,delta REAL,trades INTEGER,certified INTEGER,PRIMARY KEY(source,symbol,minute))")
        calls=[]
        async def execute(sql,args):
            calls.append(sql)
            db.execute(sql,args)
            return []
        candles=[(i*60,10,11,9,10,100,None) for i in range(1440)]
        totals={i*60:(100,-20,2) for i in range(1440)}
        with patch.object(b,"history",AsyncMock(return_value=candles)), patch.object(b,"download_day",return_value=totals), patch.object(b.tracker,"_execute",execute):
            self.assertTrue(await b.backfill("ADAUSDT",0))
            self.assertEqual(len(calls),29)
            self.assertTrue(await b.backfill("ADAUSDT",0))
            self.assertEqual(db.execute("SELECT COUNT(*),SUM(certified) FROM v99_delta_research").fetchone(),(1440,0))
            totals.pop(60)
            calls.clear()
            self.assertFalse(await b.backfill("ADAUSDT",0))
            self.assertEqual(calls,[])
    async def test_missing_independent_history(self):
        with patch.object(b,"history",AsyncMock(return_value=[])), patch.object(b,"download_day") as download:
            self.assertFalse(await b.backfill("ADAUSDT",0))
            download.assert_not_called()
