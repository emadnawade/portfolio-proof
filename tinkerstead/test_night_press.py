"""Today, Work and Money load the hover and pressed styles for buttons and links."""
from tests.test_launch import client, hosted_like  # noqa: F401  (hosted_like is a fixture)


def test_the_three_pages_load_the_press_styles(hosted_like):  # noqa: F811
    c = client("press@example.com")
    for path in ("/today", "/work", "/money"):
        page = c.get(path)
        assert page.status_code == 200, path
        assert "/static/press.css" in page.text, path


def test_hover_is_for_a_mouse_and_leaves_keyboard_focus_alone(hosted_like):  # noqa: F811
    r = client().get("/static/press.css")
    assert r.status_code == 200
    css = r.text
    assert "@media (hover:hover) and (pointer:fine)" in css
    assert ":active" in css
    assert ":focus" not in css
    assert "transition" not in css and "animation" not in css
