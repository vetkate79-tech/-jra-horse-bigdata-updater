"""Exercise the actual supplier subprocess, not a mocked subprocess."""
import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src import run_endless_validation as runner

class SupplierProcessTests(unittest.TestCase):
    def test_real_subprocess_recovers_without_reusing_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, state = root / "input.csv", root / "state.json"
            supplier = root / "supplier"
            supplier.write_text("""#!/usr/bin/env python3
import csv, sys
from pathlib import Path
p = Path(sys.argv[1])
with p.open("w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["week","race_id","model_version","stake_yen","payout_yen","is_hit","data_status"])
    for week in range(1,6):
        for i in range(20):
            w.writerow([str(week),f"synthetic-{week}-{i}","A",100,150,1,"PASS"])
""")
            supplier.chmod(0o700)
            with patch.object(runner, "SOURCE", source), patch.object(runner, "STATE", state), patch.dict(os.environ, {"PDCA_FRESH_INPUT_EXECUTABLE": str(supplier)}):
                self.assertEqual(runner.cli(), 0)
                first = runner.load_state()
                self.assertEqual(len(first["diagnostic_exposure_ids"]), 100)
                self.assertEqual(first["last_run_new_evaluated_weeks"], 1)
                self.assertEqual(runner.cli(), 2)
                second = runner.load_state()
                self.assertEqual(first["diagnostic_exposure_ids"], second["diagnostic_exposure_ids"])
                self.assertEqual(first["evaluated_weeks"], second["evaluated_weeks"])
                self.assertEqual(second["last_run_outcome"], "NO_PROGRESS")
