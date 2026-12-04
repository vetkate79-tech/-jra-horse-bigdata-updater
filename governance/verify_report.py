"""Validate report evidence structure; does not authenticate remote evidence."""
import json
import re
import sys

def validate(report):
    if report.get("status") not in ("verified", "blocked"):
        raise ValueError("invalid status")
    if report["status"] == "blocked":
        if not report.get("blocker") or report.get("completion_claim"):
            raise ValueError("blocked report must disclose blocker without completion")
        return
    if not re.fullmatch(r"[0-9a-f]{40}", report.get("commit_sha", "")):
        raise ValueError("exact commit required")
    for key in ("execution_url", "test_evidence", "artifact_identity"):
        if not report.get(key):
            raise ValueError("missing " + key)
    if report.get("scope") not in ("isolated", "production"):
        raise ValueError("scope required")
    if report["scope"] == "production" and not report.get("production_verification"):
        raise ValueError("production evidence required")
    if report.get("performance_claim"):
        for key in ("raw_timings", "method", "environment", "workload"):
            if not report.get(key):
                raise ValueError("missing performance evidence: " + key)
    if report.get("changes_protected_logic") and not report.get("explicit_authorization"):
        raise ValueError("unauthorized protected change")

if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        validate(json.load(f))
    print("Evidence structure PASS; source authenticity must be verified separately.")
