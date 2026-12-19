"""Walking around with no account: the real town with a stand-in server, and counts that hold nobody's details."""
import json
import re

from fastapi.testclient import TestClient

from app import db, main, mywork, quest, visit
from app.config import ROOT
from tests.test_launch import PASSWORD, client, hosted_like  # noqa: F401  (hosted_like is a fixture)

WEB = ROOT / "web"


def test_a_stranger_gets_the_town_with_the_stand_in_first_and_no_account_script():
    page = client().get("/visit")
    assert page.status_code == 200
    scripts = re.findall(r'<script src="([^"]+)"', page.text)
    assert scripts[:2] == ["/static/visit-core.js", "/static/visit.js"], "nothing may ask the server before the stand-in is in place"
    assert scripts[-1] == "/static/visit-town.js" and "/api/auth/boot.js" not in scripts and "/static/postman.js" not in scripts
    for src in scripts:
        assert (WEB / src.removeprefix("/static/")).is_file(), src
    assert "script-src 'self'" in page.headers["content-security-policy"]
    assert not db.counted(7), "fetching the page counts nothing: a link preview is not a visitor"


def test_the_server_still_refuses_a_visitor_everything_the_town_asks_for():
    c = client()
    c.get("/visit")
    for path in ("/api/quest", "/api/ws/tasks", "/api/today", "/api/lantern", "/api/kind", "/api/money", "/api/bets"):
        assert c.get(path).status_code == 401, path
    assert c.post("/api/ws/tasks", json={"title": "x"}).status_code == 401


def test_someone_with_an_account_goes_to_their_own_town():
    r = client("mine-visit@example.com").get("/visit", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"


def test_only_named_steps_are_counted_and_not_without_limit():
    c = client()
    assert c.post("/api/public/seen", json={"what": "visit_added"}).status_code == 204
    assert c.post("/api/public/seen", json={"what": "signup"}).status_code == 204  # not a visitor's to add to
    assert c.post("/api/public/seen", json={"what": "x" * 40}).status_code == 422
    assert db.counted(7).get("visit_added") == 1 and "signup" not in db.counted(7)
    for _ in range(visit.SEEN_PER_HOUR + 20):
        c.post("/api/public/seen", json={"what": "visit_finished"})
    assert db.counted(7)["visit_finished"] == visit.SEEN_PER_HOUR - 1  # the first call above used one
    assert c.post("/api/public/seen", json={"what": "visit_keep"}, headers={"origin": "https://elsewhere.example"}).status_code == 403


def test_showing_the_front_page_never_waits_on_a_count_and_a_walk_around_sign_up_is_noted():
    client().get("/")
    client().get("/welcome")
    assert not db.counted(7)
    assert client().post("/api/public/seen", json={"what": "landing"}).status_code == 204
    r = client().post("/api/auth/register", json={"email": "walked@example.com", "password": PASSWORD, "via": "visit"})
    assert r.status_code == 201
    assert db.counted(7)["landing"] == 1 and db.counted(7)["signup_from_visit"] == 1


def test_our_own_release_checks_are_not_counted_and_the_next_visitor_still_is():
    own = {"user-agent": db.CHECK_AGENT}
    c = client()
    r = c.post("/api/auth/register", json={"email": "check@example.com", "password": PASSWORD, "via": "visit"}, headers=own)
    assert r.status_code == 201
    assert c.post("/api/public/seen", json={"what": "landing"}, headers=own).status_code == 204
    assert not db.counted(7)
    assert client().post("/api/public/seen", json={"what": "landing"}).status_code == 204
    assert db.counted(7) == {"landing": 1}


def test_the_pc_app_has_no_visitors(monkeypatch):
    monkeypatch.setenv("FV_AUTH", "0")
    here = TestClient(main.app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))
    r = here.get("/visit", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"


def test_the_stand_in_matches_the_app_s_kinds_titles_and_xp():
    core = (WEB / "visit-core.js").read_text(encoding="utf-8")
    kinds = re.findall(r"\{id:'(\w+)', icon:'([^']+)', name:'([^']+)', about:'([^']+)'\}", core)
    assert [(ident, (icon, name, about)) for ident, icon, name, about in kinds] == list(mywork.KINDS.items())
    titles = re.search(r"const TITLES = (\[[^\]]+\]);", core)[1]
    assert json.loads(titles.replace("'", '"')) == mywork.TITLES
    assert f"const DEED_XP_PER_DAY = {quest.DEED_XP_PER_DAY};" in core
    for kind in ("task", "meeting", "followup"):
        assert f"{kind}:{quest.DEED_XP[kind]}" in core


def test_today_offers_the_hand_over_only_on_a_signed_in_page():
    page = client("handover@example.com").get("/today").text
    assert 'id="from-visit"' in page and "/static/visit-keep.js" in page
    assert page.index("/static/visit-core.js") < page.index("/static/visit-keep.js")


def test_where_a_link_came_from_is_counted_once_a_word_never_an_address():
    from tests.test_launch import client
    c = client()
    for source in ("youtube", "whatsapp", "qr"):
        assert c.post("/api/public/seen", json={"what": "from_" + source}).status_code == 204
    assert c.post("/api/public/seen", json={"what": "from_a-made-up-place"}).status_code == 204  # ignored, not counted
    counted = db.counted(7)
    assert (counted.get("from_youtube"), counted.get("from_whatsapp"), counted.get("from_qr")) == (1, 1, 1)
    assert not any("made-up" in key for key in counted)
