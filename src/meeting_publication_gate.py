"""Fail closed on unknown meeting coverage; never infer a holiday from missing cards."""
def decide(today, status, weekly, payload):
    if status.get("today_jst") != today:
        raise ValueError("stale seal")
    def key(r):
        track, no = r.get("track"), int(r.get("race_no") or 0)
        if not track or not 1 <= no <= 12:
            raise ValueError("invalid race identity")
        return track, no
    expected = {key(x["race"]) for x in weekly.get("runners", []) if x.get("race", {}).get("date") == today}
    actual = [key(r) for r in payload.get("races", []) if r.get("date") == today]
    if status.get("status") == "SEALED" and expected and len(actual) == len(set(actual)) and set(actual) == expected:
        return True
    raise ValueError("current meeting unverified; independent official calendar evidence required")
