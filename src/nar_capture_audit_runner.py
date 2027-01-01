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
        matches = list(re.finditer(r"(?<![0-9])([0-9]{2})\.([0-9]{2})\.([0-9]{2})\s*[　 ]*[^\s]*\s*[　 ]*[0-9]+頭", cell))
        for match in matches:
            y, m, d = map(int, match.groups())
            day = date(2000 + y, m, d)
            if day >= cutoff:
                raise ValueError("nonhistorical date in official history cell")
            dates.append(day.isoformat())
    return {"dated_cells": len(dates), "dates": dates,
            "status": "RESEARCH_CELL_INVENTORY_NOT_RUNNER_HISTORY"}



def parse_history_header(cell, day):
    """Only allowlisted historical header fields; no odds or popularity."""
    pattern = r"^\s*([0-9]{1,2}|取消|除外|競走中止|中止|失格|取止)\s+[0-9]{2}\.[0-9]{2}\.[0-9]{2}\s+(良|稍重|重|不良)\s+([0-9]+)頭\s+(Ｊ?[一-龯]+)\s*(?:ナ)?\s*(芝左|芝右|右|左|芝|直)\s*([0-9]+)\s*[ｍm]?\s+([0-9]+)番\s*$"
    match = re.fullmatch(pattern, cell)
    if not match:
        return {"date": day, "status": "UNRESOLVED_HEADER"}
    rank, going, field, venue, direction, distance, number = match.groups()
    field, distance, number = map(int, (field, distance, number))
    if not 1 <= number <= 18 or not (field == 0 if rank == "取止" else 1 <= field <= 18) or distance <= 0:
        raise ValueError("invalid historical header")
    if rank.isascii() and rank.isdigit():
        rank = int(rank)
        if not 1 <= rank <= field:
            raise ValueError("invalid historical finish")
        status = "FINISHED"
    else:
        status, rank = ("中止" if rank == "競走中止" else rank), None
    return {"date": day, "status": status, "finish": rank, "going": going,
            "field_size": field, "venue": venue, "direction": direction,
            "distance_m": distance, "horse_number": number}


def parse_history_timing(cell):
    """Strict allowlist for the official timing row; no market fields."""
    match = re.fullmatch(r"\s*([0-9]{1,2}):([0-5][0-9])\.([0-9])\s+([0-9]+(?:-[0-9]+)*)\s+([0-9]{2}\.[0-9]|非計測)\s*", cell)
    if not match:
        return None
    minute, second, tenth, corners, final = match.groups()
    return {"time_tenths": (int(minute)*60+int(second))*10+int(tenth),
            "corners": [int(x) for x in corners.split("-")],
            "final_3f_tenths": None if final == "非計測" else int(final.replace(".", ""))}


def extract_runner_inventory(raw, target):
    """Research-only grouping; reject ambiguous rows rather than infer identity."""
    class Rows(HTMLParser):
        # Nested statistics tables must not overwrite the outer horse row.
        def __init__(self):
            super().__init__()
            self.rows = []
            self.stack = []
            self.frame = None
            self.frame_remaining = 0
            self.cell_attrs = []
        def handle_starttag(self, tag, attrs):
            if tag == "tr":
                self.stack.append([[], None, []])
            elif tag == "td" and self.stack:
                self.stack[-1][1] = []
                self.stack[-1][2].append(dict(attrs))
            elif tag == "br" and self.stack and self.stack[-1][1] is not None:
                self.stack[-1][1].append(" ")
        def handle_data(self, data):
            if self.stack and self.stack[-1][1] is not None:
                self.stack[-1][1].append(data)
        def handle_endtag(self, tag):
            if not self.stack:
                return
            row, cell, attrs = self.stack[-1]
            if tag == "td" and cell is not None:
                row.append(" ".join(cell).strip())
                self.stack[-1][1] = None
            elif tag == "tr":
                self.stack.pop()
                if not self.stack:
                    # Official column headings reuse runner CSS classes; never treat them as entries.
                    if (len(row) == 7 and row[:2] == ["枠番", "馬番"]
                            and len(attrs) == 7
                            and "courseNum" in attrs[0].get("class", "").split()
                            and "horseNum" in attrs[1].get("class", "").split()
                            and row[0] == "枠番" and row[1] == "馬番"):
                        return
                    if attrs and "courseNum" in attrs[0].get("class", "").split():
                        span = int(attrs[0].get("rowspan", "1"))
                        if span < 5 or span % 5 or self.frame_remaining:
                            raise ValueError("invalid frame rowspan")
                        self.frame = row[0]
                        self.frame_remaining = span // 5 - 1
                    elif attrs and "horseNum" in attrs[0].get("class", "").split():
                        if not self.frame_remaining or len(row) != 10:
                            raise ValueError("horse row without shared frame")
                        row.insert(0, self.frame)
                        self.frame_remaining -= 1
                    if attrs and any("horseNum" in cell.get("class", "").split() for cell in attrs):
                        if len(row) != 11 or not all(re.fullmatch(r"[0-9]{1,2}", x) for x in row[:2]):
                            raise ValueError(f"malformed explicit horse row: columns={len(row)}, first_cells={row[:2]!r}, classes={[a.get('class', '') for a in attrs]!r}")
                    self.rows.append(row)
    from html import escape
    parser = Rows()
    parser.feed(raw.decode("utf-8-sig", errors="strict"))
    if parser.frame_remaining:
        raise ValueError("incomplete shared frame rowspan")
    runners = []
    for row in parser.rows:
        if len(row) != 11 or not all(re.fullmatch(r"[0-9]{1,2}", x) for x in row[:2]):
            continue
        frame, number = map(int, row[:2])
        if not 1 <= frame <= 8 or not 1 <= number <= 18 or not row[2]:
            raise ValueError("invalid runner identity")
        if any(r["number"] == number for r in runners):
            raise ValueError("duplicate runner number")
        dates = []
        missing_slots = []
        unresolved_slots = []
        history_headers = []
        for slot, cell in enumerate(row[6:], 1):
            found = extract_history_dates(("<td>" + escape(cell) + "</td>").encode(), target)["dates"]
            if not found:
                missing_slots.append(slot)
                # Nonempty unparsed cells are not evidence of a short career.
                if cell.strip():
                    unresolved_slots.append(slot)
            else:
                if len(found) != 1:
                    raise ValueError("multiple dates in history slot")
                dates.extend(found)
                header = parse_history_header(cell, found[0])
                header["slot"] = slot
                history_headers.append(header)
        if len(dates) != len(set(dates)):
            raise ValueError("duplicate runner history date")
        runners.append({"number": number, "frame_no": frame, "name": row[2], "dates": dates,
                        "missing_slots": missing_slots, "unresolved_nonempty_slots": unresolved_slots,
                        "blank_slots": [s for s in missing_slots if s not in unresolved_slots],
                        "history_headers": history_headers})
    # Timing rows must be attached by explicit horse-row group and slot.
    # A five-cell row alone is insufficient: other metadata rows share that shape.
    active = None
    for row in parser.rows:
        if len(row) == 11 and all(re.fullmatch(r"[0-9]{1,2}", x) for x in row[:2]):
            active = next((r for r in runners if r["number"] == int(row[1])), None)
            continue
        if active is None or len(row) not in (5, 7, 8):
            continue
        timings = [parse_history_timing(cell) for cell in row[-5:]]
        if not any(timings):
            continue
        headers = {h["slot"]: h for h in active["history_headers"]}
        for slot, timing in enumerate(timings, 1):
            if timing is None:
                continue
            header = headers.get(slot)
            if header is None or header["status"] != "FINISHED":
                raise ValueError("timing without finished history header")
            if "timing" in header:
                raise ValueError("duplicate history timing row")
            if any(not 1 <= c <= header["field_size"] for c in timing["corners"]):
                raise ValueError("invalid historical corner position")
            header["timing"] = timing
    for runner in runners:
        # Unmeasured final section is not proof of a jump race; keep it out of
        # flat ability inputs until discipline is independently established.
        runner["flat_discipline_unverified_slots"] = [
            h["slot"] for h in runner["history_headers"]
            if h["status"] == "FINISHED" and (
                "timing" not in h or h["timing"].get("final_3f_tenths") is None
            )
        ]
        runner["missing_timing_slots"] = [
            h["slot"] for h in runner["history_headers"]
            if h["status"] == "FINISHED" and "timing" not in h
        ]
    # Reject missing numbered rows rather than silently reducing the field.
    if sorted(r["number"] for r in runners) != list(range(1, len(runners) + 1)):
        raise ValueError("noncontiguous official runner numbers")
    all_dates = extract_history_dates(raw, target)["dates"]
    from collections import Counter
    if not runners or Counter(all_dates) != Counter(d for r in runners for d in r["dates"]):
        raise ValueError("unassigned official history cells or missing runner rows")
    return {"runners": runners, "status": "RESEARCH_RUNNER_DATE_INVENTORY",
            "prediction_allowed": False}


def execute(request, day, output, opener=None):
    started = time.monotonic()
    kwargs = {} if opener is None else {"opener": opener}
    manifest = capture(request, day, output, **kwargs)
    verified = audit(Path(output) / (manifest["sha256"] + ".json"))
    if verified["status"] != "RAW_INTEGRITY_VERIFIED_BODY_UNVERIFIED":
        raise ValueError("unexpected audit status")
    import hashlib
    raw = (Path(output) / (manifest["sha256"] + ".html")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["sha256"]:
        raise ValueError("raw card changed after audit")
    identity = verify_body_identity(raw, manifest["request"])
    history_inventory = extract_history_dates(raw, manifest["request"])
    runner_inventory = extract_runner_inventory(raw, manifest["request"])
    report = {**verified, "runner_inventory": runner_inventory, "history_inventory": history_inventory, "body_identity": identity, "elapsed_seconds": time.monotonic()-started,
            "prediction_allowed": False, "next_gate": "HISTORY_EXTRACTION"}
    (Path(output) / (manifest["sha256"] + ".audit.json")).write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("request")
    p.add_argument("--date")
    p.add_argument("--output", required=True)
    a = p.parse_args()
    print(json.dumps(execute(a.request, a.date, a.output), ensure_ascii=False))
