"""The three optional site worlds (web/worlds.css): readable colours, complete tokens, loaded by the theme script, served."""
import re

from app.config import ROOT
from tests.test_launch import client, hosted_like  # noqa: F401

WEB = ROOT / "web"
WORLDS = {"cyberpunk": "Neon Rain", "steampunk": "Brass and Steam", "atomic": "Atomic Age"}


def tokens(css, selector_start):
    """The --name:value pairs of the first rule whose selector starts with the given text."""
    m = re.search(re.escape(selector_start) + r"\{(.*?)\}", css, re.S)
    assert m, selector_start
    return dict(re.findall(r"--([a-z-]+):([^;}]+)", m.group(1)))


def lum(hexc):
    h = hexc.strip().lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def worlds():
    css = (WEB / "worlds.css").read_text(encoding="utf-8")
    return css, {n: tokens(css, f"html:root[data-world={n}]") for n in WORLDS}


def test_every_world_text_pair_is_readable():
    _, w = worlds()
    for name, t in w.items():
        for text in ("ink", "dim", "accent", "good", "bad", "warn"):
            for ground in ("paper", "card"):
                assert ratio(t[text], t[ground]) >= 4.5, (name, text, ground, ratio(t[text], t[ground]))
        assert ratio(t["on-action"], t["action"]) >= 4.5, (name, "button", ratio(t["on-action"], t["action"]))
        assert ratio(t["ink"], t["sun"]) >= 4.5 and ratio(t["ink"], t["note"]) >= 4.5, name   # the highlighted strips
        assert ratio(t["edge"], t["card"]) >= 3, (name, "edge")                                 # borders are visible
        assert ratio(t["ink"], t["soft"]) >= 4.5, (name, "soft")


def test_every_world_sets_every_colour_token_the_site_uses():
    pages = (WEB / "pages.css").read_text(encoding="utf-8")
    base = tokens(pages, ":root")
    colour = {k for k, v in base.items() if v.strip().startswith("#")}
    _, w = worlds()
    for name, t in w.items():
        assert not (colour - set(t)), (name, sorted(colour - set(t)))
        for k, v in t.items():
            if v.strip().startswith("#"):
                assert re.fullmatch(r"#[0-9a-fA-F]{6}", v.strip()), (name, k, v)


def test_worlds_beat_the_dark_rules_and_use_no_outside_resources():
    css, _ = worlds()
    assert not re.search(r"url\(|@import|https?://", css.split("*/", 1)[1])
    for n in WORLDS:
        assert f"html:root[data-world={n}]" in css            # (0,2,1) wins over pages.css's dark rules
    # the plain-mode and reduced-motion switches never hide anything outside the cyberpunk scanlines
    assert not re.search(r"(^|\n)\s*:root\[data-plain\] body::after", css)


def test_theme_script_offers_the_worlds_and_remembers_only_a_name():
    js = (WEB / "theme.js").read_text(encoding="utf-8")
    for n, label in WORLDS.items():
        assert f"['{n}','{label}']" in js
    assert "'fv-world'" in js and "/static/worlds.css" in js
    assert "world-toggle" in js


def test_worlds_file_is_served(hosted_like):
    r = client().get("/static/worlds.css")
    assert r.status_code == 200 and "Neon Rain" in r.text
    assert "text/css" in r.headers["content-type"]
