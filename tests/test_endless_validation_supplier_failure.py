"""Regression: supplier failure must not turn a consumed cohort into progress."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src import run_endless_validation as runner

class SupplierFailureTests(unittest.TestCase):
    def test_nonzero_supplier_preserves_exposure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, state = root / "input.csv", root / "state.json"
            source.write_text("week,race_id,model_version,stake_yen,payout_yen,is_hit,data_status\n1,synthetic-failure,A,100,0,0,PASS\n")
            supplier = root / "supplier"
            supplier.write_text("#!/bin/sh\nexit 17\n")
            supplier.chmod(0o700)
            with patch.object(runner, "SOURCE", source), patch.object(runner, "STATE", state), patch.dict(os.environ, {"PDCA_FRESH_INPUT_EXECUTABLE": str(supplier)}):
                self.assertEqual(runner.cli(), 2)
                result = runner.load_state()
                self.assertIn("synthetic-failure", result["diagnostic_exposure_ids"])
                self.assertEqual(result["last_run_attempts"][1]["error"], "CalledProcessError")
                self.assertEqual(result["last_run_new_evaluated_weeks"], 0)
                self.assertEqual(result["last_run_outcome"], "NO_PROGRESS")
