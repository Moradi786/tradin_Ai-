import sqlite3
import tempfile
import time
import unittest

import shadow_ml as ml


class ForwardTest(unittest.IsolatedAsyncioTestCase):
    async def test_forward(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)

        async def db(sql, args=None):
            return conn.execute(sql, args or []).fetchall()

        await db(
            "CREATE TABLE signals(id INTEGER PRIMARY KEY,kind,symbol,direction,ts,price,result_4h)"
        )
        await db(
            "CREATE TABLE v7_setups(symbol,direction,setup_ms,observed,entry,stop,result,net_r)"
        )
        await db(
            "CREATE TABLE v99_setups(symbol,model,setup_time,observed,reference,stop,result,net_r)"
        )
        src = ml.source(True, True)
        start = await ml.init(db, 10)
        self.assertEqual(await ml.init(db, 30), 10)
        for i in range(51):
            await db(
                "INSERT INTO signals VALUES(?,'LONG','SOL','LONG',?,?,?)",
                [i, i + 10, 100 + i, "WIN" if i % 2 else "LOSS"],
            )
        state = {"n": 0}
        with tempfile.TemporaryDirectory() as folder:

            async def tick():
                await ml.cycle(db, src, start, folder, state)

            await tick()
            self.assertEqual(state["active"], 50)
            self.assertEqual(await ml.stats(db), {})
            now = time.time()
            await db(
                "INSERT INTO v7_setups VALUES('ETH','LONG',1,?,10,9,NULL,NULL)", [now]
            )
            await db(
                "INSERT INTO v99_setups VALUES('BTC','M',1,?,10,11,NULL,NULL)", [now]
            )
            await tick()
            await db("UPDATE v7_setups SET result='SL',net_r=-1")
            await db("UPDATE v99_setups SET result='SL',net_r=0.3")
            await tick()
            self.assertEqual(await ml.collect(db, src, start), 52)
            results = await ml.stats(db)
            self.assertEqual(set(results), {"V7", "V99:M"})
            for row in results.values():
                self.assertEqual(row["tested"], 1)
                for name in ml.NAMES:
                    self.assertTrue(0 <= row[name]["brier"] <= 1)
            for i in range(48):
                await db(
                    "INSERT INTO signals VALUES(?,'LONG','SOL','LONG',?,?,?)",
                    [100 + i, now + i, 80 + i, "WIN" if i % 2 else "LOSS"],
                )
            await tick()
            self.assertEqual(state["active"], 100)
            self.assertEqual(await ml.stats(db), results)
