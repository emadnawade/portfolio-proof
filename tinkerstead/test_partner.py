"""Earning without disturbing: enquiries need no account, only the owner reads them, and nothing sells itself."""
import importlib.util

from app import db
from app.config import ROOT
from tests.test_launch import client, hosted_like  # noqa: F401  (hosted_like is a fixture)

KEY = "owner-key-used-only-in-tests-0123456789"
GOOD = {"kind": "card", "name": "A Shop", "email": "hello@shop.example", "note": "One month, please.", "website": ""}


def boss(monkeypatch):
    monkeypatch.setenv("FV_OWNER_KEY", KEY)
    c = client("owner@example.com")
    c.headers["X-Owner-Key"] = KEY
    return c


def test_a_visitor_can_ask_and_only_the_owner_reads_it(hosted_like, monkeypatch):
    visitor = client()
    assert visitor.get("/partner").status_code == 200
    assert visitor.post("/api/public/partner", json=GOOD).status_code == 201
    assert visitor.get("/api/owner").status_code != 200
    assert GOOD["email"] not in visitor.get("/api/public/site").text
    owner = boss(monkeypatch)
    asks = owner.get("/api/owner").json()["asks"]
    assert [(a["name"], a["email"], a["kind"]) for a in asks] == [("A Shop", "hello@shop.example", "card")]
    assert owner.delete("/api/owner/asks/" + asks[0]["id"]).status_code == 204
    assert owner.get("/api/owner").json()["asks"] == []


def test_bad_and_automated_enquiries_are_not_kept(hosted_like, monkeypatch):
    visitor = client()
    for bad in ({**GOOD, "email": "nonsense"}, {**GOOD, "name": "   "}, {**GOOD, "kind": "popup"}, {**GOOD, "note": "x" * 601}):
        assert visitor.post("/api/public/partner", json=bad).status_code in (400, 422), bad
    assert visitor.post("/api/public/partner", json={**GOOD, "website": "http://spam.example"}).status_code == 201
    assert boss(monkeypatch).get("/api/owner").json()["asks"] == []
    answers = [visitor.post("/api/public/partner", json=GOOD).status_code for _ in range(5)]
    assert answers == [201, 201, 201, 429, 429]


def test_sponsor_numbers_are_plain_counts(hosted_like, monkeypatch):
    visitor = client()
    for what in ("sponsor_seen", "sponsor_seen", "sponsor_click", "offer_click", "made_up"):
        assert visitor.post("/api/public/seen", json={"what": what}).status_code == 204
    counts = db.counted(1)
    assert (counts.get("sponsor_seen"), counts.get("sponsor_click"), counts.get("offer_click"), counts.get("made_up")) == (2, 1, 1, None)


def test_support_link_shows_only_when_set_to_a_secure_page(hosted_like, monkeypatch):
    visitor = client()
    monkeypatch.delenv("FV_PAY_SUPPORT", raising=False)
    assert visitor.get("/api/public/plans").json()["support"] == ""
    monkeypatch.setenv("FV_PAY_SUPPORT", "javascript:alert(1)")
    assert visitor.get("/api/public/plans").json()["support"] == ""
    monkeypatch.setenv("FV_PAY_SUPPORT", "https://pay.example/support")
    assert visitor.get("/api/public/plans").json()["support"] == "https://pay.example/support"
    assert visitor.get("/api/public/plans").json()["charging"] is False


def test_the_sponsor_card_is_only_on_public_pages_and_never_printed():
    web = ROOT / "web"
    holders = sorted(p.name for p in web.glob("*.html") if 'id="sponsor"' in p.read_text(encoding="utf-8") and p.name != "sponsor.html")
    assert holders == ["free-invoice.html", "landing.html"]
    assert 'class="sponsor no-print"' in (web / "free-invoice.html").read_text(encoding="utf-8")
    assert "['plus','pro','max']" in (web / "offers.js").read_text(encoding="utf-8")


def test_server_payment_setup_keeps_other_lines_and_the_first_start_date(tmp_path):
    spec = importlib.util.spec_from_file_location("setup_payments", ROOT / "tools" / "setup_payments.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    env = tmp_path / "t.env"
    env.write_text("FV_AUTH=1\nFV_PLANS=0\nOTHER=a b\n", encoding="utf-8")
    tool.switch_on(env, 1000)
    tool.switch_on(env, 2000)
    assert env.read_text(encoding="utf-8") == "FV_AUTH=1\nOTHER=a b\nFV_PLANS_SINCE=1000\nFV_PLANS=1\n"
