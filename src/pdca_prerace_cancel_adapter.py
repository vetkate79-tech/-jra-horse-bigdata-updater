"""Diagnostic adapter: reject late captures before touching cancellation storage."""
from src.pdca_cancel_gate import refresh
from src.run_endless_validation import validate_prerace_input

def refresh_prerace(db, payload, now):
    if now.utcoffset() is None or not validate_prerace_input(payload, now):
        raise ValueError("invalid pre-race snapshot")
    rows = refresh(db, payload["race_id"], payload["entries"],
                   payload["expected_count"], payload["captured_at"])
    if not any(not row["cancelled"] for row in rows):
        raise ValueError("no active runners")
    return dict(payload, entries=rows)
