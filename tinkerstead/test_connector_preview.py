"""The Result view (connector 1.6): one folder's pages, served sealed, to nobody who lacks the preview address."""
import httpx
import pytest

from test_connector import SITE, fv, paired
from test_connector_full import serve


@pytest.fixture
def shop(tmp_path, monkeypatch):
    server = serve(tmp_path, monkeypatch, False)
    p = server.project
    (p / "index.html").write_text("<h1>mine</h1>", encoding="utf-8")
    (p / "sub").mkdir()
    (p / "sub" / "index.html").write_text("inner", encoding="utf-8")
    (p / "my page.css").write_text("h1{}", encoding="utf-8")
    (p / ".env").write_text("SECRET=1", encoding="utf-8")
    (p / "secrets.json").write_text("{}", encoding="utf-8")
    (p / ".claude").mkdir()
    (p / ".claude" / "a.html").write_text("x", encoding="utf-8")
    (p / "tool.exe").write_bytes(b"MZ")
    (tmp_path / "outside.html").write_text("not yours", encoding="utf-8")
    yield server
    server.workshop.stop()
    server.shutdown()
    server.server_close()


def frame(server):
    return httpx.Client(base_url=f"http://127.0.0.1:{server.server_address[1]}", timeout=10)   # a frame sends no token and no Origin


def test_the_page_is_shown_sealed(shop):
    where = paired(shop).get("/status").json()["preview"]
    r = frame(shop).get(where)
    assert r.status_code == 200 and r.text == "<h1>mine</h1>" and r.headers["content-type"].startswith("text/html")
    policy = r.headers["content-security-policy"]
    assert policy.startswith("sandbox allow-scripts") and "allow-same-origin" not in policy and SITE in policy
    assert "access-control-allow-origin" not in r.headers and r.headers["referrer-policy"] == "no-referrer"
    assert frame(shop).get(where + "sub/").text == "inner" and frame(shop).get(where + "sub").text == "inner"
    assert frame(shop).get(where + "my%20page.css").headers["content-type"].startswith("text/css")


def test_only_that_folder_never_secrets_and_only_with_the_address(shop):
    where = paired(shop).get("/status").json()["preview"]
    c = frame(shop)
    for name in (".env", "secrets.json", ".claude/a.html", "%2e%2e/outside.html", "..%5coutside.html", "tool.exe", "nothing.html", "C:%5cwindows%5cwin.ini"):
        r = c.get(where + name)
        assert r.status_code in (400, 403, 404) and "not yours" not in r.text and "SECRET" not in r.text, name
    assert c.get("/preview/wrong-key/index.html").status_code == 404
    assert c.get(where, headers={"Host": "evil.example.com"}).status_code == 403
    # the sealed page has no origin of its own, so the connector refuses whatever it sends
    assert c.get("/tree", headers={"Origin": "null"}).status_code == 403


def test_the_preview_address_is_only_told_to_the_paired_page(shop):
    assert frame(shop).get("/status", headers={"Origin": SITE}).status_code == 401


def test_the_farm_link_keeps_the_code_after_the_hash():
    link = fv.farm_link(["https://tinkerstead.vercel.app"], "ABCDEFGH")
    assert link == "https://tinkerstead.vercel.app/farm#pair=ABCD-EFGH&to=farm"


def test_without_a_window_to_ask_in_it_still_wants_a_folder(monkeypatch):
    monkeypatch.setattr(fv, "pick_folder", lambda: None)
    with pytest.raises(SystemExit):
        fv.main([])
