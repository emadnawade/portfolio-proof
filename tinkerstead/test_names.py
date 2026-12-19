"""The product is called Tinkerstead. Old names appear only where the history is told."""
import re

from app.config import ROOT
from tests.test_launch import client, hosted_like  # noqa: F401  (hosted_like is a fixture)

HISTORY = "Founders Valley and then Wayfold until December 2026"
OLD_LINK = "/static/downloads/Wayfold.exe"  # kept so shared download links still work
OLD = re.compile(r"Wayfold|Founders?\s+Valley")


def test_no_page_or_script_still_says_an_old_name():
    found = []
    for pattern in ("web/*.html", "web/*.js", "web/*.css", "web/*.webmanifest", "web/*.py", "app/*.py"):
        for path in ROOT.glob(pattern):
            text = path.read_text(encoding="utf-8").replace(HISTORY, "").replace(OLD_LINK, "")
            found += [f"{path.name}: {m.group(0)}" for m in OLD.finditer(text)]
    assert not found, found


def test_old_download_links_still_lead_to_the_app():
    c = client()
    for old in ("Wayfold.exe", "FoundersValley.exe"):
        for method in ("GET", "HEAD"):
            r = c.request(method, "/static/downloads/" + old, follow_redirects=False)
            assert (r.status_code, r.headers["location"]) == (301, "/static/downloads/Tinkerstead.exe"), (old, method)


def test_sitemap_lists_only_public_pages_and_robots_points_to_it():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    r = c.get("/sitemap.xml")
    assert r.status_code == 200 and "xml" in r.headers["content-type"]
    for hidden in ("/today", "/money", "/work", "/decide", "/account", "/owner", "/api/"):
        assert f"vercel.app{hidden}<" not in r.text
    for shown in ("/visit", "/valley", "/observatory"):
        assert f"vercel.app{shown}<" in r.text
    assert "Sitemap: " in c.get("/robots.txt").text


def test_share_tags_on_the_public_pages():
    import pathlib
    web = pathlib.Path(__file__).resolve().parent.parent / "web"
    for page in ("landing.html", "valley.html", "observatory.html"):
        html = (web / page).read_text(encoding="utf-8")
        for tag in ("og:title", "og:description", "og:image"):
            assert f'property="{tag}"' in html, (page, tag)


def test_an_impossible_number_in_a_body_is_a_422_not_a_crash():
    # -1e999 reads as infinity, which JSON cannot write back; the default error page used to fail with a 500
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/auth/login", content='{"email": "a@example.com", "password": -1e999}', headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    body = r.json()["detail"]
    assert isinstance(body, list) and all("input" not in item for item in body)


def test_recovery_code_screen_makes_people_save_it():
    import pathlib
    web = pathlib.Path(__file__).resolve().parent.parent / "web"
    html = (web / "login.html").read_text(encoding="utf-8")
    assert 'id="download-code"' in html and 'id="saved-ok"' in html
    assert 'id="saved" type="button" disabled' in html


def test_service_worker_keeps_only_public_files():
    import pathlib
    sw = (pathlib.Path(__file__).resolve().parent.parent / "web" / "sw.js").read_text(encoding="utf-8")
    assert "pathname==='/visit'" in sw and "startsWith('/static/')" in sw
    assert "/api/" not in sw and "/today" not in sw and "/money" not in sw


def test_privacy_notice_mentions_the_time_zone_cookie():
    import pathlib
    text = (pathlib.Path(__file__).resolve().parent.parent / "web" / "privacy.html").read_text(encoding="utf-8")
    assert "tk-tz" in text


def test_sign_in_page_has_a_small_create_account_link():
    import pathlib
    web = pathlib.Path(__file__).resolve().parent.parent / "web"
    html = (web / "login.html").read_text(encoding="utf-8")
    assert 'id="join" href="/login?new=1">Create account</a>' in html
    js = (web / "login.js").read_text(encoding="utf-8")
    assert "New accounts are closed on this site right now." in js


def test_the_site_calls_itself_tinkerstead_and_the_pc_connector_accepts_both_addresses():
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    for name in ("app/main.py", "app/visit.py", "web/landing.html", "web/observatory.html", "web/valley.html"):
        text = (root / name).read_text(encoding="utf-8")
        assert "https://tinkerstead.vercel.app" in text and "founders-valley-game" not in text, name
    connector = (root / "web/fv_connect.py").read_text(encoding="utf-8")
    assert 'ORIGINS = ["https://tinkerstead.vercel.app", "https://founders-valley-game.vercel.app"' in connector


def test_the_windows_app_opens_the_live_site():
    """The old copy of the site still answers, so nothing fails by itself when its address is left behind."""
    app = (ROOT / "desktop/founders_valley_app.py").read_text(encoding="utf-8")
    assert 'SITE = "https://founders-valley.riglaunchapp.com"' in app
    assert 'password.get(), [f"http://127.0.0.1:{LOCAL_PORT}", running["base"]])' in app  # or its connector refuses it
