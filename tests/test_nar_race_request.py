import sys
import unittest
from pathlib import Path
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nar_race_request import resolve, TRACKS

class RaceRequestTests(unittest.TestCase):
    def test_all_tracks_multiple_dates(self):
        for day in ("2026-11-21", "2026-11-26"):
            for track, code in TRACKS.items():
                for number in range(1,13):
                    with self.subTest(day=day, track=track, number=number):
                        r = resolve(f"{track}{number}R", day)
                        q = parse_qs(urlparse(r["card_url"]).query)
                        self.assertEqual(q["k_babaCode"], [str(code)])
                        self.assertEqual(q["k_raceNo"], [str(number)])
                        self.assertEqual(q["k_raceDate"], [day.replace("-", "/")])
                        self.assertEqual(r["status"], "UNVERIFIED_REQUEST")
                        self.assertEqual(r["model"], "banei" if track=="帯広" else "nar_flat")
    def test_invalid(self):
        for request in ("東京11R", "大井0R", "大井13R", "大井", "大井11R余分"):
            with self.assertRaises(ValueError):
                resolve(request, "2026-11-26")
        with self.assertRaises(ValueError):
            resolve("大井11R", "2026-02-30")


class OfficialBodyIdentityTests(unittest.TestCase):
    def setUp(self):
        from nar_capture_audit_runner import verify_body_identity
        self.verify = verify_body_identity
        self.target = resolve("佐賀4R", "2026-12-12")
        self.heading = "2026年12月12日（土）　佐　賀　第４競走　16:25発走"

    def test_matching_heading(self):
        raw = ("<h4>" + self.heading + "</h4>").encode()
        self.assertEqual(self.verify(raw, self.target)["race_no"], 4)

    def test_wrong_identity(self):
        for heading in (self.heading.replace("第４", "第５"),
                        self.heading.replace("佐　賀", "高　知"),
                        self.heading.replace("12日", "13日")):
            with self.subTest(heading=heading), self.assertRaises(ValueError):
                self.verify(("<h4>" + heading + "</h4>").encode(), self.target)

    def test_non_heading_and_conflict(self):
        for html in ("<p>" + self.heading + "</p>",
                     "<h4>" + self.heading + "</h4><h4>" + self.heading.replace("第４", "第５") + "</h4>"):
            with self.assertRaises(ValueError):
                self.verify(html.encode(), self.target)

class OfficialHistoryInventoryTests(unittest.TestCase):
    def test_inventory(self):
        from nar_capture_audit_runner import extract_history_dates
        raw = "<td>9 26.12.07　稍重　9頭</td><td>8 26.11.22　重　10頭</td>".encode()
        result = extract_history_dates(raw, {"date": "2026-12-21"})
        self.assertEqual(result["dates"], ["2026-12-07", "2026-11-22"])

    def test_reject_nonhistorical_or_invalid(self):
        from nar_capture_audit_runner import extract_history_dates
        for day in ("26.12.21", "26.12.22", "26.02.30"):
            with self.subTest(day=day), self.assertRaises(ValueError):
                extract_history_dates(f"<td>9 {day}　重　9頭</td>".encode(), {"date": "2026-12-21"})


class RunnerInventoryTests(unittest.TestCase):
    def setUp(self):
        from nar_capture_audit_runner import extract_runner_inventory
        self.parse = extract_runner_inventory
        self.target = {"date": "2026-09-21"}

    def row(self, number, dates):
        cells = ["1", str(number), "Horse" + str(number), "jockey", "odds", "stats"]
        cells += ["6 " + d + " 重 10頭" if d else "" for d in dates]
        return "<tr>" + "".join("<td>" + c + "</td>" for c in cells) + "</tr>"

    def test_distinct_runner_four_and_five(self):
        a = ["26.09.06", "26.08.16", "26.07.20", "26.06.27", "26.06.07"]
        b = a[:4] + [""]
        result = self.parse((self.row(1, a) + self.row(2, b)).encode(), self.target)
        self.assertEqual([len(r["dates"]) for r in result["runners"]], [5, 4])
        self.assertEqual(result["runners"][1]["missing_slots"], [5])
        self.assertFalse(result["prediction_allowed"])

    def test_blank_and_unparsed_slots_are_distinct(self):
        html = self.row(1, ["26.09.06", "", "", "", ""]).replace(
            "<td></td>", "<td>unrecognized history</td>", 1)
        runner = self.parse(html.encode(), self.target)["runners"][0]
        self.assertEqual(runner["missing_slots"], [2, 3, 4, 5])
        self.assertEqual(runner["unresolved_nonempty_slots"], [2])
        self.assertEqual(runner["blank_slots"], [3, 4, 5])

    def test_duplicate_runner_and_date(self):
        a = ["26.09.06", "", "", "", ""]
        for html in (self.row(1, a) * 2, self.row(1, [a[0], a[0], "", "", ""])):
            with self.subTest(html=html), self.assertRaises(ValueError):
                self.parse(html.encode(), self.target)

    def test_nested_statistics_table_preserves_runner(self):
        dates = ["26.09.06", "26.08.16", "26.07.20", "26.06.06", ""]
        html = self.row(1, dates).replace(
            "<td>stats</td>",
            '<td rowspan="5"><table><tr><td>全</td><td>0-</td></tr>'
            '<tr><td>距</td><td>3</td></tr></table></td>')
        result = self.parse(html.encode(), self.target)
        self.assertEqual(result["runners"][0]["number"], 1)
        self.assertEqual(len(result["runners"][0]["dates"]), 4)
        self.assertEqual(result["runners"][0]["missing_slots"], [5])
        self.assertFalse(result["prediction_allowed"])

    def test_timing_stays_with_runner_and_slot(self):
        def group(number, timing):
            row = self.row(number, ["26.09.06", "", "", "", ""]).replace(
                "6 26.09.06 重 10頭", "6 26.09.06 重 10頭 佐賀 右1300 8番")
            return row + "<tr><td>" + timing + "</td>" + "<td></td>" * 4 + "</tr>"
        a = group(1, "1:28.1 3-5-6-4 41.5")
        b = group(2, "1:29.2 1-2 42.0")
        result = self.parse((a + b).encode(), self.target)
        self.assertEqual([r["history_headers"][0]["timing"]["time_tenths"]
                          for r in result["runners"]], [881, 892])
        self.assertEqual(result["runners"][0]["missing_timing_slots"], [])
        self.assertFalse(result["prediction_allowed"])
        with self.assertRaises(ValueError):
            self.parse(group(1, "1:28.1 11-2 41.5").encode(), self.target)

    def test_unmeasured_section_flags_discipline_without_inference(self):
        row = self.row(1, ["26.09.06", "", "", "", ""]).replace(
            "6 26.09.06 重 10頭", "6 26.09.06 重 10頭 Ｊ中京 左3000 8番")
        raw = row + "<tr><td>3:20.7 7-7-9-9 非計測</td>" + "<td></td>" * 4 + "</tr>"
        result = self.parse(raw.encode(), self.target)
        runner = result["runners"][0]
        self.assertEqual(runner["flat_discipline_unverified_slots"], [1])
        self.assertEqual(runner["missing_timing_slots"], [])
        self.assertFalse(result["prediction_allowed"])

    def test_timing_with_metadata_columns(self):
        for prefix in ("<td>dam</td><td>owner</td>",
                       "<td>dam</td><td>owner</td><td></td>"):
            row = self.row(1, ["26.09.06", "", "", "", ""]).replace(
                "6 26.09.06 重 10頭", "6 26.09.06 重 10頭 佐賀 右1300 2番")
            html = row + "<tr>" + prefix + "<td>1:28.1 3-5-6-4 41.5</td>" + "<td></td>" * 4 + "</tr>"
            result = self.parse(html.encode(), self.target)
            self.assertEqual(result["runners"][0]["history_headers"][0]["timing"]["time_tenths"], 881)
            self.assertFalse(result["prediction_allowed"])

    def test_multiple_dates_inside_one_slot_rejected(self):
        for second in ("26.08.16", "26.09.06", "26.09.21", "26.02.30"):
            html = self.row(1, ["26.09.06", "", "", "", ""]).replace(
                "6 26.09.06 重 10頭", "6 26.09.06 重 10頭 8 " + second + " 良 9頭")
            with self.subTest(second=second), self.assertRaises(ValueError):
                self.parse(html.encode(), self.target)

    def test_unassigned_history(self):
        html = self.row(1, ["26.09.06", "", "", "", ""]) + "<td>6 26.08.16 重 10頭</td>"
        with self.assertRaises(ValueError):
            self.parse(html.encode(), self.target)


    def test_jra_history_headers_from_urawa_card(self):
        from nar_capture_audit_runner import parse_history_header
        for cell, venue, direction in (
            ("14 26.07.05 不良 14頭 Ｊ小倉 右1000 3番", "Ｊ小倉", "右"),
            ("9 26.08.02 良 18頭 Ｊ新潟 芝左1800 13番", "Ｊ新潟", "芝左"),
        ):
            with self.subTest(cell=cell):
                h = parse_history_header(cell, "2026-07-05")
                self.assertEqual((h["status"], h["venue"], h["direction"]),
                                 ("FINISHED", venue, direction))

    def test_explicit_historical_abandonment_is_not_finish(self):
        from nar_capture_audit_runner import parse_history_header
        for label in ("中止", "競走中止"):
            h = parse_history_header(label + " 25.08.23 稍重 16頭 Ｊ札幌 芝右2000 3番", "2025-08-23")
            self.assertEqual(h["status"], "中止")
            self.assertIsNone(h["finish"])
            self.assertNotIn("timing", h)

    def test_official_cancelled_race_zero_field(self):
        from nar_capture_audit_runner import parse_history_header
        # Sonoda 2026-12-11 race 1, runner 2, slot 4 (retrospective).
        h = parse_history_header("取止 26.06.26 不良 0頭 園田 右1400 12番", "2026-06-26")
        self.assertEqual((h["status"], h["field_size"], h["finish"]), ("取止", 0, None))
        self.assertNotIn("timing", h)
        for cell in ("1 26.06.26 不良 0頭 園田 右1400 12番",
                     "取止 26.06.26 不良 10頭 園田 右1400 12番"):
            with self.assertRaises(ValueError):
                parse_history_header(cell, "2026-06-26")

    def test_history_header_allowlist(self):
        from nar_capture_audit_runner import parse_history_header
        day = "2026-09-06"
        result = parse_history_header("9 26.09.06 重 10頭 佐賀 右1300 8番", day)
        self.assertEqual((result["finish"], result["distance_m"], result["status"]), (9, 1300, "FINISHED"))
        self.assertEqual(parse_history_header("取消 26.09.06 重 10頭 佐賀 右1300 8番", day)["status"], "取消")
        self.assertEqual(parse_history_header("9 26.09.06 重 10頭", day)["status"], "UNRESOLVED_HEADER")
        self.assertEqual(parse_history_header("9 26.09.06 重 10頭 佐賀 右1300 8番 2人気", day)["status"], "UNRESOLVED_HEADER")
        with self.assertRaises(ValueError):
            parse_history_header("11 26.09.06 重 10頭 佐賀 右1300 8番", day)


class HistoryTimingTests(unittest.TestCase):
    def test_explicit_unmeasured_final_section(self):
        from nar_capture_audit_runner import parse_history_timing
        self.assertEqual(parse_history_timing("3:21.4 3-5-6-4 非計測"),
                         {"time_tenths": 2014, "corners": [3,5,6,4], "final_3f_tenths": None})
        self.assertIsNone(parse_history_timing("3:21.4 3-5-6-4 非計測 2人気"))
        self.assertIsNone(parse_history_timing("3:21.4 3-5-6-4"))

    def test_timing_allowlist(self):
        from nar_capture_audit_runner import parse_history_timing
        self.assertEqual(parse_history_timing("1:28.1　3-5-6-4　41.5"),
                         {"time_tenths": 881, "corners": [3,5,6,4], "final_3f_tenths": 415})
        self.assertEqual(parse_history_timing("0:56.3 1-1 38.6")["time_tenths"], 563)
        for cell in ("1:60.1 1-1 38.6", "1:28.1 3-5-6-4 41.5 2人気", "", "取消"):
            self.assertIsNone(parse_history_timing(cell))



class AuditEvidenceTests(unittest.TestCase):
    def test_persisted_report_is_research_only(self):
        import json
        import tempfile
        from unittest.mock import patch
        from nar_capture_audit_runner import execute
        target = resolve("佐賀4R", "2026-12-12")
        raw = ("<h4>2026年12月12日（土）佐賀第4競走</h4>" +
               RunnerInventoryTests().row(1, ["26.09.06", "", "", "", ""])).encode()
        import hashlib
        digest = hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, digest + ".html").write_bytes(raw)
            with patch("nar_capture_audit_runner.capture", return_value={"sha256": digest, "request": target}), patch("nar_capture_audit_runner.audit", return_value={"status": "RAW_INTEGRITY_VERIFIED_BODY_UNVERIFIED"}):
                report = execute("佐賀4R", "2026-12-12", directory)
            saved = json.loads(Path(directory, digest + ".audit.json").read_text(encoding="utf-8"))
            self.assertEqual(saved, report)
            self.assertFalse(saved["prediction_allowed"])
            self.assertFalse(saved["runner_inventory"]["prediction_allowed"])
            Path(directory, digest + ".html").write_bytes(raw + b"tampered")
            with patch("nar_capture_audit_runner.capture", return_value={"sha256": digest, "request": target}), patch("nar_capture_audit_runner.audit", return_value={"status": "RAW_INTEGRITY_VERIFIED_BODY_UNVERIFIED"}):
                with self.assertRaisesRegex(ValueError, "changed after audit"):
                    execute("佐賀4R", "2026-12-12", directory)



class OfficialCaptureRedirectTests(unittest.TestCase):
    def test_redirect_to_other_race_is_rejected_before_storage(self):
        import tempfile
        from unittest.mock import MagicMock
        from nar_capture_official_card import capture
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = 200
        response.geturl.return_value = resolve("佐賀5R", "2026-12-12")["card_url"]
        response.headers.get_content_type.return_value = "text/html"
        response.read.return_value = b"<html>wrong race</html>"
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "redirect identity mismatch"):
                capture("佐賀4R", "2026-12-12", directory, opener=lambda *a, **kw: response)
            self.assertEqual(list(Path(directory).iterdir()), [])
            response.read.assert_not_called()

    def test_blank_duplicate_redirect_parameter_rejected(self):
        import tempfile
        from unittest.mock import MagicMock
        from nar_capture_official_card import capture
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = 200
        response.geturl.return_value = resolve("佐賀4R", "2026-12-12")["card_url"] + "&k_raceNo="
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "redirect identity mismatch"):
                capture("佐賀4R", "2026-12-12", directory, opener=lambda *a, **kw: response)
            self.assertEqual(list(Path(directory).iterdir()), [])
            response.read.assert_not_called()

class AuditRedirectTests(unittest.TestCase):
    def test_manifest_blank_duplicate_rejected(self):
        import tempfile
        import json
        import hashlib
        from nar_audit_capture import audit
        target = resolve("佐賀4R", "2026-12-12")
        raw = b"<html>card</html>"
        digest = hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, digest + ".json")
            path.with_suffix(".html").write_bytes(raw)
            manifest = {"status": "RAW_CAPTURE_UNVERIFIED", "request": target,
                        "final_url": target["card_url"], "sha256": digest,
                        "bytes": len(raw), "captured_at": "2026-12-12T01:00:00+00:00"}
            path.write_text(json.dumps(manifest), encoding="utf-8")
            self.assertEqual(audit(path)["sha256"], digest)
            manifest["final_url"] += "&k_raceNo="
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "redirect identity mismatch"):
                audit(path)


if __name__ == "__main__":
    unittest.main()
