"""The AR/VR Office: public page, its own narrow permissions, nothing stored, and the files that make it work."""
import re

from app.config import ROOT
from tests.test_launch import client, hosted_like  # noqa: F401

WEB = ROOT / "web"


def test_the_office_is_public_and_listed(hosted_like):
    c = client()
    r = c.get("/office")
    assert r.status_code == 200
    assert 'id="scene"' in r.text
    assert "/office" in c.get("/sitemap.xml").text


def test_only_the_office_gets_camera_and_tunnel_access(hosted_like):
    c = client()
    office, other = c.get("/office").headers, c.get("/services").headers
    assert "camera=(self)" in office["permissions-policy"] and "xr-spatial-tracking=(self)" in office["permissions-policy"]
    assert "camera=()" in other["permissions-policy"]
    csp = office["content-security-policy"]
    assert "script-src 'self'" in csp                                   # no inline or outside script
    assert "https://*.trycloudflare.com" in csp and "http://127.0.0.1:4317" in csp
    assert "trycloudflare" not in other["content-security-policy"]
    assert "frame-ancestors 'none'" in csp
    assert office["referrer-policy"] == "no-referrer"


def test_the_page_loads_only_our_own_scripts():
    html = (WEB / "office.html").read_text(encoding="utf-8")
    srcs = re.findall(r'<script[^>]*src="([^"]+)"', html)
    assert srcs and all(s.startswith("/static/") for s in srcs)
    assert not re.search(r"<script(?![^>]*src=)", html)                 # no inline script
    for name in ("office-core.js", "office3d.js", "office.js", "office.css", "qrcode.js", "theme.js", "logo.svg"):
        assert (WEB / name).is_file(), name


def test_the_office_page_keeps_no_secrets_and_never_writes_markup():
    page = (WEB / "office.js").read_text(encoding="utf-8")
    assert "localStorage" not in page and "document.cookie" not in page
    assert "innerHTML" not in page and "eval(" not in page             # everything from the connector goes in as text
    assert "history.replaceState" in page                              # the secret after # is removed from the address bar
    scene = (ROOT / "tools" / "office" / "office3d.src.js").read_text(encoding="utf-8")
    assert "fetch(" not in scene and "innerHTML" not in scene           # the scene only draws; it never talks to anything
    assert "Tree" not in scene and "plant" not in scene.lower()        # no scenery: the background is the camera or plain paper


def test_the_scene_bundle_is_there_and_not_huge():
    size = (WEB / "office3d.js").stat().st_size
    assert 100_000 < size < 900_000


def test_the_office_says_what_it_does_not_do():
    html = (WEB / "office.html").read_text(encoding="utf-8")
    assert "not been tested on every device" in html
    assert "full access" in html or "cannot use full access" in html
    assert "Haeckel" not in html                                       # no borrowed scenery: the Office uses the Tinkerstead look


def test_the_office_uses_the_tinkerstead_colours_not_its_own():
    css = (WEB / "office.css").read_text(encoding="utf-8")
    pages = (WEB / "pages.css").read_text(encoding="utf-8")
    for token in ("#f3fbf4", "#12332c", "#c93f1a", "#10142a", "#ff8f66"):   # Clear Morning, pine, coral action, Moon Base
        assert token in css and token in pages, token
    assert "Pixelify Sans" in css and "Atkinson Hyperlegible" in css


def test_the_office_shows_energy_robots_and_models_without_unsafe_html():
    js = (WEB / "office.js").read_text(encoding="utf-8")
    scene = (ROOT / "tools" / "office" / "office3d.src.js").read_text(encoding="utf-8")
    html = (WEB / "office.html").read_text(encoding="utf-8")
    for word in ("energyLine", "paintHud", "loadModel", "pollModels", "sendModel"):
        assert word in js, word
    for word in ("makeBot", "syncBots", "showModel", "drawAgents"):
        assert word in scene, word
    assert 'data-board="stage"' in html and 'id="ov-hud"' in html and 'id="model-pick"' in html
    assert "innerHTML" not in js
    assert "ask(" in scene and "2000" in scene            # a headset check that hangs must not keep the buttons off


def test_fingers_run_on_the_device_and_the_places_are_kept_as_numbers_only():
    hands_js = (WEB / "hands.js").read_text(encoding="utf-8")
    scene = (ROOT / "tools" / "office" / "office3d.src.js").read_text(encoding="utf-8")
    html = (WEB / "office.html").read_text(encoding="utf-8")
    for name in ("vision_bundle.js", "vision_wasm_internal.js", "vision_wasm_internal.wasm", "hand_landmarker.task", "NOTICE.txt"):
        assert (WEB / "hands" / name).stat().st_size > 100, name
    assert "Apache License 2.0" in (WEB / "hands" / "NOTICE.txt").read_text(encoding="utf-8")
    # nothing is fetched from another website, and no camera picture is sent anywhere
    assert "http://" not in hands_js and "https://" not in hands_js.replace("https://www.apache.org", "")
    assert "XMLHttpRequest" not in hands_js and "sendBeacon" not in hands_js and "WebSocket" not in hands_js
    assert 'src="/static/hands.js"' in html and 'id="ov-fingers"' in html and 'id="hand-cv"' in html
    # headsets that track hands are asked for it, but it stays optional
    assert '"hand-tracking"' in scene
    # what is saved about the places is numbers under one key; no tokens or text
    assert scene.count("localStorage.setItem") == 1 and "ts-office-layout-v1" in scene
    assert "localStorage" not in (WEB / "office.js").read_text(encoding="utf-8")


def test_the_website_serves_the_finger_tracker_with_the_right_types_and_policy():
    c = client()
    page = c.get("/office")
    csp = page.headers["content-security-policy"]
    assert "script-src 'self' 'wasm-unsafe-eval'" in csp and "connect-src 'self' http://127.0.0.1:4317" in csp
    assert "camera=(self)" in page.headers["permissions-policy"]
    for path, kind in (("/static/hands.js", "javascript"), ("/static/hands/vision_bundle.js", "javascript"), ("/static/hands/vision_wasm_internal.js", "javascript")):
        r = c.get(path)
        assert r.status_code == 200 and kind in r.headers["content-type"], path
    head = c.head("/static/hands/vision_wasm_internal.wasm")
    assert head.status_code == 200 and "application/wasm" in head.headers["content-type"]
    # the other pages never get the wasm permission
    assert "wasm-unsafe-eval" not in c.get("/today").headers["content-security-policy"]
