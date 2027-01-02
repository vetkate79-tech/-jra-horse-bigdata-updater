"""Regression: supplier failure must not erase previously exposed race IDs."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src import run_endless_validation as runner

class SupplierLedgerFailureTests(unittest.TestCase):
    def test_supplier_nonzero_preserves_prior_exposure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, state = root / "missing.csv", root / "state.json"
            supplier = root / "supplier"
            supplier.write_text("#!/bin/sh\nexit 17\n")
            supplier.chmod(0o700)
            initial = {"evaluated_weeks": [], "race_usage": {"old": {"purpose": "QUARANTINE", "result_access": True}}, "diagnostic_exposure_ids": {"old": True}}
            state.write_text(json.dumps(initial))
            with patch.object(runner, "SOURCE", source), patch.object(runner, "STATE", state), patch.dict(os.environ, {"PDCA_FRESH_INPUT_EXECUTABLE": str(supplier)}):
                self.assertEqual(runner.cli(), 2)
                actual = runner.load_state()
                self.assertEqual(actual["race_usage"], initial["race_usage"])
                self.assertEqual(actual["diagnostic_exposure_ids"], initial["diagnostic_exposure_ids"])
                self.assertEqual(actual["last_run_attempts"][-1]["error"], "CalledProcessError")
                self.assertEqual(actual["last_run_new_evaluated_weeks"], 0)
                self.assertEqual(actual["last_run_outcome"], "NO_PROGRESS")
