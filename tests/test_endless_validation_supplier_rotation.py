"""Regression: supplier must recover across four disjoint diagnostic cohorts."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src import run_endless_validation as runner

class SupplierRotationTests(unittest.TestCase):
    def test_four_fresh_cohorts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, state = root / "input.csv", root / "state.json"
            supplier = root / "supplier"
            supplier.write_text("""#!/usr/bin/env python3
import csv, json, sys
from pathlib import Path
p, s = map(Path, sys.argv[1:])
used = json.loads(s.read_text()).get("diagnostic_exposure_ids", {}) if s.exists() else {}
batch = len(used) // 100
with p.open("w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["week","race_id","model_version","stake_yen","payout_yen","is_hit","data_status"])
    for week in range(5):
        for i in range(20):
            w.writerow([f"{batch*5+week:04d}",f"rotation-{batch}-{week}-{i}","A",100,150,1,"PASS"])
""")
            supplier.chmod(0o700)
            with patch.object(runner, "SOURCE", source), patch.object(runner, "STATE", state), patch.dict(os.environ, {"PDCA_FRESH_INPUT_EXECUTABLE": str(supplier)}):
                prior = set()
                for cycle in range(1,5):
                    self.assertEqual(runner.cli(), 0)
                    snapshot = runner.load_state()
                    ids = set(snapshot["diagnostic_exposure_ids"])
                    self.assertTrue(prior <= ids)
                    self.assertEqual(len(ids-prior), 100)
                    self.assertEqual(len(snapshot["evaluated_weeks"]), cycle)
                    self.assertEqual(snapshot["evaluation_scope"], "DIAGNOSTIC_ONLY")
                    self.assertEqual(snapshot["last_run_new_evaluated_weeks"], 1)
                    prior = ids
