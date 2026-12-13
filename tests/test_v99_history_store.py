import unittest
from v99_history_store import valid
class HistoryStoreTest(unittest.TestCase):
    def test_contiguous(self):
        self.assertTrue(valid([[0,10,12,9,11,100,-20],[60,11,12,10,11,100,20]]))
    def test_gap(self):
        self.assertFalse(valid([[0,10,12,9,11,100,-20],[120,11,12,10,11,100,20]]))
    def test_invalid_delta(self):
        self.assertFalse(valid([[0,10,12,9,11,100,101]]))
    def test_empty(self):
        self.assertFalse(valid([]))
