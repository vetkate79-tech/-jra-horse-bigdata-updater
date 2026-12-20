"""Regression for cancellation identity and stale snapshot handling (synthetic only)."""
import unittest

def merge_cancelled(previous, incoming):
    if previous["race_id"] != incoming["race_id"]:
        raise ValueError("race mismatch")
    old = {r["horse_number"]: r for r in previous["entries"]}
    new = {r["horse_number"]: r for r in incoming["entries"]}
    if len(old) != len(previous["entries"]) or len(new) != len(incoming["entries"]) or old.keys() != new.keys():
        raise ValueError("incomplete or duplicate field")
    result = []
    for n in sorted(old):
        if old[n]["frame_number"] != new[n]["frame_number"]:
            raise ValueError("frame mismatch")
        result.append({**new[n], "cancelled": old[n]["cancelled"] or new[n]["cancelled"]})
    return {**incoming, "entries": result}

class CancellationRegression(unittest.TestCase):
    def test_stale_refresh(self):
        rows = [{"horse_number": n, "frame_number": (n+1)//2, "cancelled": n==2} for n in range(1,17)]
        old = {"race_id":"synthetic", "entries":rows}
        fresh = {"race_id":"synthetic", "entries":[{**r,"cancelled":False} for r in rows]}
        merged = merge_cancelled(old,fresh)
        self.assertEqual(sum(not r["cancelled"] for r in merged["entries"]),15)
        self.assertEqual(merged["entries"][1]["horse_number"],2)
        self.assertEqual(merge_cancelled(merged,fresh),merged)
    def test_missing_identity(self):
        old={"race_id":"synthetic","entries":[{"horse_number":2,"frame_number":1,"cancelled":True}]}
        with self.assertRaises(ValueError):
            merge_cancelled(old,{"race_id":"synthetic","entries":[]})
    def test_cross_race(self):
        with self.assertRaises(ValueError):
            merge_cancelled({"race_id":"a"},{"race_id":"b"})
