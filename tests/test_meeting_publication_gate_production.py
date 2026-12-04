import unittest
from src.meeting_publication_gate import decide

class ProductionGateTest(unittest.TestCase):
    def test_cases(self):
        day="2026-12-06"
        races=[{"date":day,"track":track,"race_no":n} for track in ("中山","阪神","中京") for n in range(1,13)]
        status={"today_jst":day,"status":"SEALED"}
        tracks={"中山","阪神","中京"}
        for expected,actual,official,valid in [(races,races,tracks,True),(races[:-1],races[:-1],tracks,False),(races,races[:-1],tracks,False),(races,races+[races[0]],tracks,False),(races,races,None,False),([],[],tracks,False)]:
            with self.subTest(valid=valid,expected=len(expected),actual=len(actual)):
                args=(day,status,{"runners":[{"race":r} for r in expected]},{"races":actual},official)
                if valid:self.assertTrue(decide(*args))
                else:
                    with self.assertRaises(ValueError):decide(*args)
        self.assertFalse(decide(day,status,{"runners":[]},{"races":[]},set()))
        with self.assertRaises(ValueError):
            decide(day,dict(status,today_jst="2026-12-05"),{"runners":[{"race":r} for r in races]},{"races":races},tracks)
