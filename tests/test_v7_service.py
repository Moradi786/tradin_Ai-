import unittest
from v7_service import closed, risk_check

class V7Tests(unittest.TestCase):
    def test_closed(self):
        self.assertEqual(closed([[0],[60000]],60,now=90),[[0]])
    def test_nearest_target(self):
        self.assertEqual(risk_check("LONG",100,99,[101,105])["status"],"LOW RR")
    def test_short(self):
        self.assertEqual(risk_check("SHORT",100,101,[97])["status"],"READY")
    def test_wrong_stop(self):
        self.assertEqual(risk_check("LONG",100,101,[105])["status"],"STOP DISTANCE")
    def test_no_target(self):
        self.assertEqual(risk_check("LONG",100,99,[98])["status"],"NO TARGET")
