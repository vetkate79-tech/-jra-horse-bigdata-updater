import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from src.pdca_prerace_cancel_adapter import refresh_prerace

class PreRaceCancelAdapter(unittest.TestCase):
    def test_time_gate_and_persistence(self):
        with TemporaryDirectory() as d:
            db = Path(d)/"state.db"
            now = datetime.fromisoformat("2026-12-20T15:00:00+09:00")
            p = dict(race_id="synthetic", captured_at="2026-12-20T14:00:00+09:00",
                     post_at="2026-12-20T16:15:00+09:00", expected_count=2,
                     entries=[dict(horse_number=1,frame_number=1,cancelled=False),
                              dict(horse_number=2,frame_number=2,cancelled=True)])
            for stamp in ("2026-12-20T16:15:00+09:00","2026-12-20T15:01:00+09:00","2026-12-20T14:00:00"):
                with self.assertRaises(ValueError):
                    refresh_prerace(db,dict(p,captured_at=stamp),now)
                self.assertFalse(db.exists())
            self.assertTrue(refresh_prerace(db,p,now)["entries"][1]["cancelled"])
            fresh = dict(p,entries=[dict(row,cancelled=False) for row in p["entries"]])
            self.assertTrue(refresh_prerace(db,fresh,now)["entries"][1]["cancelled"])
            with self.assertRaises(ValueError):
                refresh_prerace(db,fresh,datetime.fromisoformat(p["post_at"]))

    def test_rejected_merged_field_does_not_poison_storage(self):
        with TemporaryDirectory() as d:
            db = Path(d)/"state.db"
            now = datetime.fromisoformat("2026-12-20T15:00:00+09:00")
            p = dict(race_id="synthetic-rollback", captured_at="2026-12-20T14:00:00+09:00",
                     post_at="2026-12-20T16:15:00+09:00", expected_count=2,
                     entries=[dict(horse_number=1,frame_number=1,cancelled=False),
                              dict(horse_number=2,frame_number=2,cancelled=True)])
            refresh_prerace(db,p,now)
            contradictory = dict(p,entries=[dict(p["entries"][0],cancelled=True),
                                            dict(p["entries"][1],cancelled=False)])
            with self.assertRaisesRegex(ValueError,"no active runners"):
                refresh_prerace(db,contradictory,now)
            self.assertEqual(refresh_prerace(db,p,now)["entries"],p["entries"])
