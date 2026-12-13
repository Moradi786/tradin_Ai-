import unittest,sqlite3
from unittest.mock import patch,AsyncMock
import v99_okx_backfill as b
class BackfillTest(unittest.IsolatedAsyncioTestCase):
    async def test_persistence(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE v99_okx_archive_minutes(symbol TEXT,minute INTEGER,quote REAL,delta REAL,trades INTEGER,PRIMARY KEY(symbol,minute))")
        async def execute(sql,params):
            db.execute(sql,params)
            return []
        candles=[(i*60,1,1,1,1,2,None) for i in range(1440)]
        totals={i*60:[2.,1.,2] for i in range(1440)}
        with patch.object(b,"history",AsyncMock(return_value=candles)),patch.object(b,"download",return_value=totals),patch.object(b.tracker,"_execute",side_effect=execute) as writes:
            self.assertTrue(await b.backfill("ADAUSDT",0,100))
            self.assertEqual(writes.call_count,29)
            self.assertTrue(await b.backfill("ADAUSDT",0,100))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM v99_okx_archive_minutes").fetchone()[0],1440)
            totals.pop(0)
            writes.reset_mock()
            self.assertFalse(await b.backfill("ADAUSDT",0,100))
            writes.assert_not_called()
