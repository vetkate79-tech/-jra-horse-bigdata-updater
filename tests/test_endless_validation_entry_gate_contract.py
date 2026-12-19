import unittest
from src.run_endless_validation import validate_entry

class EntryGateTests(unittest.TestCase):
    def test_complete(self):
        self.assertTrue(validate_entry([{"horse_number":1,"frame_number":1},{"horse_number":2,"frame_number":2}],2))
    def test_blank(self):
        self.assertFalse(validate_entry([{"horse_number":None,"frame_number":None}],1))
    def test_duplicate(self):
        self.assertFalse(validate_entry([{"horse_number":1,"frame_number":1}]*2,2))
    def test_truncated(self):
        self.assertFalse(validate_entry([{"horse_number":1,"frame_number":1}],2))
    def test_boolean(self):
        self.assertFalse(validate_entry([{"horse_number":True,"frame_number":1}],1))

    def test_cancelled_number_retained(self):
        self.assertTrue(validate_entry([{"horse_number":1,"frame_number":1,"cancelled":True},{"horse_number":2,"frame_number":2}],2))
    def test_invalid_row(self):
        self.assertFalse(validate_entry([None],1))
    def test_invalid_frame(self):
        self.assertFalse(validate_entry([{"horse_number":1,"frame_number":9}],1))
    def test_oversized(self):
        self.assertFalse(validate_entry([{"horse_number":n,"frame_number":8} for n in range(1,20)],19))
