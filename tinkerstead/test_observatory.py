"""The Observatory: forecasts lock before the data can exist, cannot be edited afterwards, and are scored as published.

The public files are replaced by made-up ones, so nothing here touches the internet.
"""
import json
from datetime import date, timedelta

import pytest

from app import db, observatory as obs, visit
from app.config import ROOT
from tests.test_launch import client, hosted_like  # noqa: F401  (hosted_like is a fixture)

TODAY = date(2026, 12, 1)


def kp_month(last: date, days: int = 30) -> str:
    lines = [":Product: Daily Geomagnetic Data", "#  Date   A  K-indices"]
    for back in range(days, -1, -1):
        d = last - timedelta(days=back)
        top = 2.0 + (d.toordinal() % 4)  # 2, 3, 4 or 5
        lines.append(f"{d.year} {d.month:02d} {d.day:02d}    3  1 1 1 1 1 1 1 1     3  1 1 1 1 1 1 1 1     4   1.00  1.00  {top:.2f}  1.00  1.00  1.00  1.00  1.00")
    # today so far: two readings missing, so it is not a day yet
    lines.append("2026 12 01   -1  1-1-1-1-1-1-1-1    -1  0-1-1-1-1-1-1-1     2   1.00  9.00 -1.00 -1.00 -1.00 -1.00 -1.00 -1.00")
    return "\n".join(lines)


def kp_rows(day: date, values, flag=None):
    return [{"time_tag": f"{day.isoformat()}T{3 * i:02d}:00:00", **({"kp": v, "observed": flag} if flag else {"Kp": v})} for i, v in enumerate(values)]


def ice_value(d: date) -> float:
    return 9.0 + (d - date(d.year, 10, 1)).days * 0.04  # grows by 0.04 a day in this made-up autumn


def ice_file(last: date) -> str:
    lines = ["Year, Month, Day,     Extent,    Missing, Source Data", "YYYY,    MM,  DD, 10^6 sq km, 10^6 sq km, notes"]
    for year in range(2014, last.year + 1):
        d = date(year, 10, 1)
        while d <= min(last, date(year, 12, 31)):
            lines.append(f"{d.year},    {d.month:02d},  {d.day:02d},      {ice_value(d):.3f},      0.000,\"['a', 'b']\"")
            d += timedelta(days=1)
    return "\n".join(lines)


def co2_file(last: date) -> str:
    lines = ["# comment", "year,month,day,decimal,average,ndays,1 year ago,10 years ago,increase since 1800"]
    d = date(2014, 1, 5)
    while d <= last:
        value = 400 + (d - date(2014, 1, 5)).days / 365 * 2.4
        lines.append(f"{d.year},{d.month},{d.day},0,{value:.2f},7,0,0,0")
        d += timedelta(days=7)
    lines.append("2026,12,6,0,-999.99,0,0,0,0")
    return "\n".join(lines)


class World:
    """The sources as they stand on one day; tests move it forward."""

    def __init__(self):
        self.today, self.down, self.calls = TODAY, set(), 0
        self.ice_last, self.co2_last, self.kp_last = date(2026, 11, 29), date(2026, 11, 22), date(2026, 11, 30)

    def get(self, url, timeout=20):
        self.calls += 1
        if any(part in url for part in self.down):
            raise OSError("down")
        if url == obs.KP_MONTH:
            return kp_month(self.kp_last).replace("2026 12 01   -1", "# ") if self.kp_last >= TODAY else kp_month(self.kp_last)
        if url == obs.KP_NOW:
            return json.dumps(kp_rows(self.kp_last, [1, 1, 1, 1, 1, 1, 1, 3.33]) + kp_rows(self.kp_last + timedelta(days=1), [8, 8]))
        if url == obs.KP_FORECAST:
            ahead = self.today + timedelta(days=1)
            return json.dumps(kp_rows(ahead, [1, 2, 4.67, 2, 1, 1, 1, 1], "predicted") + kp_rows(ahead + timedelta(days=1), [3], "predicted"))
        if url == obs.ICE:
            return ice_file(self.ice_last)
        if url == obs.CO2:
            return co2_file(self.co2_last)
        quake = {"properties": {"mag": 6.1, "place": "somewhere", "time": 1_796_000_000_000, "type": "earthquake", "url": "javascript:alert(1)"}}
        return json.dumps({"features": [quake]})


@pytest.fixture(autouse=True)
def world(monkeypatch):
    w = World()
    obs.forget_memory()
    monkeypatch.setattr(obs, "_get", w.get)
    monkeypatch.setattr(obs, "_today", lambda: w.today)
    yield w
    obs.forget_memory()


def lock(c, station="kp", target="2026-12-02", lo=2, hi=4):
    return c.post("/api/public/observatory/lock", json={"station": station, "target": target, "lo": lo, "hi": hi})


def later(world, monkeypatch, today):
    """Move to another day: the copies held are older than their keeping time."""
    world.today = today
    obs.forget_memory()
    with db.connect() as c:
        c.execute("UPDATE obs_cache SET fetched = 1 WHERE name <> 'signing'")


def test_only_complete_days_and_real_values_are_read():
    days = obs.kp_days(json.dumps(kp_rows(date(2026, 11, 30), [1] * 7 + [3.33]) + kp_rows(TODAY, [8, 8])), kp_month(date(2026, 11, 30)))
    assert days["2026-11-30"] == 3.33 and "2026-12-01" not in days, "a day half gone has no highest value yet"
    assert obs.kp_forecast(json.dumps(kp_rows(TODAY, [5] * 8, "predicted") + kp_rows(date(2026, 12, 2), [4], "predicted"))) == {"2026-12-01": 5.0}
    ice = obs.ice_days(ice_file(date(2026, 11, 29)), 2015)
    assert min(ice).startswith("2015") and ice["2026-11-29"] == pytest.approx(ice_value(date(2026, 11, 29)), abs=1e-3)
    assert "2026-12-06" not in obs.co2_weeks(co2_file(date(2026, 11, 22)), 2015), "-999.99 means no measurement"


def test_every_round_closes_before_its_data_can_exist():
    for offset in range(14):
        today = TODAY + timedelta(days=offset)
        assert obs.round_for("kp", today) == today + timedelta(days=1)
        for station in ("ice", "co2"):
            target = obs.round_for(station, today)
            assert target.weekday() == 6 and 7 <= (target - today).days <= 13
            assert today < obs.closes_for(station, target).date() < target


def test_the_baselines_are_what_they_say():
    values = obs.ice_days(ice_file(date(2026, 11, 29)), 2015)
    made = obs.baselines("ice", {"values": values}, date(2026, 12, 13))
    latest = values["2026-11-29"]
    point, lo, hi = made["persist"]
    assert point == pytest.approx(latest, abs=1e-3) and lo + hi == pytest.approx(2 * latest, abs=2e-3), "no change: centred on the latest value"
    assert made["season"][0] == pytest.approx(latest + 14 * 0.04, abs=1e-2), "usual change over the same two weeks"
    kp = obs.baselines("kp", {"values": obs.kp_days("[]", kp_month(date(2026, 11, 30))), "forecast": {"2026-12-02": 4.67}}, date(2026, 12, 2))
    assert kp["noaa"][0] == 4.67 and 0 <= kp["noaa"][1] <= kp["noaa"][2] <= 9
    assert obs.baselines("kp", {"values": {"2026-11-30": 2.0}}, date(2026, 12, 2)) == {}, "too little history: no baseline, not a made-up one"


def test_the_score_punishes_a_confident_miss_more_than_an_honest_wide_range():
    assert obs.interval_score(2, 4, 3) == 2
    assert obs.interval_score(2.9, 3.1, 5) == pytest.approx(19.2)
    assert obs.interval_score(1, 7, 5) == 6
    assert obs.interval_score(4, 5, 3) == 11


def test_a_stranger_locks_a_range_and_sees_the_simple_guesses():
    c = client()
    page = c.get("/api/public/observatory").json()
    kp = next(s for s in page["stations"] if s["id"] == "kp")
    assert kp["round"]["target"] == "2026-12-02" and kp["latest"] == {"date": "2026-11-30", "value": 3.33} and not kp["stale"]
    assert page["quakes"]["largest"][0]["url"] == "", "only the survey's own addresses become links"
    r = lock(c)
    assert r.status_code == 201, r.text
    got = r.json()["result"]
    assert got["status"] == "waiting" and set(got["baselines"]) == {"persist", "noaa"} and got["crowd"] == {"n": 1}
    assert db.counted(7)["obs_locked"] == 1
    checked = c.post("/api/public/observatory/check", json={"receipts": [r.json()["receipt"]]}).json()["results"]
    assert checked[0]["status"] == "waiting" and checked[0]["lo"] == 2


def test_everyones_middle_range_shows_only_once_five_have_locked_and_holds_no_one():
    for lo in (1, 2, 3, 4):
        assert lock(client(), lo=lo, hi=lo + 2).json()["result"]["crowd"] == {"n": lo}
    assert lock(client(), lo=9, hi=9).json()["result"]["crowd"] == {"n": 5, "lo": 3.0, "hi": 5.0}
    with db.connect() as c:
        row = c.one("SELECT * FROM obs_calls LIMIT 1")
    assert len(row) == 5, "station, day, low, high and the time: nothing about who"


def test_our_own_release_check_gets_a_receipt_but_is_not_one_of_everyone():
    r = client().post("/api/public/observatory/lock", json={"station": "kp", "target": "2026-12-02", "lo": 1, "hi": 2},
                      headers={"user-agent": db.CHECK_AGENT})
    assert r.status_code == 201 and r.json()["result"]["crowd"] == {"n": 0}
    assert "obs_locked" not in db.counted(7)


def test_a_receipt_changed_after_locking_is_refused():
    c = client()
    receipt = lock(c).json()["receipt"]
    forged = {**receipt, "body": receipt["body"].replace('"hi":4', '"hi":9')}
    assert forged["body"] != receipt["body"]
    results = c.post("/api/public/observatory/check", json={"receipts": [forged, {**receipt, "sig": "é" * 20}, receipt]}).json()["results"]
    assert [r["status"] for r in results] == ["refused", "refused", "waiting"]


@pytest.mark.parametrize("change,status", [
    ({"lo": 5, "hi": 4}, 400), ({"lo": -1}, 400), ({"hi": 12}, 400), ({"station": "moon"}, 404),
    ({"target": "2026-12-01"}, 409), ({"target": "2026-12-05"}, 409),
])
def test_forecasts_that_would_not_be_fair_are_refused(change, status):
    assert lock(client(), **change).status_code == status


def test_numbers_that_are_not_numbers_are_refused():
    for bad in ('{"station":"kp","target":"2026-12-02","lo":NaN,"hi":4}', '{"station":"kp","target":"2026-12-02","lo":1,"hi":Infinity}'):
        assert client().post("/api/public/observatory/lock", content=bad, headers={"content-type": "application/json"}).status_code in (400, 422)


def test_the_real_value_scores_it_and_a_later_revision_changes_nothing(world, monkeypatch):
    c = client()
    receipt = lock(c, lo=2, hi=4).json()["receipt"]
    world.kp_last = date(2026, 12, 2)  # the day has happened: highest reading 3.33
    later(world, monkeypatch, date(2026, 12, 3))
    got = c.post("/api/public/observatory/check", json={"receipts": [receipt]}).json()["results"][0]
    assert got["status"] == "scored" and got["held"] is (2 <= got["value"] <= 4)
    assert got["score"] == obs.interval_score(2, 4, got["value"])
    assert all({"score", "you_beat"} <= set(b) for b in got["baselines"].values())
    first = got["value"]
    monkeypatch.setattr(obs, "kp_days", lambda *a: {"2026-12-02": 8.0, "2026-12-01": 1.0})
    later(world, monkeypatch, date(2026, 12, 4))
    again = c.post("/api/public/observatory/check", json={"receipts": [receipt]}).json()["results"][0]
    assert again["value"] == first


def test_the_value_is_fixed_when_first_read_not_when_somebody_gets_round_to_asking(world, monkeypatch):
    c = client()
    receipt = lock(c).json()["receipt"]
    world.kp_last = date(2026, 12, 2)
    later(world, monkeypatch, date(2026, 12, 3))
    c.get("/api/public/observatory")  # someone else's visit reads the new copy
    monkeypatch.setattr(obs, "kp_days", lambda *a: {"2026-12-02": 8.0})
    later(world, monkeypatch, date(2026, 12, 9))
    assert c.post("/api/public/observatory/check", json={"receipts": [receipt]}).json()["results"][0]["value"] == 3.33
    assert not obs.over("co2", "2026-12-13", date(2026, 12, 19)) and obs.over("co2", "2026-12-13", date(2026, 12, 20))


def test_a_day_still_going_is_not_scored_and_a_value_never_published_voids_the_round(world, monkeypatch):
    c = client()
    receipt = lock(c).json()["receipt"]
    world.kp_last = date(2026, 12, 1)
    later(world, monkeypatch, date(2026, 12, 2))
    assert c.post("/api/public/observatory/check", json={"receipts": [receipt]}).json()["results"][0]["status"] == "waiting"
    world.down = {"swpc"}
    later(world, monkeypatch, date(2027, 2, 1))
    assert c.post("/api/public/observatory/check", json={"receipts": [receipt]}).json()["results"][0]["status"] == "void"


def test_a_source_that_is_down_shows_old_data_as_old_and_closes_late_rounds(world, monkeypatch):
    c = client()
    c.get("/api/public/observatory")
    world.down = {"nsidc", "swpc", "gml", "usgs"}
    later(world, monkeypatch, date(2026, 12, 2))
    page = {s["id"]: s for s in c.get("/api/public/observatory").json()["stations"]}
    assert page["ice"]["stale"] and page["ice"]["latest"]["date"] == "2026-11-29" and page["ice"]["round"]
    later(world, monkeypatch, date(2026, 12, 20))
    page = {s["id"]: s for s in c.get("/api/public/observatory").json()["stations"]}
    assert page["ice"]["round"] is None, "a baseline from three weeks ago would not be fair"
    assert lock(c, "ice", obs.round_for("ice", date(2026, 12, 20)).isoformat(), 10, 11).status_code == 503


def test_a_source_never_reached_leaves_an_honest_gap(world):
    world.down = {"nsidc", "swpc", "gml", "usgs"}
    page = client().get("/api/public/observatory").json()
    assert all(s["latest"] is None and s["history"] == [] and s["round"] is None for s in page["stations"])
    assert page["quakes"]["count"] is None
    calls = world.calls
    client().get("/api/public/observatory")
    assert world.calls == calls, "a failing source is left alone for a while"


def test_one_network_cannot_fill_the_crowd_without_limit():
    c = client()
    for _ in range(obs.LOCKS_PER_HOUR):
        assert lock(c).status_code == 201
    assert lock(c).status_code == 429
    assert lock(client(), lo=1).status_code == 429, "the same address through another browser"


def test_the_town_sky_follows_a_real_storm_only(world, monkeypatch):
    assert client().get("/api/public/observatory/sky").json()["storm"] is False
    monkeypatch.setattr(obs, "kp_days", lambda *a: {"2026-11-30": 6.33})
    later(world, monkeypatch, TODAY)
    got = client().get("/api/public/observatory/sky").json()
    assert got["storm"] is True and got["latest"]["kp"]["value"] == 6.33
    world.down = {"swpc"}
    later(world, monkeypatch, date(2026, 12, 5))
    assert client().get("/api/public/observatory/sky").json()["storm"] is False, "an old storm is not today's sky"


def test_the_page_is_open_to_anyone_and_a_write_from_elsewhere_is_not():
    page = client().get("/observatory")
    assert page.status_code == 200 and "observatory.js" in page.text and "not a warning" in page.text
    assert "script-src 'self'" in page.headers["content-security-policy"]
    for src in ("rows.js", "observatory-core.js", "observatory.js", "observatory.css"):
        assert (ROOT / "web" / src).is_file(), src
    r = client().post("/api/public/observatory/lock", json={"station": "kp", "target": "2026-12-02", "lo": 1, "hi": 2},
                      headers={"origin": "https://elsewhere.example"})
    assert r.status_code == 403
    for name in ("obs_page", "obs_scored", "obs_days3"):
        assert name in visit.SEEN
