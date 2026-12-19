"""Site Doctor: each check finds the problem it names, a clean page gives nothing, and the report always lists NOT CHECKED."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "sitedoctor"))
import doctor  # noqa: E402

BAD = """<!doctype html><html><head>
<script src="https://tracker.example.net/t.js"></script>
<script src="https://www.googletagmanager.com/gtm.js" async></script>
<meta name="robots" content="noindex">
</head><body>
<img src="logo.png">
<input type="text" id="email">
<button></button>
<a href="/x"><img src="arrow.png" alt="Go"></a>
<iframe src="https://maps.example.org/embed"></iframe>
<video src="a.mp4"></video>
<table><tr><td>Name</td></tr></table>
<a href="https://partner.example.com/" target="_blank">partner</a>
<h1>One</h1><h1>Two</h1>
</body></html>"""

GOOD = """<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width">
<title>Tea shop</title>
<meta name="description" content="Loose-leaf tea, shipped worldwide.">
<link rel="canonical" href="https://shop.example.com/">
<meta property="og:image" content="https://shop.example.com/og.png">
<script src="/app.js" defer></script></head><body>
<h1>Tea</h1>
<img src="logo.png" alt="Shop logo">
<label for="email">Email</label><input type="text" id="email">
<button>Send</button>
<a href="/cart">Cart</a>
<iframe src="/map.html" title="Map"></iframe>
<video src="a.mp4" controls></video>
<table><tr><th>Name</th></tr><tr><td>Tea</td></tr></table>
</body></html>"""

GOOD_HEADERS = {
    "Strict-Transport-Security": "max-age=31536000", "Content-Security-Policy": "default-src 'self'; frame-ancestors 'self'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin", "Server": "cloudflare",
}


def by(html, sev, host=""):
    return [t for s, t in doctor.check_html(html, host)["findings"] if s == sev]


def fixes(html, host=""):
    return by(html, "fix", host)


def test_each_planted_problem_is_found():
    text = " | ".join(fixes(BAD))
    assert "does not say what language" in text
    assert "No viewport" in text
    assert "image has no alt text: logo.png" in text
    assert "form input has no label: id=email" in text
    assert "button has no name" in text
    assert "iframe has no title" in text
    assert "video has no controls" in text
    assert "no header cells" in text
    assert "The page has no title" in text


def test_a_clean_page_gives_nothing_at_all():
    assert doctor.check_html(GOOD, "shop.example.com")["findings"] == []
    assert doctor.check_html(GOOD, "example.com")["third_party"] == []


def test_warnings_for_outside_hosts_render_blocking_and_new_tabs():
    r = doctor.check_html(BAD, "shop.example.com")
    warn = [t for s, t in r["findings"] if s == "warn"]
    info = [t for s, t in r["findings"] if s == "info"]
    assert r["third_party"] == ["maps.example.org", "tracker.example.net", "www.googletagmanager.com"]   # a plain link loads nothing
    assert any("outside host" in i for i in info)
    assert any("blocks the page" in w and "tracker.example.net" in w for w in warn)
    assert any("rel=noopener" in w for w in warn)


def test_search_and_sharing_basics_and_trackers():
    warn = " | ".join(by(BAD, "warn", "shop.example.com"))
    assert "No meta description" in warn and "No canonical" in warn and "No link-preview image" in warn
    assert "More than one h1" in warn and "noindex" in warn
    assert "Trackers load" in warn and "googletagmanager.com" in warn
    assert "tracker.example.net" not in warn.split("Trackers load")[1]      # unknown hosts are not called trackers
    assert "No h1" in " | ".join(by("<html lang=en><head><title>x</title></head><body></body></html>", "warn"))


def test_label_by_wrapping_and_aria_count_as_names():
    html = '<html lang="en"><head><meta name="viewport" content="width=device-width"><title>x</title></head><body><label>Phone <input type="tel"></label><input aria-label="Search"><a href="/x" title="Read more"></a></body></html>'
    assert fixes(html) == []


def test_headers():
    assert doctor.check_headers(GOOD_HEADERS, True) == []
    bad = " | ".join(t for _, t in doctor.check_headers({"Server": "nginx/1.18.0", "X-Powered-By": "Express 4"}, True))
    for need in ("Strict-Transport-Security", "Content-Security-Policy", "X-Content-Type-Options", "Referrer-Policy",
                 "framing", "software version in the server", "software version in the x-powered-by"):
        assert need in bad
    plain = doctor.check_headers(GOOD_HEADERS, False)
    assert plain[0][0] == "fix" and "plain http" in plain[0][1]
    assert not any("Strict-Transport" in t for _, t in plain)       # HSTS is only asked of https pages
    assert doctor.check_headers({k.lower(): v for k, v in GOOD_HEADERS.items()}, True) == []   # names are case-insensitive


def test_robots_and_sitemap():
    assert doctor.check_robots("User-agent: *\nDisallow: /admin\nSitemap: https://x/sitemap.xml", False) == []
    blocked = doctor.check_robots("User-agent: *\nDisallow: /", True)
    assert [s for s, _ in blocked] == ["warn"] and "blocks every crawler" in blocked[0][1]
    ai = doctor.check_robots("User-agent: GPTBot\nUser-agent: ClaudeBot\nDisallow: /\n\nUser-agent: *\nAllow: /", True)
    assert ai and ai[0][0] == "info" and "GPTBot" in ai[0][1] and "ClaudeBot" in ai[0][1]
    assert not any("every crawler" in t for _, t in ai)             # a bot's own group does not block everyone
    assert any("No sitemap" in t for _, t in doctor.check_robots(None, False))
    assert doctor.check_robots(None, True) == []


def test_report_always_lists_what_is_not_checked_in_every_format():
    res = doctor.check_html(GOOD)
    text = doctor.report(res, "page")
    assert "NOT CHECKED" in text and "colour contrast" in text and "real-user speed" in text and "not a legal check" in text
    assert "To fix: nothing found" in text
    assert "## NOT CHECKED" in doctor.report(res, "page", "md")
    j = json.loads(doctor.report(res, "page", "json"))
    assert j["not_checked"] == doctor.NOT_CHECKED and j["findings"] == []


def test_agent_prompt_lists_fix_and_warn_items_with_how_and_the_rules():
    res = doctor.check_html(BAD, "shop.example.com")
    p = doctor.agent_prompt(res, "shop.example.com")
    assert "do not add an accessibility overlay" in p and "do not delete content" in p
    assert "[fix] An image has no alt text: logo.png" in p and "How: Add short alt text" in p
    assert "[warn] No meta description" in p and "How: Add <meta name=\"description\"" in p
    assert "outside host(s)" not in p                               # info items are not sent to the agent
    assert "nothing to paste" in doctor.agent_prompt(doctor.check_html(GOOD), "x").lower()


def test_every_finding_kind_has_a_hint():
    # a finding with no hint would give the agent no guidance, so each kind the tool can produce must be covered
    samples = [t for _, t in doctor.check_html(BAD, "shop.example.com")["findings"] if not t.startswith("An iframe") or True]
    samples += [t for _, t in doctor.check_headers({}, False)] + [t for _, t in doctor.check_headers({"Server": "nginx/1.2"}, True)]
    samples += [t for _, t in doctor.check_robots("User-agent: *\nDisallow: /", False)]
    for t in samples:
        if "outside host" in t:
            continue
        assert doctor.hint_for(t), t


def test_only_http_and_https_are_fetched():
    with pytest.raises(ValueError):
        doctor.fetch("file:///etc/passwd")


def _serve(routes):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            hit = routes.get(self.path)
            code, body, hdr = hit if hit else (404, b"nope", {})
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            for k, v in hdr.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_url_mode_reads_one_page_headers_and_site_files_from_a_local_server():
    srv = _serve({"/": (200, GOOD.encode(), {"Server": "nginx/1.18.0"}),
                  "/robots.txt": (200, b"User-agent: *\nDisallow: /\n", {})})
    try:
        url = f"http://127.0.0.1:{srv.server_port}/"
        html, host = doctor.fetch(url)
        assert "Shop logo" in html and host.startswith("127.0.0.1")
        page = doctor.fetch_full(url)
        assert page["status"] == 200 and page["https"] is False and page["headers"]["Server"] == "nginx/1.18.0"
        files = doctor.site_files(url)
        assert any("blocks every crawler" in t for _, t in files) and any("No sitemap" in t for _, t in files)
        res = doctor.run(page["html"], page["host"], page["headers"], page["https"], files)
        sev = {s for s, _ in res["findings"]}
        assert "fix" in sev                                           # plain http is a fix
    finally:
        srv.shutdown()


def test_a_404_page_is_reported_not_raised():
    srv = _serve({})
    try:
        assert doctor.fetch_full(f"http://127.0.0.1:{srv.server_port}/missing")["status"] == 404
    finally:
        srv.shutdown()


def test_command_line_exit_codes_and_prompt(tmp_path, capsys):
    clean, dirty = tmp_path / "clean.html", tmp_path / "dirty.html"
    clean.write_text(GOOD, encoding="utf-8")
    dirty.write_text(BAD, encoding="utf-8")
    assert doctor.main([str(clean), "--fail-on", "warn"]) == 0
    assert doctor.main([str(dirty)]) == 0                             # no --fail-on: report only
    assert doctor.main([str(dirty), "--fail-on", "fix"]) == 1
    assert doctor.main([str(dirty), "--prompt"]) == 0 and "Site Doctor, an automated check" in capsys.readouterr().out
    assert doctor.main([]) == 2 and doctor.main([str(dirty), "--format", "xml"]) == 2
    assert doctor.main([str(dirty), "--url", "http://x"]) == 2
