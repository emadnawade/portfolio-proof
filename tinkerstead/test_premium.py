"""The front page's premium motion layer: built from free libraries, no outside scripts, images that exist, a still fallback."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_the_front_page_loads_its_own_motion_files_and_nothing_from_outside():
    html = (ROOT / "web/landing.html").read_text(encoding="utf-8")
    assert "/static/premium.js" in html and "/static/premium.css" in html
    assert not re.search(r"<script[^>]+src=\"https?://", html)   # the page's script-src is 'self'
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html)   # no inline script


def test_the_pictures_it_uses_exist_and_are_small():
    html = (ROOT / "web/landing.html").read_text(encoding="utf-8")
    shots = re.findall(r"/static/media/(cs-[a-z]+\.jpg)", html)
    assert len(set(shots)) == 6
    for name in set(shots):
        f = ROOT / "web/media" / name
        assert f.exists() and f.stat().st_size < 300_000, name


def test_the_motion_bundle_is_bounded_and_respects_reduced_motion():
    js = ROOT / "web/premium.js"
    assert js.exists() and js.stat().st_size < 250_000
    assert "prefers-reduced-motion" in js.read_text(encoding="utf-8")
    css = (ROOT / "web/premium.css").read_text(encoding="utf-8")
    assert "prefers-reduced-motion" in css and "data-plain" in css


def test_without_scripts_the_day_section_still_shows_a_picture_and_text():
    html = (ROOT / "web/landing.html").read_text(encoding="utf-8")
    day = html[html.index('id="cloudstead"'):html.index('id="places"')]
    assert 'class="px-shot s0"' in day and 'alt="Cloudstead at midday' in day
    assert "Fly around it in 3D" in day and "scenery for now" in day   # says plainly that the districts are not live data


# ---- every content page ---------------------------------------------------------------------------------------

APP_SCREENS = {"index", "island", "os", "world", "valley", "farm", "ide", "crew", "studio", "shed", "run", "blackbox", "ten",
               "observatory", "room", "seats", "live", "meet", "invoice", "landing", "office", "medyra"}   # medyra: a live dashboard like farm and live


def _pages():
    return {f.stem: f.read_text(encoding="utf-8") for f in (ROOT / "web").glob("*.html")}


def test_every_content_page_carries_the_motion_layer_and_nothing_from_outside():
    pages = _pages()
    content = {n: h for n, h in pages.items() if n not in APP_SCREENS}
    assert len(content) >= 30
    for name, html in content.items():
        assert '<body data-px="site"' in html or re.search(r'<body class="[^"]*" data-px="site">', html), name
        assert "/static/premium.css" in html and "/static/premium.js" in html, name
        assert not re.search(r"<script[^>]+src=\"https?://", html), name
        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html), name   # no inline script: the page's script-src is 'self'


def test_full_screen_apps_do_not_load_it():
    """Smooth scrolling would fight their own scrolling, canvases and controls."""
    for name, html in _pages().items():
        if name in APP_SCREENS - {"landing"}:
            assert "premium.js" not in html and 'data-px="site"' not in html, name


def test_hidden_state_is_only_ever_added_by_script_and_printing_shows_everything():
    css = (ROOT / "web/premium.css").read_text(encoding="utf-8")
    assert "html.px-js .px-rv" in css                      # without script nothing is hidden
    assert "@media print" in css and "prefers-reduced-motion" in css
    src = (ROOT / "tools/premium/premium.src.js").read_text(encoding="utf-8")
    assert "beforeprint" in src and "innerHeight" in src    # on-screen content is never hidden


# ---- the green layer ------------------------------------------------------------------------------------------

def test_every_plate_and_photo_the_green_layer_names_exists_and_is_small():
    import json
    plates = json.loads((ROOT / "web/media/garden/plates.json").read_text(encoding="utf-8"))
    assert len(plates) >= 8
    for slug, m in plates.items():
        f = ROOT / "web/media/garden" / f"{slug}.webp"
        assert f.exists() and f.stat().st_size < 300_000, slug
        assert m["w"] > 100 and m["h"] > 100
    html = (ROOT / "web/landing.html").read_text(encoding="utf-8")
    for name in set(re.findall(r"/static/media/garden/([a-z-]+\.jpg)", html)):
        f = ROOT / "web/media/garden" / name
        assert f.exists() and f.stat().st_size < 300_000, name
    css = (ROOT / "web/premium.css").read_text(encoding="utf-8")
    for name in set(re.findall(r"/static/media/garden/([a-z-]+\.webp)", css)):
        assert (ROOT / "web/media/garden" / name).exists(), name


def test_the_green_section_states_the_evidence_honestly_and_credits_its_sources():
    html = (ROOT / "web/landing.html").read_text(encoding="utf-8")
    sec = html[html.index('id="garden"'):html.index('id="why"')]
    assert "not medical advice" in sec and "not a treatment" in sec
    assert "have not held up" in sec                      # the green/blue creativity claims are NOT used as a reason
    assert "Haeckel" in sec and "Wikimedia Commons" in sec   # the plates are credited
    assert "one study" in sec                              # the 40-second result is called a hint
    assert not re.search(r"<script[^>]+src=\"https?://", html)


def test_the_3d_plant_loads_late_from_its_own_file_and_has_a_photo_fallback():
    js = ROOT / "web/garden3d.js"
    assert js.exists() and js.stat().st_size < 700_000
    src = (ROOT / "tools/premium/garden.src.js").read_text(encoding="utf-8")
    assert "IntersectionObserver" in src and "/static/garden3d.js" in src
    html = (ROOT / "web/landing.html").read_text(encoding="utf-8")
    assert 'class="px-gd-fallback"' in html and 'id="garden3d"' in html
    assert "garden3d.js" not in html                       # not fetched up front


def test_the_green_break_is_slow_breathing_and_never_collects_anything():
    src = (ROOT / "tools/premium/garden.src.js").read_text(encoding="utf-8")
    assert "Breathe in for 4, out for 6" in src and "fetch(" not in src and "localStorage" not in src
