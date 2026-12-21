"""Capture and audit in one invocation; never authorize predictions."""
import argparse
import json
import time
from pathlib import Path
from nar_capture_official_card import capture
from nar_audit_capture import audit


import re
import unicodedata
from html.parser import HTMLParser

class _CardHeadings(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = None
        self.headings = []
    def handle_starttag(self, tag, attrs):
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.active = tag
            self.headings.append("")
    def handle_endtag(self, tag):
        if tag == self.active:
            self.active = None
    def handle_data(self, data):
        if self.active:
            self.headings[-1] += data

def verify_body_identity(raw, target):
    parser = _CardHeadings()
    parser.feed(raw.decode("utf-8-sig", errors="strict"))
    pattern = re.compile(r"([0-9]{4})年([0-9]{1,2})月([0-9]{1,2})日(?:\([^)]*\))?([一-龯]+)第([0-9]{1,2})競走")
    identities = set()
    for heading in parser.headings:
        normalized = re.sub(r"\s+", "", unicodedata.normalize("NFKC", heading))
        for y, m, d, track, number in pattern.findall(normalized):
            identities.add((f"{int(y):04d}-{int(m):02d}-{int(d):02d}", track, int(number)))
    expected = (target["date"], target["track"], target["race_no"])
    if identities != {expected}:
        raise ValueError("official body race identity missing or mismatched")
    return {"date": expected[0], "track": expected[1], "race_no": expected[2]}

def extract_history_dates(raw, target):
    """Research-only inventory of dated history cells, not ability features."""
    from datetime import date
    class Cells(HTMLParser):
        def __init__(self):
            super().__init__()
            self.cell = None
            self.cells = []
        def handle_starttag(self, tag, attrs):
            if tag == "td":
                self.cell = []
            elif tag == "br" and self.cell is not None:
                self.cell.append(" ")
        def handle_data(self, data):
            if self.cell is not None:
                self.cell.append(data)
        def handle_endtag(self, tag):
            if tag == "td" and self.cell is not None:
                self.cells.append(" ".join(self.cell))
                self.cell = None
    parser = Cells()
    parser.feed(raw.decode("utf-8-sig", errors="strict"))
    cutoff = date.fromisoformat(target["date"])
    dates = []
    for cell in parser.cells:
        match = re.search(r"(?<![0-9])([0-9]{2})\.([0-9]{2})\.([0-9]{2})\s*[　 ]*[^\s]*\s*[　 ]*[0-9]+頭", cell)
        if match:
            y, m, d = map(int, match.groups())
            day = date(2000 + y, m, d)
            if day >= cutoff:
                raise ValueError("nonhistorical date in official history cell")
            dates.append(day.isoformat())
    return {"dated_cells": len(dates), "dates": dates,
            "status": "RESEARCH_CELL_INVENTORY_NOT_RUNNER_HISTORY"}

def execute(request, day, output, opener=None):
    started = time.monotonic()
    kwargs = {} if opener is None else {"opener": opener}
    manifest = capture(request, day, output, **kwargs)
    verified = audit(Path(output) / (manifest["sha256"] + ".json"))
    if verified["status"] != "RAW_INTEGRITY_VERIFIED_BODY_UNVERIFIED":
        raise ValueError("unexpected audit status")
    identity = verify_body_identity((Path(output) / (manifest["sha256"] + ".html")).read_bytes(), manifest["request"])
    history_inventory = extract_history_dates((Path(output) / (manifest["sha256"] + ".html")).read_bytes(), manifest["request"])
    return {**verified, "history_inventory": history_inventory, "body_identity": identity, "elapsed_seconds": time.monotonic()-started,
            "prediction_allowed": False, "next_gate": "HISTORY_EXTRACTION"}

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("request")
    p.add_argument("--date")
    p.add_argument("--output", required=True)
    a = p.parse_args()
    print(json.dumps(execute(a.request, a.date, a.output), ensure_ascii=False))
