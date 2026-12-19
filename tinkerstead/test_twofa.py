"""Two-step sign-in and the common-password rule."""
import base64
import time

import pytest

from app import db, twofa
from tests.test_launch import PASSWORD, client, hosted_like  # noqa: F401  (hosted_like is a fixture)


@pytest.fixture(autouse=True)
def a_server_key(monkeypatch):
    monkeypatch.setenv("FV_SECRET_KEY", "a-long-key-used-only-by-these-tests-0123456789")


def test_codes_match_the_published_values():
    """RFC 6238, appendix B, SHA-1 rows."""
    secret = b"12345678901234567890"
    for seconds, want in ((59, "94287082"), (1111111109, "07081804"), (1111111111, "14050471"),
                          (1234567890, "89005924"), (2000000000, "69279037"), (20000000000, "65353130")):
        assert twofa.code_at(secret, seconds // 30, 8) == want


def now_code(secret: str, offset: int = 0) -> str:
    return twofa.code_at(base64.b32decode(secret), int(time.time()) // 30 + offset)


def switched_on(email="a@example.com"):
    a = client(email)
    made = a.post("/api/auth/2fa/start", json={"password": PASSWORD}).json()
    assert made["qr"].startswith("data:image/svg+xml")
    r = a.post("/api/auth/2fa/confirm", json={"code": now_code(made["secret"], -1)})
    assert r.status_code == 200, r.text
    return a, made["secret"], r.json()["recovery_code"]


def login(email="a@example.com", **extra):
    return client().post("/api/auth/login", json={"email": email, "password": PASSWORD, **extra})


def test_a_password_alone_no_longer_opens_it_and_a_code_works_once():
    old = client()
    a, secret, _ = switched_on()
    assert a.get("/api/auth/2fa").json()["on"] is True
    r = login()
    assert r.status_code == 401 and "authenticator" in r.json()["detail"] and "fv_session" not in r.cookies
    code = now_code(secret)
    assert login(code=code).status_code == 200
    assert login(code=code).status_code == 401  # used already
    with db.connect() as c:
        kept = c.one("SELECT secret FROM twofa")[0]
    assert secret not in kept and secret not in a.get("/api/auth/export").text


def test_without_the_password_nothing_says_two_step_is_on():
    switched_on()
    r = client().post("/api/auth/login", json={"email": "a@example.com", "password": "not-the-password"})
    assert r.status_code == 401 and "authenticator" not in r.json()["detail"]


def test_switching_on_signs_other_devices_out():
    first = client("a@example.com")
    other = client()
    assert other.post("/api/auth/login", json={"email": "a@example.com", "password": PASSWORD}).status_code == 200
    made = first.post("/api/auth/2fa/start", json={"password": PASSWORD}).json()
    assert first.post("/api/auth/2fa/confirm", json={"code": now_code(made["secret"])}).status_code == 200
    assert other.get("/api/bets").status_code == 401 and first.get("/api/bets").status_code == 200


def test_five_wrong_codes_lock_it_even_for_the_right_one():
    _, secret, _ = switched_on()
    right = {now_code(secret, d) for d in (-1, 0, 1)}
    wrong = [f"{n:06d}" for n in range(20) if f"{n:06d}" not in right][:5]
    assert [login(code=w).status_code for w in wrong] == [401] * 5
    assert login(code=now_code(secret)).status_code == 429


def test_the_recovery_code_gets_the_owner_back_in():
    _, _, recovery = switched_on()
    fresh = client()
    r = fresh.post("/api/auth/recover", json={"email": "a@example.com", "recovery_code": recovery, "new_password": "another-long-pass-1"})
    assert r.status_code == 200
    assert client().post("/api/auth/login", json={"email": "a@example.com", "password": "another-long-pass-1"}).status_code == 200


def test_turning_it_off_needs_password_and_code():
    a, secret, _ = switched_on()
    assert a.post("/api/auth/2fa/off", json={"password": PASSWORD, "code": ""}).status_code == 401
    assert a.post("/api/auth/2fa/off", json={"password": "wrong-password", "code": now_code(secret)}).status_code == 403
    assert a.post("/api/auth/2fa/off", json={"password": PASSWORD, "code": now_code(secret)}).status_code == 200
    assert login().status_code == 200


def test_very_common_passwords_are_refused_for_new_ones_only():
    for bad in ("password123", "PASSWORD1234", "1234567890", "aaaaaaaaaaaa", "abababababab"):
        r = client().post("/api/auth/register", json={"email": "x@example.com", "password": bad})
        assert r.status_code == 400, bad
    # someone who chose one before the rule can still sign in
    from app import auth

    client("old@example.com")
    with db.connect() as c:
        c.execute("UPDATE users SET pw_hash = ? WHERE email = ?", (auth.hash_password("password123"), "old@example.com"))
    assert client().post("/api/auth/login", json={"email": "old@example.com", "password": "password123"}).status_code == 200
