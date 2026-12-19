"""Tinkerstead against the ten ways into a quickly built app: strangers, other accounts, extra fields, silly numbers,
guessing and keys left in the page. (SQL, uploads and committed secrets are covered by the Ten Doors tool itself.)"""
import re
from pathlib import Path

from app import auth, main
from tests.test_books import day, draft
from tests.test_launch import BET, PASSWORD, client, hosted_like, new_bet  # noqa: F401  (hosted_like is a fixture)

WEB = Path(__file__).resolve().parents[1] / "web"


def api_routes():
    """(method, path with stand-ins) for every API route that is meant to need an account."""
    for path, methods in main.app.openapi()["paths"].items():
        filled = re.sub(r"\{[^}]+\}", "x1", path)
        if filled.startswith("/api/") and not filled.startswith(auth.PUBLIC_API):
            for method in methods:
                yield method.upper(), filled


def test_a_stranger_gets_nothing_from_any_private_address():
    stranger, tried = client(), 0
    for method, path in api_routes():
        r = stranger.request(method, path, json={})
        assert r.status_code == 401, (method, path, r.status_code)
        tried += 1
    assert tried > 100  # if the list ever comes out empty this test would pass for nothing


def test_an_ordinary_account_is_not_the_owner(monkeypatch):
    monkeypatch.setenv("FV_OWNER_KEY", "owner-key-used-only-in-tests-0123456789")
    a = client("a@example.com")
    doors = [(m, p) for m, p in api_routes() if p.startswith("/api/owner")]
    assert doors
    for method, path in doors:
        assert a.request(method, path, json={}).status_code in (403, 429), (method, path)


def test_another_account_cannot_reach_your_things_by_their_address():
    a, b = client("a@example.com"), client("b@example.com")
    bet = new_bet(a)
    person = a.post("/api/ws/clients", json={"name": "Dr Mehta"}).json()["id"]
    invoice = a.post("/api/money/invoices", json=draft()).json()["id"]
    tool = a.post("/api/shed", json={"name": "Sum", "html": "<p>mine</p>"}).json()["token"]
    lock = a.post("/api/locks", json={"question": "Will the trial finish?", "prediction": "It will finish in May.",
                                      "rule": "The registry says completed.", "judge_by": day(30)}).json()["id"]
    key = a.post("/api/tokens", json={"password": PASSWORD, "name": "mine"}).json()["tokens"][0]["id"]

    tries = [("get", f"/api/bets/{bet}", None), ("patch", f"/api/bets/{bet}", {**BET, "artifact_name": "Taken"}),
             ("delete", f"/api/bets/{bet}", None), ("get", f"/api/bets/{bet}/evidence", None),
             ("patch", f"/api/ws/clients/{person}", {"name": "Taken"}), ("delete", f"/api/ws/clients/{person}", None),
             ("get", f"/api/money/invoices/{invoice}/view", None), ("put", f"/api/money/invoices/{invoice}", draft(client_name="Taken")),
             ("post", f"/api/money/invoices/{invoice}/issue", {}), ("delete", f"/api/money/invoices/{invoice}", None),
             ("put", f"/api/shed/{tool}", {"name": "Taken"}), ("delete", f"/api/shed/{tool}", None),
             ("get", f"/api/public/shed/{tool}", None), ("get", f"/api/public/shed/{tool}/run", None),
             ("post", f"/api/locks/{lock}/result", {"result": "right", "note": ""}), ("delete", f"/api/locks/{lock}", None),
             ("delete", f"/api/tokens/{key}", None)]
    for method, path, body in tries:
        r = b.request(method.upper(), path, json=body)
        assert r.status_code in (400, 404, 422), (method, path, r.status_code, r.text[:200])

    assert a.get(f"/api/bets/{bet}").json()["artifact_name"] == BET["artifact_name"]
    assert [c["name"] for c in a.get("/api/ws/clients").json()] == ["Dr Mehta"]
    assert a.get(f"/api/money/invoices/{invoice}/view").status_code == 200
    assert [t["name"] for t in a.get("/api/shed").json()["apps"]] == ["Sum"]
    assert [x["id"] for x in a.get("/api/locks").json()["locks"]] == [lock]
    assert [t["id"] for t in a.get("/api/tokens").json()["tokens"]] == [key]


def test_asking_to_be_admin_or_paid_does_nothing(monkeypatch):
    monkeypatch.setenv("FV_PLANS", "1")
    monkeypatch.setenv("FV_PLANS_SINCE", "1")
    c = client()
    wish = {"role": "admin", "is_admin": True, "plan": "max", "id": "u_boss"}
    r = c.post("/api/auth/register", json={"email": "eve@example.com", "password": PASSWORD, **wish})
    assert r.status_code == 201 and r.json()["user"]["id"] != "u_boss"
    c.put("/api/kind", json=wish)
    assert c.get("/api/plan").json()["plan"] == "free"
    assert set(c.get("/api/auth/me").json()["user"]) == {"id", "email"}


def test_less_than_nothing_is_refused():
    a = client("a@example.com")
    for change in ({"items": [{"desc": "x", "qty": "-1", "rate": "10"}]}, {"items": [{"desc": "x", "qty": "1", "rate": "-10"}]},
                   {"tax_rate": -5}):
        assert a.post("/api/money/invoices", json=draft(**change)).status_code == 400, change
    assert a.put("/api/ws/funding", json={"cash": -1}).status_code == 400


def test_password_guessing_stops():
    client("a@example.com")
    c = client()
    codes = [c.post("/api/auth/login", json={"email": "a@example.com", "password": f"wrong-guess-{n}"}).status_code for n in range(12)]
    assert codes[0] == 401 and codes[-1] == 429


def test_no_key_is_written_into_anything_the_browser_gets():
    shapes = re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}|nvapi-[A-Za-z0-9_-]{20,}|sk_live_[A-Za-z0-9]{16,}|rzp_live_[A-Za-z0-9]{10,}"
                        r"|ghp_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|postgres(?:ql)?://[^:@\s\"']+:[^@\s\"']+@|-----BEGIN [A-Z ]*PRIVATE KEY-----")
    found = [p.name for p in WEB.rglob("*") if p.suffix in (".js", ".html", ".css", ".json", ".py")
             and shapes.search(p.read_text(encoding="utf-8", errors="ignore"))]
    assert found == []
