"""Things that must hold before strangers arrive, on a server that is not the first public address."""
from app.config import ROOT
from tests.test_launch import client, hosted_like  # noqa: F401  (hosted_like is a fixture)

WEB = ROOT / "web"
FIRST = "https://tinkerstead.vercel.app"
OWN = "https://own.example"
PAGES = ("/welcome", "/valley", "/observatory", "/sitemap.xml", "/robots.txt")


def test_privacy_notice_has_one_contact_section_that_the_set_address_fills():
    page = (WEB / "privacy.html").read_text(encoding="utf-8")
    assert page.count("<h2>Contact</h2>") == 1 and page.count("data-contact") == 1
    assert "has not added a contact address" not in page and "before public launch" not in page


def test_share_pictures_and_sitemap_follow_the_address_of_this_server(hosted_like, monkeypatch):
    monkeypatch.setenv("FV_SITE_URL", OWN + "/")
    c = client()
    for path in PAGES:
        text = c.get(path).text
        assert OWN in text and FIRST not in text, path


def test_without_a_usable_address_nothing_changes(hosted_like, monkeypatch):
    c = client()
    for value in ("", "http://own.example", 'https://own.example"><script>'):
        monkeypatch.setenv("FV_SITE_URL", value)
        for path in PAGES:
            text = c.get(path).text
            assert FIRST in text and "own.example" not in text, (path, value)


def test_every_page_that_shows_the_connector_command_can_name_this_address():
    for name, script in (("farm", "farm.js"), ("crew", "crew.js"), ("ide", "ide.js")):
        page = (WEB / f"{name}.html").read_text(encoding="utf-8")
        assert page.index("/static/connect-origin.js") < page.index(f"/static/{script}"), name


def test_the_connector_still_trusts_no_extra_address_by_itself():
    connector = (WEB / "fv_connect.py").read_text(encoding="utf-8")
    assert "riglaunchapp" not in connector
