import json,sqlite3,unittest
from v100_shadow import journal


class ShadowTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.rows=[(i*60,100,101,99,100,100,-10) for i in range(18000)]
        self.end=len(self.rows)*60

    def test_forward_only(self):
        t=self.end
        args=(self.db,"TEST",self.rows,[("G",t,100,105)],{t-1:.001,t:-1})
        journal(*args,{t-86400:1,t-300:2,t:.1},t+65)
        journal(*args,{},t+130)
        rows=self.db.execute("SELECT earliest_entry,payload FROM observations").fetchall()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][0],t+120)
        self.assertTrue(json.loads(rows[0][1])["setups"][0]["accepted"])

    def test_no_oi(self):
        t=self.end
        journal(self.db,"TEST",self.rows,[("G",t,100,105)],{t-1:.001},{},t)
        payload=self.db.execute("SELECT payload FROM observations").fetchone()[0]
        self.assertFalse(json.loads(payload)["setups"][0]["accepted"])

    def test_old_window(self):
        with self.assertRaises(ValueError):
            journal(self.db,"TEST",self.rows,[],{},{},self.end+3600)
