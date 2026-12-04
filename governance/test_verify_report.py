import unittest
from verify_report import validate

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.good = dict(status="verified", commit_sha="a"*40, execution_url="example", test_evidence="fixture", artifact_identity="fixture", scope="isolated")
    def test_valid_fixture(self):
        validate(self.good)
    def test_missing_fields(self):
        for key in ("commit_sha","execution_url","test_evidence","artifact_identity","scope"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate({k:v for k,v in self.good.items() if k!=key})
    def test_production(self):
        with self.assertRaises(ValueError):
            validate(dict(self.good,scope="production"))
    def test_performance(self):
        with self.assertRaises(ValueError):
            validate(dict(self.good,performance_claim=True))
    def test_protected(self):
        with self.assertRaises(ValueError):
            validate(dict(self.good,changes_protected_logic=True))
    def test_blocked(self):
        with self.assertRaises(ValueError):
            validate(dict(status="blocked",blocker="fixture",completion_claim=True))
        validate(dict(status="blocked",blocker="fixture"))
if __name__=="__main__":
    unittest.main()
