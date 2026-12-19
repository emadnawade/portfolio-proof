"""Connected apps and live news: keys stay secret, the server only calls listed hosts, and the inbox only adds."""
import json
import time
from datetime import date, timedelta
from zoneinfo import ZoneInfo

import pytest

from app import connect, db, news, nvidia
from app.config import settings
from tests.test_launch import PASSWORD, client, hosted_like  # noqa: F401  (hosted_like is a fixture)

CAL = "https://calendar.google.com/calendar/ical/someone%40example.com/private-abc123/basic.ics"
TOKEN = "github_pat_11SECRETVALUE000"


@pytest.fixture(autouse=True)
def no_real_network(monkeypatch):
    monkeypatch.setenv("FV_SECRET_KEY", "a-long-key-used-only-by-these-tests-0123456789")
    connect._cache.clear()
    news._cache.clear()

    def refuse(*a, **k):
        raise AssertionError("a test tried to reach the network")

    monkeypatch.setattr(connect.urllib.request, "build_opener", refuse)
    monkeypatch.setattr(news, "_get", refuse)


def ics(*events):
    return ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:test\r\n" + "".join(
        "BEGIN:VEVENT\r\n" + "\r\n".join(lines) + "\r\nEND:VEVENT\r\n" for lines in events) + "END:VCALENDAR\r\n").encode()


@pytest.mark.parametrize("url", [
    "http://calendar.google.com/calendar/ical/a/basic.ics", "https://calendar.google.com.evil.test/calendar/ical/a",
    "https://calendar.google.com@evil.test/calendar/ical/a", "https://user@calendar.google.com/calendar/ical/a",
    "https://calendar.google.com:8443/calendar/ical/a", "https://calendar.google.com/calendar/ical/../../x",
    "https://evil.test\\@calendar.google.com/calendar/ical/a", "https://calendar.google.com/other/path",
    "https://127.0.0.1/calendar/ical/a", "https://calendar.google.com/calendar/ical/a b", "file:///etc/passwd", ""])
def test_a_pasted_address_cannot_point_the_server_elsewhere(url):
    assert not connect.allowed(url, connect.BY_ID["google-calendar"])


def test_listed_hosts_are_accepted_and_lookalikes_are_not():
    assert connect.allowed(CAL, connect.BY_ID["google-calendar"])
    apple = connect.BY_ID["apple-calendar"]
    assert connect.allowed("https://p12-caldav.icloud.com/published/2/abc", apple)
    assert not connect.allowed("https://evilicloud.com/published/2/abc", apple)
    assert connect.allowed("https://hook.eu2.make.com/abc123", connect.BY_ID["make"])
    redirect = connect._SameHostsOnly(connect.BY_ID["google-calendar"])
    request = connect.urllib.request.Request(CAL)
    with pytest.raises(connect.AppError):
        redirect.redirect_request(request, None, 302, "Found", {}, "https://evil.test/steal")


def test_keys_are_encrypted_never_returned_and_belong_to_one_person(monkeypatch):
    calls = []
    monkeypatch.setattr(connect, "_request", lambda app, url, headers=None, body=None, most=0: calls.append((app["id"], url, headers)) or b'{"items": []}')
    a, b = client("a@example.com"), client("b@example.com")
    assert a.post("/api/connect/apps/google-calendar", json={"secret": "https://evil.test/calendar/ical/x"}).status_code == 400
    assert calls == []  # a wrong host is refused before anything is fetched
    assert a.post("/api/connect/apps/github", json={"secret": TOKEN}).status_code == 201
    assert all(h["Authorization"] == f"Bearer {TOKEN}" and u.startswith("https://api.github.com/") for _, u, h in calls)
    with db.connect() as c:
        stored = " ".join(r[0] for r in c.all("SELECT body FROM docs"))
    assert "github" in stored and TOKEN not in stored
    for response in (a.get("/api/connect"), a.get("/api/auth/export"), a.get("/api/connect/feed")):
        assert response.status_code == 200 and TOKEN not in response.text and "gAAAA" not in response.text
    assert [x["id"] for x in a.get("/api/connect").json()["apps"] if x["connected"]] == ["github"]
    assert not any(x["connected"] for x in b.get("/api/connect").json()["apps"])
    assert b.get("/api/connect/feed").json()["sections"] == []
    assert a.delete("/api/connect/apps/github").status_code == 204
    assert not any(x["connected"] for x in a.get("/api/connect").json()["apps"])
    assert client().get("/api/connect").status_code == 401


def test_without_an_encryption_key_nothing_secret_is_accepted(monkeypatch):
    monkeypatch.setenv("FV_SECRET_KEY", "too-short")
    a = client("a@example.com")
    assert a.get("/api/connect").json()["storage_ready"] is False
    assert a.post("/api/connect/apps/github", json={"secret": TOKEN}).status_code == 503


def test_calendar_repeats_time_zones_and_cancellations():
    today = date(2026, 11, 30)  # Monday
    raw = ics(
        ["UID:1", "SUMMARY:Standup", "DTSTART:20261102T033000Z", "DTEND:20261102T034500Z", "RRULE:FREQ=WEEKLY;BYDAY=MO,WE"],
        ["UID:2", "SUMMARY:Offsite", "DTSTART;VALUE=DATE:20261129", "DTEND;VALUE=DATE:20261202"],
        ["UID:3", "SUMMARY:Dropped", "STATUS:CANCELLED", "DTSTART:20261201T100000Z", "DTEND:20261201T110000Z"],
        ["UID:4", "SUMMARY:Next month", "DTSTART:20261225T100000Z", "DTEND:20261225T110000Z"])
    got = connect.parse_calendar(raw, today, ZoneInfo("Asia/Kolkata"))
    assert [(i["title"], i["date"], i["time"]) for i in got] == [
        ("Offsite", "2026-11-30", ""), ("Standup", "2026-11-30", "09:00"), ("Standup", "2026-12-02", "09:00"),
        ("Standup", "2026-12-07", "09:00")]
    with pytest.raises(connect.AppError):
        connect.parse_calendar(b"<html>sign in</html>", today, ZoneInfo("UTC"))


def test_one_broken_app_does_not_hide_the_others(monkeypatch):
    soon = (date.today() + timedelta(days=1)).strftime("%Y%m%d")
    good = ics(["UID:1", "SUMMARY:Demo", f"DTSTART:{soon}T100000Z", f"DTEND:{soon}T110000Z"])
    broken = []

    def fake(app, url, headers=None, body=None, most=0):
        if app["id"] == "github" and broken:
            raise connect.AppError("GitHub could not be reached.")
        return good if app["kind"] == "calendar" else b'{"items": []}'

    monkeypatch.setattr(connect, "_request", fake)
    a = client("a@example.com")
    assert a.post("/api/connect/apps/google-calendar", json={"secret": "webcal://" + CAL[8:]}).json()["connected"]
    assert a.post("/api/connect/apps/github", json={"secret": TOKEN}).status_code == 201
    broken.append(True)
    sections = {s["app"]: s for s in a.get("/api/connect/feed?zone=Not/AZone").json()["sections"]}
    assert sections["google-calendar"]["items"][0]["title"] == "Demo" and not sections["google-calendar"]["error"]
    assert sections["github"]["error"] == "GitHub could not be reached." and sections["github"]["items"] == []


def test_readers_take_only_what_they_need(monkeypatch):
    replies = {"github": {"items": [{"title": "Fix login", "number": 7, "html_url": "https://github.com/me/app/issues/7",
                                     "repository_url": "https://api.github.com/repos/me/app"}]},
               "linear": {"data": {"viewer": {"assignedIssues": {"nodes": [
                   {"identifier": "FV-2", "title": "Ship", "url": "javascript:alert(1)", "state": {"name": "Todo"}}]}}}},
               "notion": {"results": [{"url": "https://www.notion.so/x", "last_edited_time": "2026-11-28T10:00:00Z",
                                       "properties": {"Name": {"type": "title", "title": [{"plain_text": "Road"}, {"plain_text": "map"}]}}}]}}
    monkeypatch.setattr(connect, "_request", lambda app, *a, **k: json.dumps(replies[app["id"]]).encode())
    read = lambda name: connect.READERS[name](connect.BY_ID[name], "k" * 20, date.today(), ZoneInfo("UTC"))
    assert read("github") == [{"title": "Fix login", "when": "review wanted, app #7", "url": "https://github.com/me/app/issues/7"}]
    assert read("linear")[0] == {"title": "Ship", "when": "FV-2 · Todo", "url": ""}  # only https links survive
    assert read("notion")[0]["title"] == "Roadmap"


def test_sending_posts_titles_only_and_only_when_asked(monkeypatch):
    posted = []
    monkeypatch.setattr(connect, "_request", lambda app, url, headers=None, body=None, most=0: posted.append((url, body)) or b"ok")
    a = client("a@example.com")
    hook = "https://hooks.slack.com/services/T0/B0/xyz"
    assert a.post("/api/connect/apps/slack", json={"secret": hook}).status_code == 201 and posted == []
    a.post("/api/ws/tasks", json={"title": "Call <!channel> on 98765 43210 or boss@secret.test", "due": date.today().isoformat()})
    a.post("/api/ws/clients", json={"name": "Asha", "next_action": "private reason", "next_date": date.today().isoformat()})
    assert "Follow up with Asha" in a.get("/api/connect/preview").json()["text"] and posted == []
    assert a.post("/api/connect/apps/slack/send", json={}).json() == {"sent": 2}
    url, body = posted[0]
    assert url == hook and "<!channel>" not in body["text"]
    assert not any(x in body["text"] for x in ("98765", "boss@secret.test", "private reason"))
    assert a.post("/api/connect/apps/discord/send", json={}).status_code == 400


def test_links_and_follows_are_checked():
    a = client("a@example.com")
    assert a.post("/api/connect/links", json={"title": "Bad", "url": "javascript:alert(1)//"}).status_code == 400
    link = a.post("/api/connect/links", json={"title": "Pitch deck", "url": "https://docs.google.com/presentation/d/1"}).json()
    assert a.put("/api/connect/follows", json={"topics": [" Health  AI ", "health ai", "", "Pune"]}).json()["follows"] == ["Health AI", "Pune"]
    hub = a.get("/api/connect").json()
    assert hub["links"] == [link] and hub["follows"] == ["Health AI", "Pune"]
    assert a.delete("/api/connect/links/" + link["id"]).status_code == 204
    assert a.get("/api/connect").json()["links"] == []


def test_the_inbox_address_adds_for_its_owner_only(monkeypatch):
    a, b, outside = client("a@example.com"), client("b@example.com"), client()
    path = a.post("/api/connect/inbox").json()["path"]
    with db.connect() as c:
        assert path.rsplit("/", 1)[1] not in str(c.all("SELECT * FROM hooks"))  # only the hash is kept
    assert outside.post(path, json={"title": "Reply to the form", "due": "2026-12-01T10:00:00Z"}).status_code == 201
    assert outside.post(path, json={"type": "lead", "name": "Neha", "email": "neha@example.com"}).status_code == 201
    assert outside.post(path, json={"type": "investor", "name": "x"}).status_code == 400
    assert outside.post(path, json={"type": "task"}).status_code == 400
    assert outside.post(path, json={"title": "x"}, headers={"Origin": "https://evil.test"}).status_code == 403
    assert outside.get(path).status_code == 405  # it can only add
    assert outside.post("/api/hook/not-a-real-token", json={"title": "x"}).status_code == 404
    task = a.get("/api/ws/tasks").json()[0]
    assert (task["title"], task["due"]) == ("Reply to the form", "2026-12-01")
    assert a.get("/api/ws/clients").json()[0]["name"] == "Neha"
    assert b.get("/api/ws/tasks").json() == [] and b.get("/api/ws/clients").json() == []
    assert outside.get("/api/ws/tasks").status_code == 401
    newer = a.post("/api/connect/inbox").json()["path"]
    assert outside.post(path, json={"title": "old"}).status_code == 404
    assert outside.post(newer, json={"title": "new"}).status_code == 201
    assert a.post("/api/auth/change-password", json={"password": PASSWORD, "new_password": "another-long-password-9"}).status_code == 200
    assert outside.post(newer, json={"title": "after"}).status_code == 404
    last = b.post("/api/connect/inbox").json()["path"]
    assert b.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    assert outside.post(last, json={"title": "gone"}).status_code == 404
    with db.connect() as c:
        assert c.all("SELECT * FROM hooks") == []


def test_searching_and_asking_about_live_news(monkeypatch):
    seen = {}
    monkeypatch.setattr(news, "_google", lambda q, gl, days=7: seen.update(q=q, gl=gl, days=seen.get("days", []) + [days]) or [
        {"title": "Clinic software firm raises money", "link": "https://news.example/1", "source": "Wire", "published": "2026-11-27T10:00:00+00:00"}])
    a = client("a@example.com")
    found = a.get("/api/news", params={"q": "  clinic\n software "}).json()
    assert seen["q"] == "clinic software" and found["items"][0]["source"] == "Wire" and len(found["items"]) == 1
    assert seen["days"] == [7, 30]  # a thin week widens to the month
    a.get("/api/news", params={"q": "clinic software", "country": "IN"})
    assert seen["gl"] == "IN"
    assert a.get("/api/news", params={"q": "x"}).status_code == 400
    assert a.post("/api/ai/news-ask", json={"q": "clinic software"}).status_code == 503
    monkeypatch.setattr(settings.__class__, "ai_provider", property(lambda self: "nvidia"))

    def fake(messages, **kw):
        seen["ask"] = messages[-1]["content"]
        return "* A firm raised money [1]. [9]"

    monkeypatch.setattr(nvidia, "chat", fake)
    got = a.post("/api/ai/news-ask", json={"q": "clinic software", "question": "who raised? mail me at x@y.test"}).json()
    assert got["answer"] == "• A firm raised money [1]. " and len(got["sources"]) == 1
    assert "[1] Clinic software firm raises money" in seen["ask"] and "x@y.test" not in seen["ask"]


@pytest.mark.parametrize("zone_name, offset, shown", [("India Standard Time", "+0530", "10:00"), ("India Standard Time", "", "10:00"),
                                                     ("Eastern Standard Time", "-0500", "20:30"), ("Europe/London", "", "15:30")])
def test_outlook_and_apple_time_zone_names(zone_name, offset, shown):
    block = (f"BEGIN:VTIMEZONE\r\nTZID:{zone_name}\r\nBEGIN:STANDARD\r\nDTSTART:16010101T000000\r\nTZOFFSETFROM:{offset}\r\n"
             f"TZOFFSETTO:{offset}\r\nEND:STANDARD\r\nEND:VTIMEZONE\r\n") if offset else ""
    raw = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:Microsoft Exchange Server 2010\r\n" + block +
           f"BEGIN:VEVENT\r\nUID:1\r\nSUMMARY:Review\r\nDTSTART;TZID={zone_name}:20261201T100000\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
    got = connect.parse_calendar(raw.encode(), date(2026, 11, 30), ZoneInfo("Asia/Kolkata"))
    assert [(i["date"], i["time"]) for i in got] == [("2026-12-01", shown)]


def test_news_search_retries_then_says_what_it_fell_back_to(monkeypatch):
    c = client("news-retry@example.com")
    calls = []
    story = {"title": "Robotics club wins a state prize", "link": "https://example.com/a", "published": time.strftime("%Y-%m-%dT00:00:00+00:00"),
             "source": "Paper", "when": "today"}

    def flaky(q, gl, days=7):
        calls.append(q)
        if len(calls) == 1:
            raise OSError("no answer")
        return [dict(story, title=f"{story['title']} {n}") for n in range(6)]

    monkeypatch.setattr(news, "_google", flaky)
    news._cache.clear()
    got = c.get("/api/news?q=robotics&country=IN").json()
    assert len(got["items"]) == 6 and len(calls) == 2 and not got["note"]

    def dead(q, gl, days=7):
        raise OSError("no answer")

    monkeypatch.setattr(news, "_google", dead)
    key = next(k for k in news._cache if "robotics" in k)
    news._cache[key] = (time.time() - 1200, news._cache[key][1])  # past the ten minutes, still today
    got = c.get("/api/news?q=robotics&country=IN").json()
    assert len(got["items"]) == 6 and "earlier today" in got["note"]
    monkeypatch.setattr(news, "publisher_search", lambda q: [dict(story)])
    got = c.get("/api/news?q=something+else&country=IN").json()
    assert len(got["items"]) == 1 and "publisher feeds" in got["note"]
    monkeypatch.setattr(news, "publisher_search", lambda q: [])
    got = c.get("/api/news?q=nothing+at+all&country=IN").json()
    assert got["items"] == [] and "may not be answering" in got["note"]

