"""The island page: public, may use the microphone only when someone presses Speak, and its rooms may be framed only by our own pages."""
import re
from pathlib import Path

from app.config import ROOT
from tests.test_launch import client, hosted_like  # noqa: F401


def test_the_island_is_public_and_listed(hosted_like):
    c = client()
    r = c.get("/island")
    assert r.status_code == 200
    assert 'id="scene"' in r.text
    assert "/island" in c.get("/sitemap.xml").text


def test_only_the_island_may_listen_and_show_model_textures(hosted_like):
    c = client()
    island, other = c.get("/island").headers, c.get("/services").headers
    assert "microphone=(self)" in island["permissions-policy"]
    assert "microphone=()" in other["permissions-policy"]          # nowhere else
    assert "blob:" in island["content-security-policy"]
    assert "blob:" not in other["content-security-policy"]
    assert "script-src 'self'" in island["content-security-policy"]   # still no inline or outside script
    assert "http://127.0.0.1:4317" in island["content-security-policy"]   # to show what Claude Code does, once the person has paired it
    assert "http://127.0.0.1:4317" not in other["content-security-policy"]


def test_the_room_pages_may_be_framed_by_our_own_pages_only(hosted_like):
    c = client()
    for path in ("/today", "/money", "/work", "/brain", "/crew", "/studio"):
        h = c.get(path, follow_redirects=False).headers
        assert "frame-ancestors 'self'" in h["content-security-policy"], path
        assert h["x-frame-options"] == "SAMEORIGIN", path
    for path in ("/services", "/island", "/welcome", "/farm"):   # Farm shows a page from the person's own computer, so it is never framed
        h = c.get(path, follow_redirects=False).headers
        assert "frame-ancestors 'none'" in h["content-security-policy"], path
        assert h["x-frame-options"] == "DENY", path


def test_the_model_and_poster_are_small_enough_for_a_phone():
    glb = ROOT / "web/media/island.glb"
    assert glb.exists() and glb.stat().st_size < 9_000_000
    assert (ROOT / "web/media/island-poster.jpg").stat().st_size < 600_000
    assert (ROOT / "web/island3d.js").stat().st_size < 900_000


def test_the_page_puts_no_inline_script_in_the_html():
    html = (ROOT / "web/island.html").read_text(encoding="utf-8")
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html)


def _glb_json():
    import json
    import struct
    d = (ROOT / "web/media/island.glb").read_bytes()
    n = struct.unpack("<I", d[12:16])[0]
    return json.loads(d[20:20 + n])


def test_the_model_has_the_parts_the_page_animates():
    """The page finds things by name: smoke anchors, turbines, the crane, movers with a travel distance, cruising airships, rooms."""
    names = [n.get("name", "") for n in _glb_json()["nodes"]]
    for rx in (r"^room_(today|brain|money|work|farm|studio|crew)$", r"^anchor_smoke_fac_a_0$", r"^turbine_5$", r"^slew_0$", r"^cruise_1$", r"^float_11$"):
        assert any(re.match(rx, n) for n in names), rx
    movers = [n for n in _glb_json()["nodes"] if n.get("name", "").startswith("mover_") and "extras" in n]
    assert len(movers) >= 8   # trucks, crates and crane trolleys; their parts are children and carry no extras
    for m in movers:
        ex = m["extras"]
        assert ex.get("travel", 0) > 0 and ex.get("speed", 0) > 0, m["name"]
    assert sum(1 for n in names if n.startswith("anchor_smoke_")) >= 4


def test_the_big_screen_mode_is_in_the_page():
    html = (ROOT / "web/island.html").read_text(encoding="utf-8")
    for ident in ("wallbtn", "wall-tiles", "wall-clock", "wall-pause", "wall-exit", "wall-full"):
        assert f'id="{ident}"' in html, ident
    js = (ROOT / "web/island.js").read_text(encoding="utf-8")
    assert "wakeLock" in js and 'params.get("wall")' in js and "focusZone" in js
    # the districts are scenery, and the board says so rather than implying live data
    assert '"Scenery"' in js
    css = (ROOT / "web/island.css").read_text(encoding="utf-8")
    assert "body[data-wall=on]" in css
