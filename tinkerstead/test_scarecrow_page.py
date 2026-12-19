from tests.test_launch import client, hosted_like  # noqa: F401  (autouse fixture: accounts on)


def test_the_page_and_the_file_are_open_to_anyone():
    visitor = client()
    page = visitor.get("/scarecrow")
    assert page.status_code == 200 and "What gets past it" in page.text
    assert visitor.get("/static/scarecrow.py").status_code == 200
