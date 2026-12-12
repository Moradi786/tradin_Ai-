import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import v99_shadow as v
class CacheTest(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d, patch.object(v,"_cache_dir",Path(d)):
            rows=[[0,100,101,99,100,10,0],[60,100,101,99,100,10,0]]
            v.save_cache("BTCUSDT",rows)
            self.assertEqual(v.load_cache("BTCUSDT"),rows)
            rows[1][0]=120
            v.save_cache("BTCUSDT",rows)
            self.assertEqual(v.load_cache("BTCUSDT"),[])
