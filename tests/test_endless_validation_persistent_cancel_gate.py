"""Synthetic only. Local equivalent assertions: 7 passed, 2026-12-21 JST.
Source commit cd4d7e505dff8cae180bd1f1c41d82ccf49d7a06.
Formal races: 0; CI pending; runner integration pending.
Next: integrate pre-race gate and durable seal; verify CI artifacts.
"""
import unittest
import tempfile
from pathlib import Path
from src.pdca_cancel_gate import refresh

class PersistentCancelGate(unittest.TestCase):
    def test_persistence_isolation_and_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'state.db'
            t = '2026-12-20T09:00:00+09:00'
            rows = [dict(horse_number=n,frame_number=(n+1)//2,cancelled=n==2) for n in range(1,17)]
            self.assertTrue(refresh(p,'synthetic-a',rows,16,t)[1]['cancelled'])
            fresh = [dict(r,cancelled=False) for r in rows]
            self.assertTrue(refresh(p,'synthetic-a',fresh,16,t)[1]['cancelled'])
            self.assertFalse(refresh(p,'synthetic-b',fresh,16,t)[1]['cancelled'])
            for bad in [fresh[:-1],fresh[:-1]+[fresh[0]], [dict(fresh[0],frame_number=2)]+fresh[1:]]:
                with self.assertRaises(ValueError):
                    refresh(p,'synthetic-a',bad,16,t)
            self.assertTrue(refresh(p,'synthetic-a',fresh,16,t)[1]['cancelled'])
