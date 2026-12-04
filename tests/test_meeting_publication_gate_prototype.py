import unittest

def gate(meeting, expected, sealed, state, fresh=True):
    if not fresh or meeting not in (True, False): raise ValueError('unknown or stale')
    if not meeting:
        if expected or sealed: raise ValueError('calendar conflict')
        if state not in ('SEALED','NO_UPCOMING_RACES'): raise ValueError('unresolved')
        return False
    if state != 'SEALED' or not expected or len(sealed)!=len(set(sealed)) or set(expected)!=set(sealed): raise ValueError('incomplete')
    return True

class GateTest(unittest.TestCase):
    def test_future_only(self): self.assertFalse(gate(False, [], [], 'SEALED'))
    def test_no_meeting(self): self.assertFalse(gate(False, [], [], 'NO_UPCOMING_RACES'))
    def test_complete(self): self.assertTrue(gate(True, ['a','b'], ['b','a'], 'SEALED'))
    def test_missing(self):
        with self.assertRaises(ValueError): gate(True,['a','b'],['a'],'SEALED')
    def test_unknown(self):
        with self.assertRaises(ValueError): gate(None,[],[],'SEALED')
    def test_duplicate(self):
        with self.assertRaises(ValueError): gate(True,['a'],['a','a'],'SEALED')
    def test_stale(self):
        with self.assertRaises(ValueError): gate(True,['a'],['a'],'SEALED',False)
    def test_conflict(self):
        with self.assertRaises(ValueError): gate(False,['a'],[],'SEALED')
if __name__=='__main__': unittest.main(verbosity=2)
