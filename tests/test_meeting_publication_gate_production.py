import unittest
from src.meeting_publication_gate import decide

class ProductionGateTest(unittest.TestCase):
    def test_cases(self):
        day="2026-12-06"
        race={"date":day,"track":"中山","race_no":1}
        other=dict(race,race_no=2)
        status={"today_jst":day,"status":"SEALED"}
        for expected,actual,valid in [([race],[race],True),([race,other],[race],False),([race],[race,race],False),([],[],False),([race],[dict(race,date="2026-12-07")],False),([dict(race,race_no=0)],[race],False)]:
            with self.subTest(expected=expected,actual=actual):
                args=(day,status,{"runners":[{"race":r} for r in expected]},{"races":actual})
                if valid:self.assertTrue(decide(*args))
                else:
                    with self.assertRaises(ValueError):decide(*args)
        with self.assertRaises(ValueError):
            decide(day,dict(status,today_jst="2026-12-05"),{"runners":[{"race":race}]},{"races":[race]})
