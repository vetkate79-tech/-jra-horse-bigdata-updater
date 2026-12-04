import unittest
from unittest.mock import patch
from src import official_meeting_discovery as d

class DiscoveryTest(unittest.TestCase):
    def test_alternate_source(self):
        links=[f"pw01dde010620260501{n:02d}20261206/AA" for n in range(1,13)]
        with patch.object(d,"fetch",side_effect=[OSError("primary")," ".join(links)," ".join(links)]):
            self.assertEqual(d.official_tracks("2026-12-06"),{"中山"})
    def test_empty(self):
        with patch.object(d,"fetch",return_value=""):
            with self.assertRaises(ValueError):d.official_tracks("2026-12-06")
    def test_partial(self):
        link="pw01dde0106202605010120261206/AA"
        with patch.object(d,"fetch",return_value=link):
            with self.assertRaises(ValueError):d.official_tracks("2026-12-06")
