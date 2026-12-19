"""Studio: builds websites with the person's own Claude Code through the connector. The page talks only to the connector."""
from pathlib import Path

from tests.test_launch import client, hosted_like  # noqa: F401

WEB = Path(__file__).resolve().parents[1] / "web"


def test_the_studio_page_may_reach_the_connector_and_show_its_sealed_preview(hosted_like):
    page = client().get("/studio")
    assert page.status_code == 200
    csp = page.headers["content-security-policy"]
    assert "connect-src 'self' http://127.0.0.1:4317" in csp and "frame-src http://127.0.0.1:* http://localhost:*" in csp
    assert "script-src 'self'" in csp and "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]


def test_the_studio_script_puts_only_plain_text_on_the_page():
    script = (WEB / "studio.js").read_text(encoding="utf-8")
    for bad in ("innerHTML", "insertAdjacentHTML", "eval(", "document.write"):
        assert bad not in script, bad
    assert "fetch(BRIDGE" in script and "/api/" not in script   # nothing here goes to the Tinkerstead server


def test_the_preview_frame_is_sandboxed_without_same_origin():
    html = (WEB / "studio.html").read_text(encoding="utf-8")
    assert 'sandbox="allow-scripts allow-forms allow-modals"' in html and "allow-same-origin" not in html
    assert html.index("/static/connect-origin.js") < html.index("/static/studio.js")


def test_studio_is_in_the_sitemap_and_is_public(hosted_like):
    c = client()
    assert c.get("/studio").status_code == 200
    assert "/studio" in c.get("/sitemap.xml").text
