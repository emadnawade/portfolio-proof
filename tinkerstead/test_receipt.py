"""The Work Receipt prototype page: served, no inline script, pasted text never becomes markup."""
import re

from app.config import ROOT
from tests.test_launch import client, hosted_like  # noqa: F401

WEB = ROOT / "web"


def test_the_receipt_page_and_its_files_are_served(hosted_like):
    c = client()
    page = c.get("/static/receipt.html")
    assert page.status_code == 200 and "Work Receipt" in page.text
    for f in ("receipt-core.js", "receipt.js", "receipt.css"):
        assert c.get("/static/" + f).status_code == 200, f


def test_the_receipt_page_has_no_inline_script_and_never_writes_markup():
    html = (WEB / "receipt.html").read_text(encoding="utf-8")
    assert not re.search(r"<script(?![^>]*\bsrc=)", html)          # CSP allows only own files
    assert not re.search(r"\son[a-z]+\s*=", html)                   # no inline handlers
    for f in ("receipt.js", "receipt-core.js"):
        code = (WEB / f).read_text(encoding="utf-8")
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|new Function", code), f
    assert not re.search(r"fetch\(|XMLHttpRequest|localStorage|sendBeacon", (WEB / "receipt.js").read_text(encoding="utf-8"))   # nothing sent or stored
