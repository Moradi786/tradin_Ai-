import unittest
from v99_minute_buffer import MinuteBuffer

class BufferRetentionTests(unittest.TestCase):
    def test_prune_and_late_trade(self):
        b=MinuteBuffer(minutes=6,limit=2)
        b.add((60000,10,1,"buy","1"))
        b.prune(480)
        self.assertEqual(b.get(60),[])
        b.add((60000,10,1,"buy","2"))
        self.assertEqual(b.get(60),[])
        self.assertEqual(len(b.rows),0)
    def test_overflow_stays_rejected(self):
        b=MinuteBuffer(minutes=6,limit=2)
        for i in range(4):
            b.add((60000,10,1,"buy",str(i)))
        self.assertEqual(b.get(60),[])
        self.assertIn(60,b.bad)
        b.prune(480)
        self.assertNotIn(60,b.bad)
