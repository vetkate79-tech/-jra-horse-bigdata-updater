"""Fail closed if a regression process exits without fresh evidence."""
import subprocess
import tempfile
import unittest
from pathlib import Path
import sys

def run_with_evidence(command, directory):
    directory = Path(directory)
    for attempt in range(2):
        evidence = directory / ("attempt-%d.log" % attempt)
        if evidence.exists():
            raise FileExistsError(evidence)
        result = subprocess.run(command + [str(evidence)], capture_output=True, timeout=30)
        (directory / ("attempt-%d.exit" % attempt)).write_text(str(result.returncode))
        if result.returncode == 0 and evidence.is_file() and evidence.stat().st_size:
            return evidence
    raise RuntimeError("no fresh evidence after bounded retry")

class EvidenceRecoveryTests(unittest.TestCase):
    def test_missing_evidence_then_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            command = [sys.executable, "-c", "import pathlib,sys; p=pathlib.Path(sys.argv[1]); p.write_text('synthetic evidence') if p.name == 'attempt-1.log' else None"]
            self.assertEqual(run_with_evidence(command,tmp).name,"attempt-1.log")
            self.assertFalse((Path(tmp)/"attempt-0.log").exists())
    def test_missing_evidence_twice_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                run_with_evidence([sys.executable,"-c","pass"],tmp)
            self.assertEqual(len(list(Path(tmp).glob("*.exit"))),2)
    def test_stale_evidence_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/"attempt-0.log").write_text("stale")
            with self.assertRaises(FileExistsError):
                run_with_evidence([sys.executable,"-c","pass"],tmp)

    def test_runtime_no_progress_retries_without_reset(self):
        from unittest.mock import patch
        from src import run_endless_validation as runner
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "state.json"
            with patch.object(runner, "STATE", state_path):
                def no_progress():
                    state = runner.load_state()
                    state.setdefault("diagnostic_exposure_ids", {})["synthetic-id"] = True
                    runner.save(state)
                with patch.object(runner, "_main_locked", side_effect=no_progress) as run:
                    self.assertEqual(runner.cli(), 2)
                    self.assertEqual(run.call_count, 2)
                state = runner.load_state()
                self.assertEqual(len(state["last_run_attempts"]), 2)
                self.assertIn("synthetic-id", state["diagnostic_exposure_ids"])
                self.assertEqual(state["last_run_outcome"], "NO_PROGRESS")

    def test_partial_commit_then_empty_retry_is_not_success(self):
        from unittest.mock import patch
        from src import run_endless_validation as runner
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(runner, "STATE", Path(tmp) / "state.json"):
                def partial():
                    state = runner.load_state()
                    state.setdefault("evaluated_weeks", []).append({"week": "synthetic"})
                    state.setdefault("diagnostic_exposure_ids", {})["synthetic-id"] = True
                    runner.save(state)
                    raise OSError("synthetic partial failure")
                with patch.object(runner, "_main_locked", side_effect=[None, None]) as run:
                    run.side_effect = lambda: partial() if run.call_count == 1 else None
                    self.assertEqual(runner.cli(), 2)
                    self.assertEqual(run.call_count, 2)
                state = runner.load_state()
                self.assertEqual([a["new_evaluated_weeks"] for a in state["last_run_attempts"]], [1, 0])
                self.assertEqual([a["cumulative_new_evaluated_weeks"] for a in state["last_run_attempts"]], [1, 1])
                self.assertEqual(state["last_run_outcome"], "NO_PROGRESS")
                self.assertIn("synthetic-id", state["diagnostic_exposure_ids"])

    def test_partial_failure_then_fresh_progress_succeeds(self):
        from unittest.mock import patch
        from src import run_endless_validation as runner
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(runner, "STATE", Path(tmp) / "state.json"):
                def attempt():
                    state = runner.load_state()
                    weeks = state.setdefault("evaluated_weeks", [])
                    rid = "synthetic-%d" % len(weeks)
                    weeks.append({"week": rid})
                    state.setdefault("diagnostic_exposure_ids", {})[rid] = True
                    runner.save(state)
                    if len(weeks) == 1:
                        raise OSError("synthetic partial failure")
                with patch.object(runner, "_main_locked", side_effect=attempt):
                    self.assertEqual(runner.cli(), 0)
                state = runner.load_state()
                self.assertEqual([a["new_evaluated_weeks"] for a in state["last_run_attempts"]], [1, 1])
                self.assertEqual(state["last_run_outcome"], "PROGRESS")
                self.assertEqual(len(state["diagnostic_exposure_ids"]), 2)
