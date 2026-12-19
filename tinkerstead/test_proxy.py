"""Behind a host's own load balancer (not Vercel) the visitor's address comes from the last forwarded entry,
and only when the server is told to trust it."""
from starlette.requests import Request

from app import auth


def request(forwarded=None):
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    return Request({"type": "http", "headers": headers, "client": ("10.0.0.9", 1234)})


def test_forwarded_header_is_ignored_unless_trusted(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("FV_TRUST_PROXY", raising=False)
    assert auth.client_ip(request("1.2.3.4")) == "10.0.0.9"


def test_trusted_proxy_uses_the_last_entry_so_a_made_up_first_one_does_nothing(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setenv("FV_TRUST_PROXY", "1")
    assert auth.client_ip(request("6.6.6.6, 203.0.113.7")) == "203.0.113.7"
    assert auth.client_ip(request()) == "10.0.0.9"
