"""Diagnostic-only persistent cancellation gate; no formal race credit."""
import sqlite3
from datetime import datetime

def refresh(db, race_id, entries, expected_count, captured_at):
    if not isinstance(race_id, str) or not race_id.strip():
        raise ValueError('race identity')
    stamp = datetime.fromisoformat(captured_at)
    if stamp.utcoffset() is None:
        raise ValueError('timezone required')
    if type(expected_count) is not int or not 1 <= expected_count <= 18:
        raise ValueError('field size')
    if len(entries) != expected_count:
        raise ValueError('incomplete field')
    rows = {}
    for e in entries:
        n, f, c = e['horse_number'], e['frame_number'], e['cancelled']
        if type(n) is not int or type(f) is not int or not 1 <= f <= 8 or type(c) is not bool or n in rows:
            raise ValueError('invalid identity')
        rows[n] = (f, c)
    if set(rows) != set(range(1, expected_count+1)):
        raise ValueError('missing number')
    with sqlite3.connect(db, isolation_level=None) as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS cancellations (race TEXT, horse INTEGER, frame INTEGER, cancelled INTEGER, PRIMARY KEY(race,horse))')
        conn.execute('BEGIN IMMEDIATE')
        old = {n:(f,bool(c)) for n,f,c in conn.execute('SELECT horse,frame,cancelled FROM cancellations WHERE race=?',(race_id,))}
        if old and (old.keys()!=rows.keys() or any(old[n][0]!=rows[n][0] for n in rows)):
            raise ValueError('identity changed')
        merged = [(n,f,c or old.get(n,(f,False))[1]) for n,(f,c) in sorted(rows.items())]
        if all(c for _, _, c in merged):
            raise ValueError('no active runners')
        conn.executemany('INSERT INTO cancellations VALUES (?,?,?,?) ON CONFLICT(race,horse) DO UPDATE SET cancelled=excluded.cancelled', [(race_id,n,f,int(c)) for n,f,c in merged])
        conn.commit()
    return [{'horse_number':n,'frame_number':f,'cancelled':c} for n,f,c in merged]
