"""A timed-out supplier must not turn consumed races into fresh evidence."""
import csv
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src import run_endless_validation as runner

class SupplierTimeoutTests(unittest.TestCase):
    def test_timeout_preserves_exposure(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "input.csv"
            state = Path(tmp) / "state.json"
            with source.open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["week","race_id","model_version","stake_yen","payout_yen","is_hit","data_status"])
                w.writerow(["1","synthetic-timeout","A",100,0,0,"PASS"])
            with patch.object(runner,"SOURCE",source), patch.object(runner,"STATE",state), patch.dict(os.environ,{"PDCA_FRESH_INPUT_EXECUTABLE":"supplier"}), patch.object(runner.subprocess,"run",side_effect=subprocess.TimeoutExpired("supplier",120)) as supplier:
                self.assertEqual(runner.cli(),2)
                result=runner.load_state()
                self.assertIn("synthetic-timeout",result["diagnostic_exposure_ids"])
                self.assertEqual(result["last_run_new_evaluated_weeks"],0)
                self.assertEqual(result["last_run_attempts"][-1]["error"],"TimeoutExpired")
                self.assertEqual(result["last_run_outcome"],"NO_PROGRESS")
                supplier.assert_called_once_with(["supplier",str(source),str(state)],check=True,timeout=120)
