"""Fail closed on unknown meeting coverage; never infer a holiday from missing cards."""
def decide(today, status, weekly, payload, official_tracks=None):
    if status.get("today_jst") != today:
        raise ValueError("stale seal")
    def key(r):
        track, no = r.get("track"), int(r.get("race_no") or 0)
        if not track or not 1 <= no <= 12:
            raise ValueError("invalid race identity")
        return track, no
    expected = {key(x["race"]) for x in weekly.get("runners", []) if x.get("race", {}).get("date") == today}
    actual = [key(r) for r in payload.get("races", []) if r.get("date") == today]
    if official_tracks is None:
        raise ValueError("independent official coverage required")
    if official_tracks is not None:
        official = {(track, no) for track in official_tracks for no in range(1, 13)}
        if expected != official or set(actual) != official:
            raise ValueError("official calendar/card coverage mismatch")
        if not official and status.get("status") in ("SEALED", "NO_UPCOMING_RACES"):
            return False
    if status.get("status") == "SEALED" and expected and len(actual) == len(set(actual)) and set(actual) == expected:
        return True
    raise ValueError("current meeting unverified; independent official calendar evidence required")
