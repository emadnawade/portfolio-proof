"""Blackbox is public, and its page may not open any connection: the logs it reads can hold secrets."""
from app.config import ROOT
from tests.test_launch import client, hosted_like  # noqa: F401  (hosted_like is a fixture)


def test_anyone_can_open_it_and_the_browser_is_told_to_send_nothing(hosted_like):
    answer = client().get("/blackbox")
    assert answer.status_code == 200
    policy = answer.headers["content-security-policy"]
    assert "connect-src 'none'" in policy and "form-action 'none'" in policy and "unsafe-inline" not in policy
    assert "/blackbox" in client().get("/sitemap.xml").text


def test_the_page_has_no_way_to_send_and_never_writes_log_text_as_markup():
    web = ROOT / "web"
    for name in ("blackbox.js", "blackbox-core.js", "blackbox-sample.js", "blackbox-packs.js"):
        code = (web / name).read_text(encoding="utf-8")
        for banned in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "innerHTML", "insertAdjacentHTML", "eval("):
            assert banned not in code, (name, banned)
    assert "connect-src 'none'" in (web / "blackbox.html").read_text(encoding="utf-8")
    assert 'style="' not in (web / "blackbox.html").read_text(encoding="utf-8")
