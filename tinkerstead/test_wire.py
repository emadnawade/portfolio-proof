"""The postman's news: nothing searched until asked, only recent headlines that matter, and yours alone."""
from datetime import datetime, timedelta, timezone

from app import news, wire
from tests.test_launch import client, hosted_like, new_bet  # noqa: F401  (hosted_like is a fixture)

NOW = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)


def item(title, hours=2, link="https://example.com/a"):
    return {"title": title, "link": link, "source": "Paper", "published": (NOW - timedelta(hours=hours)).isoformat()}


def test_nothing_is_searched_until_a_word_is_added(monkeypatch):
    asked = []
    monkeypatch.setattr(news, "search", lambda q, country="GLOBAL": asked.append(q) or [])
    a = client("a@example.com")
    new_bet(a)
    first = a.get("/api/wire").json()
    assert asked == [] and first["words"] == [] and first["suggested"] == ["Rota tool"]  # offered, not searched
    assert a.put("/api/wire", json={"words": ["UPI", "upi", " <b> ", "x", "ed  tech"]}).json()["words"] == ["UPI", "ed tech"]
    a.get("/api/wire")
    assert asked == ["UPI", "ed tech"]  # repeats and single letters are dropped


def test_only_recent_headlines_that_name_the_word_and_matter():
    found = {"UPI": [item("RBI sets new rules for UPI apps"), item("UPI startup raises $5m"), item("UPI: a nice walk"),
                     item("New rules for banks"), item("UPI rules from last month", hours=24 * 9),
                     item("UPI law passed", link="javascript:alert(1)"), item("Supplier launches app"),
                     item("RBI sets new rules for UPI apps")]}
    got = wire.pick(found, NOW)
    assert [x["title"] for x in got] == ["RBI sets new rules for UPI apps", "UPI startup raises $5m"]
    assert got[0]["why"] == "Names “UPI” and is about rules" and "money" in got[1]["why"]
    assert wire.names("clinic rota", "Rota software for clinics launches") and not wire.names("rota", "Rotation rules")


def test_words_are_private_exported_and_deleted(monkeypatch):
    monkeypatch.setattr(news, "search", lambda q, country="GLOBAL": [])
    a, b = client("a@example.com"), client("b@example.com")
    a.put("/api/wire", json={"words": ["secret-thing"]})
    assert b.get("/api/wire").json()["words"] == []
    assert client().get("/api/wire").status_code == 401
    assert "secret-thing" in a.get("/api/auth/export").text
    assert a.put("/api/wire", json={"words": list("abcdef") }).status_code == 200  # single letters are dropped
    assert a.put("/api/wire", json={"words": ["aa", "bb", "cc", "dd", "ee", "ff"]}).status_code == 400


def test_the_live_page_lets_only_tradingview_into_a_frame():
    a = client("a@example.com")
    policy = a.get("/live").headers["content-security-policy"]
    assert "frame-src https://s.tradingview.com https://www.tradingview-widget.com" in policy and "script-src 'self';" in policy
    assert "tradingview" not in a.get("/today").headers["content-security-policy"]
    page = a.get("/live").text
    assert "tradingview.com/external-embedding" not in page and "<iframe" not in page  # nothing loads until asked
    assert a.get("/api/wire").headers["cross-origin-resource-policy"] == "same-origin"
    assert a.get("/live").headers["cross-origin-opener-policy"] == "same-origin-allow-popups"
