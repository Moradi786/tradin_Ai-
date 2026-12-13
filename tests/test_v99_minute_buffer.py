import unittest
from v99_minute_buffer import MinuteBuffer
class MinuteBufferTests(unittest.TestCase):
    def test_retention(self):
        b=MinuteBuffer(minutes=6,limit=2)
        a=(60000,10,1,"buy","1")
        b.add(a); b.add(a)
        b.add((120000,10,1,"sell","2"))
        self.assertEqual(b.get(60),[a])
        b.add((60001,11,1,"buy","1"))
        self.assertEqual(b.get(60),[])
    def test_overflow(self):
        b=MinuteBuffer(limit=1)
        b.add((60000,10,1,"buy","1"))
        b.add((60001,10,1,"buy","2"))
        self.assertEqual(b.get(60),[])
        b.add((60002,10,1,"buy","3"))
        self.assertEqual(b.get(60),[])
if __name__=="__main__": unittest.main()
