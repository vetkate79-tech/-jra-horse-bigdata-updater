"""Regression: supplier failure must preserve previously consumed race IDs.
Audit baseline: a8e9ad31e88fc69d83a948a42736932b34d81218.
CI run 49051224753 succeeded; artifact IDs 16649895405, 16649751669,
16649551515, 16649052570 (metadata verified, contents not verified).
Real races: 0; formal races: 0. Next: trusted real supplier and seal audit.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src import run_endless_validation as runner

class SupplierTimeoutRegression(unittest.TestCase):
    def test_nonzero_supplier_preserves_exposure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, state = root / "input.csv", root / "state.json"
            supplier = root / "supplier"
            supplier.write_text("#!/bin/sh\nexit 17\n")
            supplier.chmod(0o700)
            with patch.object(runner, "SOURCE", source), patch.object(runner, "STATE", state), patch.dict(os.environ, {"PDCA_FRESH_INPUT_EXECUTABLE": str(supplier)}):
                runner.save({"race_usage": {"old": {"purpose": "DIAGNOSTIC_TEST"}}, "diagnostic_exposure_ids": {"old": True}, "evaluated_weeks": []})
                self.assertEqual(runner.cli(), 2)
                result = runner.load_state()
                self.assertEqual(result["diagnostic_exposure_ids"], {"old": True})
                self.assertEqual(result["race_usage"]["old"]["purpose"], "DIAGNOSTIC_TEST")
                self.assertEqual(result["last_run_attempts"][-1]["error"], "CalledProcessError")
                self.assertEqual(result["last_run_new_evaluated_weeks"], 0)
