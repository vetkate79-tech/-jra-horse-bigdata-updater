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
        return dict(week=f"{week:02d}", race_id=f"{week}-{i}", model_version="A",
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
        blocked = self.run_rows([self.row(6, i) for i in range(5)])
        self.assertEqual(len(blocked["evaluated_weeks"]), 1)
        fresh = [self.row(w, i) for w in range(7, 12) for i in range(5)]
        second = self.run_rows(rows + fresh)
        self.assertEqual(len(second["evaluated_weeks"]), 2)
        self.assertEqual(second["evaluated_weeks"][-1]["week"], "11")
        self.assertEqual(second["race_usage"]["6-0"]["purpose"], "DIAGNOSTIC_EXPOSED")
        self.assertEqual(second["diagnostic_training_stats"]["A"]["bets"], 20)
        third = self.run_rows(rows + fresh)
        self.assertEqual(second["race_usage"], third["race_usage"])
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

    def test_late_model_cannot_enter_training(self):
        rows = [self.row(w, i) for w in range(1, 6) for i in range(5)]
        first = self.run_rows(rows)
        rid = rows[0]["race_id"]
        self.assertEqual(set(first["diagnostic_training_observations"][rid]), {"A"})
        late = dict(rows[0], model_version="B", payout_yen="99999")
        second = self.run_rows([late] + [self.row(6, i) for i in range(5)])
        self.assertEqual(set(second["diagnostic_training_observations"][rid]), {"A"})
        self.assertNotIn("B", second["diagnostic_training_stats"])
        self.assertEqual(second["diagnostic_training_stats"]["A"]["bets"], 20)

    def test_crash_after_reservation_consumes_ids(self):
        from unittest.mock import patch
        rows = [self.row(w, i) for w in range(1, 6) for i in range(5)]
        with patch.object(m, "num", side_effect=RuntimeError("simulated crash")):
            with self.assertRaisesRegex(RuntimeError, "simulated crash"):
                self.run_rows(rows)
        reserved = m.load_state()
        self.assertEqual(set(reserved["diagnostic_exposure_ids"]),
                         {r["race_id"] for r in rows})
        restarted = self.run_rows(rows)
        self.assertFalse(restarted["evaluated_weeks"])
        self.assertTrue(all(r["race_id"] in restarted["race_usage"] for r in rows))

    def test_unselected_model_is_consumed(self):
        rows = [self.row(w, i) for w in range(1, 6) for i in range(5)]
        other = dict(self.row(5, 99), model_version="B")
        first = self.run_rows(rows + [other])
        self.assertEqual(first["race_usage"][other["race_id"]]["purpose"],
                         "DIAGNOSTIC_EXPOSED")
        second = self.run_rows([dict(other, model_version="A", week="6")])
        self.assertEqual(len(second["evaluated_weeks"]), 1)

    @unittest.skipUnless(__import__("os").name == "posix", "POSIX lock required")
    def test_parallel_processes_consume_once(self):
        import multiprocessing
        import contextlib
        import io
        ctx = multiprocessing.get_context("fork")
        rows = [self.row(w, i) for w in range(1, 6) for i in range(5)]
        with m.SOURCE.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        gate = ctx.Event()
        def worker():
            gate.wait(10)
            with contextlib.redirect_stdout(io.StringIO()):
                m.main()
        processes = [ctx.Process(target=worker) for _ in range(4)]
        try:
            for p in processes:
                p.start()
            gate.set()
            for p in processes:
                p.join(15)
                self.assertEqual(p.exitcode, 0)
            state = m.load_state()
            self.assertEqual(len(state["evaluated_weeks"]), 1)
            self.assertEqual(len(state["race_usage"]), 25)
            self.assertEqual(state["diagnostic_training_stats"]["A"]["bets"], 20)
            self.assertEqual(len(state["diagnostic_exposure_ids"]), 25)
        finally:
            for p in processes:
                if p.is_alive():
                    p.terminate()
                if p.pid is not None:
                    p.join(5)

    def test_settlement_boundary_rejects_unknown_and_zero_stake(self):
        for flag in ("", None, "unknown", "pending"):
            with self.subTest(flag=flag):
                self.assertFalse(m.settlement_valid(dict(stake_yen="100", payout_yen="0", is_hit=flag)))
        self.assertFalse(m.settlement_valid(dict(stake_yen="0", payout_yen="0", is_hit="0")))
        self.assertTrue(m.settlement_valid(dict(stake_yen="100", payout_yen="0", is_hit="0")))

    def test_four_cycles_continue_after_milestone(self):
        for cycle in range(4):
            rows = [self.row(w, i) for w in range(1+cycle*5, 6+cycle*5) for i in range(5)]
            state = self.run_rows(rows)
            self.assertEqual(len(state["evaluated_weeks"]), cycle+1)
            self.assertEqual(len(state["race_usage"]), (cycle+1)*25)
            self.assertFalse(state["completed"])
        self.assertTrue(state["milestone_three_weeks"])
        self.assertEqual(state["current_streak"], 4)
        replay = self.run_rows(rows)
        self.assertEqual(replay["race_usage"], state["race_usage"])
        self.assertEqual(replay["evaluated_weeks"], state["evaluated_weeks"])


    def test_recovery_with_fresh_cohort_after_crash(self):
        from unittest.mock import patch
        rows = [self.row(w, i) for w in range(1, 6) for i in range(5)]
        with patch.object(m, "num", side_effect=RuntimeError("simulated crash")):
            with self.assertRaises(RuntimeError):
                self.run_rows(rows)
        fresh = [self.row(w, i) for w in range(6, 11) for i in range(5)]
        state = self.run_rows(rows + fresh)
        self.assertEqual(len(state["evaluated_weeks"]), 1)
        self.assertEqual(state["evaluated_weeks"][0]["week"], "10")
        self.assertEqual(len(state["race_usage"]), 50)
        self.assertTrue(all(state["race_usage"][r["race_id"]]["purpose"] == "DIAGNOSTIC_RESERVED" for r in rows))


    def test_cli_no_progress_is_failure_then_fresh_data_recovers(self):
        self.assertEqual(m.cli(), 2)
        self.assertEqual(m.load_state()["last_run_outcome"], "NO_PROGRESS")
        rows = [self.row(w, i) for w in range(1, 6) for i in range(5)]
        with m.SOURCE.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        self.assertEqual(m.cli(), 0)
        self.assertEqual(m.load_state()["last_run_new_evaluated_weeks"], 1)
        self.assertEqual(m.cli(), 2)
        self.assertEqual(m.load_state()["last_run_new_evaluated_weeks"], 0)
        self.assertEqual(len(m.load_state()["evaluated_weeks"]), 1)


    def test_thousand_unique_rows_across_forty_cycles(self):
        for cycle in range(40):
            rows = [self.row(w, i) for w in range(1+cycle*5, 6+cycle*5) for i in range(5)]
            state = self.run_rows(rows)
            self.assertEqual(len(state["evaluated_weeks"]), cycle+1)
            self.assertEqual(len(state["race_usage"]), (cycle+1)*25)
            self.assertFalse(state["completed"])
        self.assertEqual(len(state["diagnostic_exposure_ids"]), 1000)
        self.assertEqual(sum(w["bets"] for w in state["evaluated_weeks"]), 200)
        self.assertEqual(self.run_rows(rows)["race_usage"], state["race_usage"])


    def test_cli_supplier_recovers_with_fresh_ids(self):
        import os
        from unittest.mock import patch
        old = [self.row(w, i) for w in range(1, 6) for i in range(5)]
        self.run_rows(old)
        fresh = [self.row(w, i) for w in range(6, 11) for i in range(5)]
        def supply(command, **kwargs):
            self.assertEqual(command, ["fixture-supplier", str(m.SOURCE), str(m.STATE)])
            with m.SOURCE.open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(old[0]))
                writer.writeheader()
                writer.writerows(old + fresh)
        with patch.dict(os.environ, {"PDCA_FRESH_INPUT_EXECUTABLE": "fixture-supplier"}):
            with patch.object(m.subprocess, "run", side_effect=supply) as invoked:
                self.assertEqual(m.cli(), 0)
                self.assertEqual(invoked.call_count, 1)
        state = m.load_state()
        self.assertEqual(len(state["race_usage"]), 50)
        self.assertEqual(len(state["evaluated_weeks"]), 2)
        self.assertEqual([a["new_evaluated_weeks"] for a in state["last_run_attempts"]], [0, 1])

if __name__ == "__main__":
    unittest.main()
