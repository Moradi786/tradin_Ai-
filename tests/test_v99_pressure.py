import unittest
from unittest.mock import patch
import v99_pressure as p
class PressureTests(unittest.TestCase):
    def test_hysteresis(self):
        with patch.object(p,"_paused",False),patch.object(p,"_lag_until",0),patch.object(p,"memory_mib",side_effect=[320,400,370,330,None]):
            self.assertEqual([p.paused() for _ in range(5)],[False,True,True,False,False])
    def test_lag(self):
        with patch.object(p,"_paused",False),patch.object(p,"_lag_until",100),patch.object(p,"memory_mib",return_value=200),patch.object(p.time,"monotonic",return_value=99):
            self.assertTrue(p.paused())
