import unittest
from research_v94 import context
class ContextTests(unittest.TestCase):
    def test_warmup_and_volume(self):
        rows=[(i*60,100,101,99,100) for i in range(3100)]
        flow=[(100,0)]*3099+[(400,0)]
        get=context(rows,flow,rows,1)
        self.assertEqual(get((60,1,99,"B",True)),set())
        flags=get((3100*60,1,99,"B",True))
        self.assertIn("range",flags)
        self.assertIn("volume_3.0",flags)
        self.assertNotIn("btc_240",flags)
