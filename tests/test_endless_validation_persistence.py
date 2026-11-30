import csv
import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("endless", Path(__file__).resolve().parents[1] / "src/run_endless_validation.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        old = m.SOURCE, m.STATE
        self.addCleanup(lambda: setattr(m, "SOURCE", old[0]))
        self.addCleanup(lambda: setattr(m, "STATE", old[1]))
        m.SOURCE = Path(self.tmp.name) / "input.csv"
        m.STATE = Path(self.tmp.name) / "state.json"

    def row(self, week, i):
        return dict(week=str(week), race_id=f"{week}-{i}", model_version="A",
                    stake_yen="100", payout_yen="150", is_hit="1", data_status="PASS")

    def run_rows(self, rows):
        with m.SOURCE.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(self.row(0, 0)))
            w.writeheader()
            w.writerows(rows)
        m.main()
        return m.load_state()

    def test_shrink_and_restart(self):
        rows = [self.row(w, i) for w in range(1, 6) for i in range(5)]
        first = self.run_rows(rows)
        self.assertEqual(len(first["evaluated_weeks"]), 1)
        second = self.run_rows([self.row(6, i) for i in range(5)])
        self.assertEqual(len(second["evaluated_weeks"]), 2)
        self.assertEqual(second["diagnostic_training_stats"]["A"]["bets"], 20)
        third = self.run_rows([self.row(6, i) for i in range(5)])
        self.assertEqual(len(third["evaluated_weeks"]), 2)

    def test_duplicate_quarantine_persists(self):
        r = self.row(1, 0)
        first = self.run_rows([r, r])
        self.assertEqual(first["race_usage"][r["race_id"]]["purpose"], "QUARANTINE")
        second = self.run_rows([r])
        self.assertEqual(second["race_usage"][r["race_id"]]["purpose"], "QUARANTINE")

    def test_missing_payout_not_loss(self):
        r = self.row(1, 0)
        r["payout_yen"] = ""
        state = self.run_rows([r])
        self.assertEqual(state["race_usage"][r["race_id"]]["purpose"], "QUARANTINE")
        self.assertFalse(state["evaluated_weeks"])

if __name__ == "__main__":
    unittest.main()
