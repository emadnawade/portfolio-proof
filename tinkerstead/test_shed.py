"""The Shed: private until shared, never changeable by anyone else, and always served sealed."""
import pytest

from app import shed
from tests.test_launch import PASSWORD, client, hosted_like  # noqa: F401  (hosted_like is a fixture)

PAGE = "<!doctype html><html><head><title>Tip splitter</title></head><body><p>hello</p></body></html>"


@pytest.fixture(autouse=True)
def sharing_switched_on(monkeypatch):
    monkeypatch.setenv("FV_SHED_SHARING", "1")


def make(c, name="Tip splitter", html=PAGE):
    r = c.post("/api/shed", json={"name": name, "html": html})
    assert r.status_code == 201, r.text
    return r.json()["token"]


def test_private_until_shared_and_only_the_maker_can_change_it():
    me, other, nobody = client("a@example.com"), client("b@example.com"), client()
    token = make(me)
    assert me.get(f"/api/public/shed/{token}/run").status_code == 200  # my own preview
    for c in (other, nobody):
        assert c.get(f"/api/public/shed/{token}").status_code == 404
        assert c.get(f"/api/public/shed/{token}/run").status_code == 404
    assert me.put(f"/api/shed/{token}", json={"shared": True}).json()["shared"] is True
    assert "hello" in nobody.get(f"/api/public/shed/{token}/run").text
    assert other.put(f"/api/shed/{token}", json={"html": "<p>taken over</p>"}).status_code == 404
    assert other.delete(f"/api/shed/{token}").status_code == 404
    assert other.get("/api/shed").json()["apps"] == []
    assert nobody.get("/api/shed").status_code == 401
    me.put(f"/api/shed/{token}", json={"shared": False})
    assert nobody.get(f"/api/public/shed/{token}/run").status_code == 404
    assert me.delete(f"/api/shed/{token}").status_code == 204
    assert me.get(f"/api/public/shed/{token}/run").status_code == 404


def test_it_is_always_served_sealed_and_never_on_its_own():
    me = client("a@example.com")
    token = make(me)
    r = me.get(f"/api/public/shed/{token}/run", headers={"sec-fetch-dest": "iframe"})
    policy = r.headers["content-security-policy"]
    assert policy.startswith("sandbox allow-scripts allow-modals;") and "allow-same-origin" not in policy
    assert "connect-src 'none'" in policy and "form-action 'none'" in policy and "default-src 'none'" in policy
    assert r.text.index("window.tinker") < r.text.index("<head>")  # nothing in the app runs first
    alone = me.get(f"/api/public/shed/{token}/run", headers={"sec-fetch-dest": "document"}, follow_redirects=False)
    assert alone.status_code == 303 and alone.headers["location"] == f"/a/{token}"
    around = client().get(f"/a/{token}")
    assert around.status_code == 200 and "frame-ancestors 'self'" in around.headers["content-security-policy"]


def test_limits_export_and_deleting_the_account(monkeypatch):
    me = client("a@example.com")
    assert me.post("/api/shed", json={"name": "x", "html": "just words"}).status_code == 400
    assert me.post("/api/shed", json={"name": "x", "html": "<p>" + "a" * shed.MAX_HTML}).status_code == 413
    assert make(me, html="<p>" + "a" * 100_000 + "</p>")  # bigger than other requests may be
    monkeypatch.setattr(shed, "MAX_APPS", 2)
    token = make(me)
    assert me.post("/api/shed", json={"name": "x", "html": PAGE}).status_code == 400
    me.put(f"/api/shed/{token}", json={"shared": True})
    assert len(me.get("/api/auth/export").json()["small_apps"]) == 2
    gone = me.post("/api/auth/delete-account", json={"password": PASSWORD})
    assert gone.status_code == 200, gone.text
    assert client().get(f"/api/public/shed/{token}/run").status_code == 404


def test_sharing_stays_off_on_a_site_with_accounts_until_the_owner_turns_it_on(monkeypatch):
    me = client("a@example.com")
    token = me.post("/api/shed", json={"name": "Tip", "html": "<p>hi</p>"}).json()["token"]
    assert me.put(f"/api/shed/{token}", json={"shared": True}).status_code == 200  # on, for the other tests
    monkeypatch.delenv("FV_SHED_SHARING")
    assert me.get("/api/shed").json()["sharing"] is False
    assert me.put(f"/api/shed/{token}", json={"shared": True}).status_code == 403
    assert client().get(f"/api/public/shed/{token}").status_code == 404  # shared before, closed now
    assert me.get(f"/api/public/shed/{token}").status_code == 200  # still mine


def test_only_a_shared_apps_page_may_be_framed():
    me = client("a@example.com")
    for path in ("/login", "/os", "/farm"):
        assert me.get(path).headers["x-frame-options"] == "DENY", path
    for path in ("/today", "/brain", "/money", "/work", "/crew", "/studio"):  # the island's big window: our own pages only, never another site
        h = me.get(path).headers
        assert h["x-frame-options"] == "SAMEORIGIN" and "frame-ancestors 'self'" in h["content-security-policy"], path
    assert client().get("/os", follow_redirects=False).status_code == 303
    assert me.get("/api/guild").json() == {"here": False}  # the village workers never run on a shared server
    assert me.post("/api/guild/quests", json={"goal": "anything at all", "village": "founders"}).status_code == 404
