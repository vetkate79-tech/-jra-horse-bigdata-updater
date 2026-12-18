import unittest
from datetime import datetime, timezone

def validate_entry(rows, expected_count):
    """Fail closed on incomplete or contradictory pre-race numbering."""
    if type(expected_count) is not int or expected_count < 1 or len(rows) != expected_count:
        return False
    numbers = []
    for row in rows:
        n, frame = row.get("horse_number"), row.get("frame_number")
        if type(n) is not int or type(frame) is not int or not 1 <= frame <= 8:
            return False
        numbers.append(n)
    return sorted(numbers) == list(range(1, expected_count + 1))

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
