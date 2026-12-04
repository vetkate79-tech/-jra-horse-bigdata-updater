"""Single publication eligibility gate; probability validation remains in publisher."""
def decide(today, status, weekly, payload, official_tracks):
    if status.get("today_jst") != today:
        raise ValueError("stale seal")
    if official_tracks is None:
        raise ValueError("independent official coverage required")
    def key(r):
        track, no = r.get("track"), int(r.get("race_no") or 0)
        if not track or not 1 <= no <= 12:
            raise ValueError("invalid race identity")
        return track, no
    official = {(track, no) for track in official_tracks for no in range(1, 13)}
    expected = {key(x["race"]) for x in weekly.get("runners", []) if x.get("race", {}).get("date") == today}
    actual = [key(r) for r in payload.get("races", []) if r.get("date") == today]
    if expected != official or set(actual) != official or len(actual) != len(set(actual)):
        raise ValueError("official calendar/card/seal coverage mismatch")
    state = status.get("status")
    if not official and state in ("SEALED", "NO_UPCOMING_RACES"):
        return False
    if official and state == "SEALED":
        return True
    raise ValueError("unresolved seal state")
