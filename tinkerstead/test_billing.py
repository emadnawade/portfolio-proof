"""AI limits, buying a plan (only Razorpay's signed notice switches one on), and using your own AI key."""
import hashlib
import hmac
import json
import time
from dataclasses import replace

import pytest

from app import billing, db, meter, nvidia, plans
from app.config import settings
from tests.test_launch import PASSWORD, client, hosted_like  # noqa: F401  (hosted_like is a fixture)

HOOK_SECRET = "webhook-secret-only-in-tests"
OWN_KEY = "nvapi-" + "k" * 40


@pytest.fixture(autouse=True)
def ai(hosted_like, monkeypatch):  # after hosted_like, which switches the AI off
    """A fake NVIDIA: records where each request went and with which key."""
    sent = []

    def post(base, key, payload):
        sent.append({"base": base, "key": key, "model": payload["model"]})
        return {"choices": [{"message": {"content": "stub"}}], "usage": {"total_tokens": 100}}

    monkeypatch.setattr(nvidia, "_post", post)
    monkeypatch.setattr(settings.__class__, "ai_provider", property(lambda self: "nvidia"))
    monkeypatch.setattr(meter, "settings", replace(settings, nvidia_api_key="server-key"))
    for name in ("FV_PLANS", "FV_PLANS_SINCE", "RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET",
                 "FV_PAID_AI_BASE_URL", "FV_PAID_AI_KEY", "FV_PAID_AI_MODEL", "FV_AI_PER_MINUTE", "FV_AI_DAILY",
                 "FV_AI_TOKENS_DAY", "FV_AI_GLOBAL_DAILY", "FV_SITE_URL", "FV_ALERT_WEBHOOK"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FV_SECRET_KEY", "a-long-key-used-only-by-these-tests-0123456789")
    return sent


def hold_the_clock(monkeypatch):
    """Keep every request inside one minute, so a slow database cannot start a new window half way."""
    fixed = float(int(time.time()) // 60 * 60 + 5)
    monkeypatch.setattr(time, "time", lambda: fixed)


def chat(c):
    return c.post("/api/ai/chat", json={"message": "hi"})


def selling(monkeypatch, since=1):
    monkeypatch.setenv("FV_PLANS", "1")
    monkeypatch.setenv("FV_PLANS_SINCE", str(since))
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_x")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "secret")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", HOOK_SECRET)
    monkeypatch.setenv("FV_PAID_AI_BASE_URL", "https://paid.example.com/v1")
    monkeypatch.setenv("FV_PAID_AI_KEY", "paid-key")
    monkeypatch.setenv("FV_PAID_AI_MODEL", "paid-model")
    links = []

    def create(body):
        links.append(body)
        return {"id": f"plink_{len(links)}", "short_url": f"https://rzp.io/i/{len(links)}"}

    monkeypatch.setattr(billing, "_create_link", create)
    return links


def notice(body, link_n=-1, paid=None, event="payment_link.paid", secret=HOOK_SECRET, currency="INR"):
    link = body[link_n]
    raw = json.dumps({"event": event, "payload": {"payment_link": {"entity": {
        "id": f"plink_{body.index(link) + 1}", "reference_id": link["reference_id"], "status": "paid",
        "amount_paid": link["amount"] if paid is None else paid, "currency": currency}}}}).encode()
    signature = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client().post("/api/public/razorpay", content=raw,
                         headers={"x-razorpay-signature": signature, "content-type": "application/json"})


def test_requests_a_minute_are_limited_without_using_up_the_day(monkeypatch):
    hold_the_clock(monkeypatch)
    monkeypatch.setenv("FV_AI_PER_MINUTE", "3")
    a = client("a@example.com")
    assert [chat(a).status_code for _ in range(3)] == [200, 200, 200]
    r = chat(a)
    assert r.status_code == 429 and r.headers["x-fv-limit"] == "minute" and "Wait a minute" in r.json()["detail"]
    with db.connect() as c:
        used = [n for name, n in c.all("SELECT name, n FROM counters") if name.startswith("ai:u_")]
    assert used == [3]  # the refused one was not charged to the day


def test_the_day_is_limited_by_requests_and_by_tokens(monkeypatch, ai):
    monkeypatch.setenv("FV_AI_PER_MINUTE", "50")
    monkeypatch.setenv("FV_AI_DAILY", "2")
    a = client("a@example.com")
    assert [chat(a).status_code for _ in range(2)] == [200, 200]
    assert chat(a).headers["x-fv-limit"] == "daily"
    monkeypatch.setenv("FV_AI_DAILY", "50")
    monkeypatch.setenv("FV_AI_TOKENS_DAY", "250")
    b = client("b@example.com")
    assert [chat(b).status_code for _ in range(3)] == [200, 200, 200]  # 0, 100, 200 used when each was asked
    r = chat(b)
    assert r.status_code == 429 and r.headers["x-fv-limit"] == "tokens"
    assert meter.month_tokens()["trial"] == 500 and len(ai) == 5


def test_the_free_tier_has_a_daily_total_for_everyone(monkeypatch):
    monkeypatch.setenv("FV_AI_GLOBAL_DAILY", "2")
    a, b = client("a@example.com"), client("b@example.com")
    assert chat(a).status_code == 200 and chat(b).status_code == 200
    assert chat(a).headers["x-fv-limit"] == "everyone"


def test_nothing_is_sold_until_everything_is_set(monkeypatch):
    a = client("a@example.com")
    assert client().get("/api/public/plans").json()["buy_online"] is False
    assert a.post("/api/billing/checkout", json={"tier": "pro", "mode": "once"}).status_code == 400
    selling(monkeypatch)
    assert client().get("/api/public/plans").json()["buy_online"] is True
    monkeypatch.delenv("FV_PAID_AI_KEY")  # paid plans never run on the free trial
    assert client().get("/api/public/plans").json()["buy_online"] is False
    assert any("paid AI host" in m for m in billing.missing())


def test_checkout_sends_razorpay_no_personal_details(monkeypatch):
    links = selling(monkeypatch)
    monkeypatch.setenv("FV_SITE_URL", "https://valley.example")
    a = client("a@example.com")
    r = a.post("/api/billing/checkout", json={"tier": "pro", "mode": "once"})
    assert r.status_code == 200 and r.json()["url"] == "https://rzp.io/i/1"
    body = links[0]
    assert body["amount"] == 29900 and body["currency"] == "INR" and len(body["reference_id"]) <= 40
    assert body["callback_url"] == "https://valley.example/pricing?paid=1" and body["callback_method"] == "get"
    assert "example.com" not in json.dumps(body) and "customer" not in body
    assert a.post("/api/billing/checkout", json={"tier": "gold", "mode": "once"}).status_code == 400
    assert a.post("/api/billing/checkout", json={"tier": "pro", "period": "year", "mode": "once"}).status_code == 400
    assert client().post("/api/billing/checkout", json={"tier": "pro", "mode": "once"}).status_code == 401


def test_only_a_signed_matching_notice_switches_a_plan_on(monkeypatch):
    links = selling(monkeypatch)
    a = client("a@example.com")
    a.post("/api/billing/checkout", json={"tier": "pro", "mode": "once"})
    assert a.get("/api/plan").json()["plan"] == "free"  # coming back from the payment page changes nothing
    assert notice(links, secret="wrong").status_code == 400
    assert notice(links, paid=100).status_code == 200 and a.get("/api/plan").json()["plan"] == "free"
    assert notice(links, currency="USD").status_code == 200 and a.get("/api/plan").json()["plan"] == "free"
    assert notice(links, event="payment_link.cancelled").status_code == 200
    assert a.get("/api/plan").json()["plan"] == "free"
    assert notice(links).status_code == 200
    plan = a.get("/api/plan").json()
    assert plan["plan"] == "pro" and plan["limits"]["ai"] == 200 and 30 < (plan["until"] - time.time()) / 86400 <= 31
    assert notice(links).status_code == 200  # Razorpay may send it twice
    assert a.get("/api/plan").json()["until"] == plan["until"]


def test_upgrading_keeps_the_value_and_downgrading_is_refused(monkeypatch):
    links = selling(monkeypatch)
    a = client("a@example.com")
    a.post("/api/billing/checkout", json={"tier": "plus", "mode": "once"})
    notice(links)
    a.post("/api/billing/checkout", json={"tier": "max", "mode": "once"})
    notice(links)
    plan = a.get("/api/plan").json()
    days = (plan["until"] - time.time()) / 86400
    assert plan["plan"] == "max" and 31 + 31 * 99 / 699 - 0.1 < days <= 31 + 31 * 99 / 699 + 0.1
    r = a.post("/api/billing/checkout", json={"tier": "plus", "mode": "once"})
    assert r.status_code == 400 and "Max" in r.json()["detail"]
    a.post("/api/billing/checkout", json={"tier": "max", "mode": "once"})
    notice(links)
    assert (a.get("/api/plan").json()["until"] - plan["until"]) / 86400 == pytest.approx(31, abs=0.1)  # renewed early


def test_paid_plans_use_the_paid_host_and_free_ones_do_not(monkeypatch, ai):
    links = selling(monkeypatch)
    free, paying = client("free@example.com"), client("paying@example.com")
    paying.post("/api/billing/checkout", json={"tier": "plus", "mode": "once"})
    notice(links)
    chat(free)
    chat(paying)
    assert ai[0] == {"base": settings.nvidia_base_url, "key": "server-key", "model": settings.nvidia_model}
    assert ai[1] == {"base": "https://paid.example.com/v1", "key": "paid-key", "model": "paid-model"}
    assert meter.month_tokens() == {"trial": 100, "paid": 100, "own": 0}


def test_your_own_key_is_encrypted_used_and_not_counted(monkeypatch, ai):
    hold_the_clock(monkeypatch)
    monkeypatch.setenv("FV_AI_DAILY", "1")
    monkeypatch.setenv("FV_AI_PER_MINUTE", "50")
    a = client("a@example.com")
    assert a.put("/api/ai-key", json={"key": "not-a-key-at-all-000000000"}).status_code == 400
    r = a.put("/api/ai-key", json={"key": OWN_KEY})
    assert r.status_code == 200 and r.json() == {"has": True, "ends": "kkkk", "possible": True}
    assert OWN_KEY not in r.text
    ai.clear()
    assert [chat(a).status_code for _ in range(3)] == [200, 200, 200]  # past the free daily limit
    assert all(s["key"] == OWN_KEY and s["base"] == meter.NVIDIA for s in ai)
    with db.connect() as c:
        assert all(OWN_KEY not in row[0] for row in c.all("SELECT body FROM docs"))
    exported = a.get("/api/auth/export").text
    assert OWN_KEY not in exported and "not exported" in exported
    monkeypatch.setenv("FV_AI_PER_MINUTE", "1")
    assert chat(a).headers["x-fv-limit"] == "minute"  # still protects the server
    assert a.delete("/api/ai-key").json()["has"] is False
    monkeypatch.setenv("FV_AI_PER_MINUTE", "50")
    ai.clear()
    chat(a)
    assert ai[0]["key"] == "server-key"


def test_a_key_nvidia_refuses_is_not_saved(monkeypatch):
    import urllib.error

    def refuse(base, key, payload):
        raise urllib.error.HTTPError(base, 401, "no", {}, None)

    monkeypatch.setattr(nvidia, "_post", refuse)
    a = client("a@example.com")
    r = a.put("/api/ai-key", json={"key": OWN_KEY})
    assert r.status_code == 400 and a.get("/api/ai-key").json()["has"] is False


def test_owner_sees_money_and_tokens_and_deleting_keeps_only_the_books(monkeypatch):
    links = selling(monkeypatch)
    monkeypatch.setenv("FV_OWNER_KEY", "owner-key-used-only-in-tests-0123456789")
    monkeypatch.setenv("FV_AI_PRICE_PER_M", "18")
    a, boss = client("a@example.com"), client("boss@example.com")
    a.post("/api/billing/checkout", json={"tier": "pro", "mode": "once"})
    notice(links)
    chat(a)
    boss.headers["X-Owner-Key"] = "owner-key-used-only-in-tests-0123456789"
    got = boss.get("/api/owner").json()["billing"]
    assert got["ready"] is True and got["missing"] == [] and got["received_paise"] == 29900
    assert got["tokens"]["paid"] == 100 and got["paid_ai_cost_rupees"] == round(100 * 18 / 1_000_000, 2)
    assert got["payments"][0]["email"] == "a@example.com" and got["payments"][0]["status"] == "paid"
    assert a.get("/api/auth/export").json()["payments"][0]["rupees"] == 299
    assert a.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    with db.connect() as c:
        assert c.one("SELECT user_id, status FROM pay_orders")[0] == "deleted"
        assert c.one("SELECT COUNT(*) FROM plan_tiers")[0] == 0
    assert boss.post("/api/owner/plan", json={"email": "boss@example.com", "days": 31, "tier": "gold"}).status_code == 400
    assert boss.post("/api/owner/plan", json={"email": "boss@example.com", "days": 31, "tier": "max"}).status_code == 200
    monkeypatch.setenv("FV_PLANS", "1")
    assert boss.get("/api/plan").json()["plan"] == "max"


@pytest.fixture
def razorpay(monkeypatch):
    """A fake Razorpay subscriptions API."""
    calls = []

    def call(url, body):
        calls.append((url, body))
        if url.endswith("/plans"):
            return {"id": f"plan_{sum(u.endswith('/plans') for u, _ in calls):014d}"}
        if url.endswith("/subscriptions"):
            n = sum(u.endswith("/subscriptions") for u, _ in calls)
            return {"id": f"sub_{n:014d}", "short_url": f"https://rzp.io/i/s{n}"}
        return {"id": url.split("/")[-2], "status": "cancelled"}

    selling(monkeypatch)
    monkeypatch.setattr(billing, "_call", call)
    return calls


def event(name, sub_n, pay_id="", amount=0, days=30):
    payload = {"subscription": {"entity": {"id": f"sub_{sub_n:014d}", "current_end": int(time.time()) + days * 86400}}}
    if pay_id:
        payload["payment"] = {"entity": {"id": pay_id, "amount": amount, "currency": "INR"}}
    raw = json.dumps({"event": name, "payload": payload}).encode()
    signature = hmac.new(HOOK_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    r = client().post("/api/public/razorpay", content=raw, headers={"x-razorpay-signature": signature, "content-type": "application/json"})
    assert r.status_code == 200, r.text


def cancels(calls):
    return [(url.split("/")[-2], body["cancel_at_cycle_end"]) for url, body in calls if url.endswith("/cancel")]


def test_a_subscription_switches_on_when_charged_and_renews_once_per_payment(razorpay):
    a = client("a@example.com")
    assert a.post("/api/billing/checkout", json={"tier": "pro"}).json()["url"] == "https://rzp.io/i/s1"
    plan_call, sub_call = razorpay
    assert plan_call[1]["period"] == "monthly" and plan_call[1]["item"]["amount"] == 29900
    assert sub_call[1]["total_count"] == 60 and "example.com" not in json.dumps(sub_call[1])
    assert a.get("/api/plan").json()["plan"] == "free"
    event("subscription.activated", 1)
    assert a.get("/api/plan").json()["plan"] == "free"  # only a charge gives the plan
    event("subscription.charged", 1, "pay_1", 100)
    assert a.get("/api/plan").json()["plan"] == "free"  # too little
    event("subscription.charged", 1, "pay_2", 29900)
    plan = a.get("/api/plan").json()
    assert plan["plan"] == "pro" and (plan["until"] - time.time()) / 86400 == pytest.approx(33, abs=0.1)  # 30 days + 3 grace
    event("subscription.charged", 1, "pay_2", 29900, days=90)  # the same payment again
    assert a.get("/api/plan").json()["until"] == plan["until"]
    event("subscription.charged", 1, "pay_3", 29900, days=60)
    assert (a.get("/api/plan").json()["until"] - time.time()) / 86400 == pytest.approx(63, abs=0.1)
    mine = a.get("/api/billing").json()
    assert mine["subscription"]["status"] == "active" and [x["paise"] for x in mine["payments"]] == [29900, 29900]
    assert a.post("/api/billing/checkout", json={"tier": "pro"}).status_code == 400  # already running
    assert a.post("/api/billing/checkout", json={"tier": "plus"}).status_code == 400  # a lower plan than the paid one
    assert [u for u, _ in razorpay if u.endswith("/plans")].__len__() == 1  # the Razorpay plan is made once per price


def test_cancelling_keeps_the_paid_time_and_upgrading_stops_the_old_one(razorpay):
    a = client("a@example.com")
    a.post("/api/billing/checkout", json={"tier": "plus"})
    event("subscription.charged", 1, "pay_1", 9900)
    a.post("/api/billing/checkout", json={"tier": "max"})
    assert cancels(razorpay) == []  # nothing stops until the new one is paid
    event("subscription.charged", 2, "pay_2", 69900)
    assert cancels(razorpay) == [("sub_00000000000001", False)]
    plan = a.get("/api/plan").json()
    assert plan["plan"] == "max" and (plan["until"] - time.time()) / 86400 == pytest.approx(33 + 33 * 99 / 699, abs=0.2)
    assert a.post("/api/billing/checkout", json={"tier": "plus"}).status_code == 400  # no downgrade while paid
    r = a.post("/api/billing/cancel")
    assert r.status_code == 200 and r.json()["subscription"]["status"] == "cancel_scheduled"
    assert cancels(razorpay)[-1] == ("sub_00000000000002", True)
    assert a.get("/api/plan").json()["until"] == plan["until"]  # paid time is kept
    event("subscription.activated", 2)
    assert a.get("/api/billing").json()["subscription"]["status"] == "cancel_scheduled"
    event("subscription.cancelled", 2)
    assert a.get("/api/billing").json()["subscription"] is None
    assert a.post("/api/billing/cancel").status_code == 400


def test_deleting_the_account_stops_charges_first(razorpay, monkeypatch):
    a = client("a@example.com")
    a.post("/api/billing/checkout", json={"tier": "pro"})
    event("subscription.charged", 1, "pay_1", 29900)

    def broken(url, body):
        from fastapi import HTTPException

        raise HTTPException(502, "down")

    working = billing._call
    monkeypatch.setattr(billing, "_call", broken)
    r = a.post("/api/auth/delete-account", json={"password": PASSWORD})
    assert r.status_code == 502 and "not deleted" in r.json()["detail"] and a.get("/api/plan").status_code == 200
    monkeypatch.setattr(billing, "_call", working)
    assert a.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    assert cancels(razorpay) == [("sub_00000000000001", False)]
    event("subscription.charged", 1, "pay_9", 29900)  # a late charge on a gone account is stopped again
    assert cancels(razorpay)[-1] == ("sub_00000000000001", False)
    with db.connect() as c:
        assert c.one("SELECT user_id FROM subs")[0] == "deleted" and c.one("SELECT COUNT(*) FROM plans")[0] == 0
