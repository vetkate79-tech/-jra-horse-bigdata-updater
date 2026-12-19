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

from datetime import datetime, timezone
from src.run_endless_validation import validate_prerace_input

class PreRaceBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,12,19,10,tzinfo=timezone.utc)
        self.payload = dict(race_id="synthetic",captured_at="2026-12-19T09:00:00+00:00",post_at="2026-12-20T00:40:00+00:00",expected_count=2,entries=[dict(horse_number=1,frame_number=1,cancelled=False),dict(horse_number=2,frame_number=2,cancelled=True)])
    def test_valid(self):
        self.assertTrue(validate_prerace_input(self.payload,self.now))
    def test_future_capture(self):
        self.payload["captured_at"]="2026-12-19T11:00:00+00:00"
        self.assertFalse(validate_prerace_input(self.payload,self.now))
    def test_post_time(self):
        self.payload["post_at"]=self.now.isoformat()
        self.assertFalse(validate_prerace_input(self.payload,self.now))
    def test_result_field(self):
        self.payload["entries"][0]["finish"]=1
        self.assertFalse(validate_prerace_input(self.payload,self.now))
    def test_unknown_cancel(self):
        self.payload["entries"][0]["cancelled"]=None
        self.assertFalse(validate_prerace_input(self.payload,self.now))
    def test_all_cancelled(self):
        self.payload["entries"][0]["cancelled"]=True
        self.assertFalse(validate_prerace_input(self.payload,self.now))
    def test_naive_time(self):
        self.payload["captured_at"]="2026-12-19T09:00:00"
        self.assertFalse(validate_prerace_input(self.payload,self.now))
