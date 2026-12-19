"""Regression: supplier must deliver distinct cohorts across invocations."""
import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src import run_endless_validation as runner

class FreshCohortTests(unittest.TestCase):
    def test_four_distinct_supplier_cohorts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, state = root / "input.csv", root / "state.json"
            supplier = root / "supplier"
            supplier.write_text("""#!/usr/bin/env python3
import csv, json, sys
from pathlib import Path
p, s = map(Path, sys.argv[1:])
used = json.loads(s.read_text()).get("diagnostic_exposure_ids", {})
batch = len(used) // 100
with p.open("w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["week","race_id","model_version","stake_yen","payout_yen","is_hit","data_status"])
    for week in range(1,6):
        for i in range(20):
            w.writerow([f"{batch*5+week:03}",f"synthetic-{batch}-{week}-{i}","A",100,150,1,"PASS"])
""")
            supplier.chmod(0o700)
            with patch.object(runner,"SOURCE",source), patch.object(runner,"STATE",state), patch.dict(os.environ,{"PDCA_FRESH_INPUT_EXECUTABLE":str(supplier)}):
                previous = set()
                for cycle in range(1,5):
                    self.assertEqual(runner.cli(),0)
                    result = runner.load_state()
                    current = set(result["diagnostic_exposure_ids"])
                    self.assertEqual(len(current-previous),100)
                    self.assertTrue(previous <= current)
                    self.assertEqual(len(result["evaluated_weeks"]),cycle)
                    self.assertEqual(result["evaluation_scope"],"DIAGNOSTIC_ONLY")
                    previous = current
