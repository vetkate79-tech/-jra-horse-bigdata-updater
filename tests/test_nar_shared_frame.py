import unittest
from src.nar_capture_audit_runner import extract_runner_inventory

class SharedFrameTest(unittest.TestCase):
    def test_shared_frame(self):
        def row(cells):
            return "<tr>" + "".join(cells) + "</tr>"
        def td(s):
            return "<td>" + s + "</td>"
        def horse(n, first):
            prefix = ['<td class="courseNum" rowspan="10">6</td>'] if first else []
            return row(prefix + ['<td class="horseNum" rowspan="5">'+str(n)+'</td>'] +
                list(map(td, ["Horse"+str(n), "J", "", "", "1 26.12.01 良 12頭 浦和 左1400 1番", "", "", "", ""]))) + row(list(map(td, ["a","b","1:32.2 1-1-1-1 39.1","","","",""])))
        heading = row(['<td class="courseNum" rowspan="1">枠番</td>', '<td class="horseNum" rowspan="1">馬番</td>'] + list(map(td, ["馬名", "騎手", "オッズ", "成績", "過去走"])))
        raw = ("<table>"+heading+horse(1, True)+horse(2, False)+"</table>").encode()
        result = extract_runner_inventory(raw, {"date":"2026-12-25"})
        self.assertEqual([r["number"] for r in result["runners"]], [1,2])
        self.assertEqual([r["frame_no"] for r in result["runners"]], [6,6])
        self.assertTrue(all(r["history_headers"][0]["timing"]["time_tenths"] == 922 for r in result["runners"]))
        self.assertFalse(result["prediction_allowed"])

    def test_truncated_shared_frame(self):
        raw = b'<table><tr><td class="courseNum" rowspan="10">6</td><td class="horseNum" rowspan="5">6</td><td>Horse6</td><td>J</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr></table>'
        with self.assertRaisesRegex(ValueError, "incomplete shared frame rowspan"):
            extract_runner_inventory(raw, {"date": "2026-12-25"})

    def test_malformed_explicit_horse_without_history(self):
        raw = b'<table><tr><td class="courseNum" rowspan="5">1</td><td class="horseNum" rowspan="5">1</td><td>Horse1</td></tr></table>'
        with self.assertRaisesRegex(ValueError, "malformed explicit horse row"):
            extract_runner_inventory(raw, {"date": "2026-12-25"})

    def test_official_heading_does_not_mask_malformed_runner(self):
        heading = '<tr><td class="courseNum" rowspan="1">枠番</td><td class="horseNum" rowspan="1">馬番</td>' + "<td></td>" * 5 + "</tr>"
        malformed = '<tr><td class="courseNum" rowspan="5">1</td><td class="horseNum" rowspan="5">1</td><td>Horse1</td></tr>'
        with self.assertRaisesRegex(ValueError, "malformed explicit horse row"):
            extract_runner_inventory(("<table>" + heading + malformed + "</table>").encode(), {"date": "2026-12-25"})

    def test_official_heading_spanning_two_rows(self):
        heading = '<tr><td class="courseNum" rowspan="2">枠番</td><td class="horseNum" rowspan="2">馬番</td><td></td><td></td><td class="odds_weight"></td><td class="result rBorder"></td><td></td></tr>'
        malformed = '<tr><td class="courseNum" rowspan="5">1</td><td class="horseNum" rowspan="5">1</td><td>Horse1</td></tr>'
        with self.assertRaisesRegex(ValueError, "malformed explicit horse row: columns=3"):
            extract_runner_inventory(("<table>" + heading + malformed + "</table>").encode(), {"date": "2026-12-25"})

    def test_missing_numbered_runner(self):
        def horse(n):
            return '<tr><td class="courseNum" rowspan="5">1</td><td class="horseNum" rowspan="5">'+str(n)+'</td><td>Horse</td>' + '<td></td>'*8 + '</tr>'
        raw = ('<table>'+horse(1)+horse(3)+'</table>').encode()
        with self.assertRaisesRegex(ValueError, "noncontiguous official runner numbers"):
            extract_runner_inventory(raw, {"date":"2026-12-25"})

    def test_finished_without_timing_is_unverified(self):
        raw = ('<table><tr><td class="courseNum" rowspan="5">1</td><td class="horseNum" rowspan="5">1</td><td>Horse</td>' + '<td></td>'*3 + '<td>1 26.12.01 良 12頭 浦和 左1400 1番</td>' + '<td></td>'*4 + '</tr></table>').encode()
        runner = extract_runner_inventory(raw, {"date":"2026-12-25"})["runners"][0]
        self.assertEqual(runner["missing_timing_slots"], [1])
        self.assertEqual(runner["flat_discipline_unverified_slots"], [1])
