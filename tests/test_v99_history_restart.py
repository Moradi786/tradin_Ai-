import unittest,sqlite3
from unittest.mock import patch
import v99_history_store as h

class RestartTests(unittest.IsolatedAsyncioTestCase):
    async def test_restart_and_changed_content(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE v99_history(symbol TEXT PRIMARY KEY,last_minute INTEGER,candles TEXT)")
        writes=[]
        async def execute(sql,args):
            if sql.startswith("INSERT"): writes.append(sql)
            return db.execute(sql,args).fetchall()
        rows=[[i*60,10,11,9,10,100,-20] for i in range(18000)]
        h._saved.clear()
        self.addCleanup(h._saved.clear)
        with patch.object(h.tracker,"_execute",execute):
            self.assertTrue(await h.save("ADAUSDT",rows))
            h._saved.clear()
            restored=await h.load("ADAUSDT")
            self.assertEqual(restored,rows)
            self.assertTrue(await h.save("ADAUSDT",restored))
            self.assertEqual(len(writes),1)
            restored[-1][-1]=-21
            self.assertTrue(await h.save("ADAUSDT",restored))
            self.assertEqual(len(writes),2)
            self.assertEqual(await h.load("ADAUSDT"),restored)
    async def test_failed_write_is_retried(self):
        rows=[[0,10,11,9,10,100,-20]]
        h._saved.clear()
        self.addCleanup(h._saved.clear)
        results=iter([None,[]])
        async def execute(sql,args): return next(results)
        with patch.object(h.tracker,"_execute",execute):
            self.assertFalse(await h.save("ADAUSDT",rows))
            self.assertTrue(await h.save("ADAUSDT",rows))
