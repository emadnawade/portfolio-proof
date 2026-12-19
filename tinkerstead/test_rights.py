"""Late-payment rights (MSMED Act) and GST set-aside: the arithmetic, who is covered, and what the founder sees."""
from datetime import date, timedelta

from app import gstdue, money, msme
from tests.test_books import SELLER, day, founder, make
from tests.test_launch import client, hosted_like  # noqa: F401  (hosted_like is a fixture)

COVERED = {"udyam": "UDYAM-MH-26-0123456", "msme": "micro", "activity": "services", "udyam_since": "2024-01-01"}
P = 1_00_000_00  # one lakh rupees, in paise


def inv(issued, due, payments=()):
    return {"status": "issued", "issued": issued, "due": due, "payments": [{"date": d, "amount": a} for d, a in payments]}


def test_who_is_covered():
    assert msme.why_not(COVERED) == ""
    for change, word in (({"udyam": ""}, "Udyam registration"), ({"msme": "medium"}, "Medium"), ({"msme": ""}, "micro or a small"),
                         ({"activity": "trading"}, "traders"), ({"udyam_since": ""}, "date")):
        assert word in msme.why_not({**COVERED, **change}), change
    assert msme.covers(COVERED, inv("2024-01-01", "2024-01-30"))
    assert not msme.covers(COVERED, inv("2023-12-31", "2024-01-30"))  # sold before registering


def test_the_due_date_never_passes_45_days():
    assert msme.statutory_due(inv("2026-01-01", "2026-01-20")) == date(2026, 1, 20)
    assert msme.statutory_due(inv("2026-01-01", "2026-04-01")) == date(2026, 2, 15)


def test_interest_compounds_monthly_at_three_times_the_bank_rate():
    one = inv("2026-01-01", "2026-01-15")
    assert msme.interest(one, date(2026, 1, 16), P, 5.75) == 0  # nothing until the day after the due date
    year = msme.interest(one, date(2027, 1, 16), P, 5.75)
    assert abs(year / P - ((1 + 0.1725 / 12) ** 12 - 1)) < 0.0005  # about 18.7% in a year
    month = msme.interest(one, date(2026, 2, 16), P, 5.75)
    assert month == round(P * 0.1725 * 31 / 365)
    assert msme.interest(one, date(2027, 1, 16), P, 5.0) < year  # a lower bank rate, less interest


def test_payments_reduce_interest_and_stop_it():
    late = inv("2026-01-01", "2026-01-15")
    halved = inv("2026-01-01", "2026-01-15", [("2026-01-16", P // 2)])
    paid = inv("2026-01-01", "2026-01-15", [("2026-02-16", P)])
    full = msme.interest(late, date(2026, 6, 1), P)
    assert abs(msme.interest(halved, date(2026, 6, 1), P) - full / 2) < full * 0.01
    assert msme.interest(paid, date(2026, 6, 1), P) == msme.interest(late, date(2026, 2, 16), P)
    on_time = inv("2026-01-01", "2026-01-15", [("2026-01-10", P)])
    assert msme.interest(on_time, date(2026, 6, 1), P) == 0


def test_gst_due_dates():
    assert gstdue.due_for("2026-10", "monthly", "27") == date(2026, 11, 20)
    assert gstdue.due_for("2026-12", "monthly", "27") == date(2027, 1, 20)
    assert gstdue.due_for("2026-10", "quarterly", "27") == date(2026, 11, 25)   # first month of a quarter
    assert gstdue.due_for("2026-11", "quarterly", "27") == date(2026, 12, 25)
    assert gstdue.due_for("2026-12", "quarterly", "27") == date(2027, 1, 22)    # Maharashtra files on the 22nd
    assert gstdue.due_for("2026-12", "quarterly", "07") == date(2027, 1, 24)    # Delhi on the 24th
    assert gstdue.due_for("2027-03", "quarterly", "29") == date(2027, 4, 22)


def gst_founder(**profile):
    c = founder(**{"gstin": "27ABCDE1234F1Z5", **profile})
    return c


def test_gst_to_set_aside_includes_invoices_clients_have_not_paid():
    c = gst_founder()
    first = make(c, tax_rate=18, issued=day(-3), due=day(20))
    make(c, tax_rate=18, issued=day(-2), due=day(20))
    make(c, issued=day(-1), due=day(20))  # no tax on this one
    c.post(f"/api/money/invoices/{first['id']}/payments", json={"amount": "11800", "date": day()})
    got = c.get("/api/money").json()
    month = date.fromisoformat(day(-3)).isoformat()[:7] if day(-3)[:7] == day(-2)[:7] else None
    rows = got["gst"]
    assert sum(r["tax"] for r in rows) == 2 * 180000 and got["totals"]["gst"] == 360000
    assert sum(r["unpaid"] for r in rows) == 180000
    assert got["forecast"]["gst"] == 360000
    if month:
        assert c.post(f"/api/money/gst/{month}/paid", json={}).status_code == 200
        after = c.get("/api/money").json()
        assert after["totals"]["gst"] == 0 and after["forecast"]["gst"] == 0
        assert c.delete(f"/api/money/gst/{month}/paid").status_code == 200
    assert c.post("/api/money/gst/2026-13/paid", json={}).status_code == 404


def test_gst_shows_on_today_near_its_due_date_and_when_late():
    today = date.today()
    rows = gstdue.periods([{"status": "issued", "issued": "2026-01-10", "items": [], "payments": []}],
                          lambda i: {"tax": 100, "total": 1100, "balance": 1100}, {"gstin": "27ABCDE1234F1Z5"}, {}, date(2026, 2, 15))
    assert rows[0]["due"] == "2026-02-20" and rows[0]["state"] == "due" and rows[0]["unpaid"] == 100
    late = gstdue.periods([{"status": "issued", "issued": "2026-01-10"}], lambda i: {"tax": 100, "total": 1100, "balance": 0},
                          {"gstin": "27ABCDE1234F1Z5"}, {}, date(2026, 3, 1))
    assert late[0]["state"] == "late"
    gone = gstdue.periods([{"status": "issued", "issued": "2025-01-10"}], lambda i: {"tax": 100, "total": 1100, "balance": 0},
                          {"gstin": "27ABCDE1234F1Z5"}, {}, date(2026, 3, 1))
    assert gone == []  # long past: taken as handled
    assert gstdue.periods([{"status": "issued", "issued": "2026-01-10"}], lambda i: {"tax": 100}, {}, {}, today) == []
    c = gst_founder()
    last_month = (today.replace(day=1) - timedelta(days=1)).replace(day=10)
    make(c, tax_rate=18, issued=last_month.isoformat(), due=(last_month + timedelta(days=15)).isoformat())
    items = [i for i in c.get("/api/today").json()["items"] if i["id"].startswith("gst-")]
    left = (date(today.year, today.month, 20) - today).days
    if left > 7:
        assert items == []
    elif left >= 0:
        assert items[0]["title"].startswith("Set aside about ₹1,800 GST")
    else:
        assert "was due" in items[0]["title"]


def test_profile_checks_udyam_and_keeps_it_on_the_invoice():
    c = founder()
    for bad in ({"udyam": "UDYAM-123"}, {"msme": "huge"}, {"activity": "farming"}, {"gst_filing": "weekly"},
                {"udyam_since": "yesterday"}, {"bank_rate": "45"}):
        assert c.put("/api/money/profile", json={**SELLER, **COVERED, **bad}).status_code == 400, bad
    assert c.put("/api/money/profile", json={**SELLER, **COVERED, "udyam": "udyam-mh-26-0123456"}).json()["udyam"] == COVERED["udyam"]
    one = make(c, issued=day(-60), due=day(-50))
    view = c.get(f"/api/money/invoices/{one['id']}/view").json()
    assert view["seller"]["udyam"] == COVERED["udyam"] and "section 15" in view["terms"]
    trader = founder("trader@example.com", **{**COVERED, "activity": "trading"})
    assert c.get(f"/api/money/invoices/{make(trader)['id']}/view").status_code == 404  # not theirs
    assert trader.get(f"/api/money/invoices/{make(trader)['id']}/view").json()["terms"] == ""


def test_late_invoices_carry_interest_everywhere_the_founder_looks():
    c = founder(**COVERED)
    late = make(c, issued=day(-80), due=day(-65), client_phone="9800000000")
    got = c.get("/api/money").json()
    owed = next(i for i in got["invoices"] if i["id"] == late["id"])["msme_interest"]
    assert owed > 0 and got["totals"]["msme_interest"] == owed and got["rights"]["why_not"] == ""
    why = next(i for i in c.get("/api/today").json()["items"] if i["id"] == late["id"])["why"]
    assert "interest owed to you under the MSMED Act" in why
    text = c.get(f"/api/money/invoices/{late['id']}/reminder").json()["text"]
    assert "Udyam UDYAM-MH-26-0123456" in text and "Facilitation Council" in text and money.rupees(owed) in text
    fresh = make(c, issued=day(-20), due=day(-10))
    gentle = c.get(f"/api/money/invoices/{fresh['id']}/reminder").json()["text"]
    assert "MSMED" not in gentle  # early reminders stay friendly


def test_the_claim_pack():
    c = founder(**COVERED)
    unpaid = make(c, issued=day(-90), due=day(-75), client_address="Baner, Pune")
    paid_late = make(c, issued=day(-120), due=day(-100))
    c.post(f"/api/money/invoices/{paid_late['id']}/payments", json={"amount": "10000", "date": day(-40)})
    on_time = make(c, issued=day(-30), due=day(-20))
    c.post(f"/api/money/invoices/{on_time['id']}/payments", json={"amount": "10000", "date": day(-25)})
    c.post(f"/api/money/invoices/{unpaid['id']}/reminded", json={})
    got = c.get("/api/money/rights").json()
    assert got["why_not"] == "" and got["bank_rate"] == msme.BANK_RATE and got["links"]["odr"].startswith("https://")
    [claim] = got["claims"]
    numbers = [i["number"] for i in claim["invoices"]]
    assert numbers == [paid_late["number"], unpaid["number"]]
    assert claim["unpaid"] == 1000000 and claim["interest"] == sum(i["interest"] for i in claim["invoices"]) > 0
    assert "section 18" in claim["notice"] and "Baner, Pune" in claim["notice"] and "paid late on" in claim["notice"]
    assert f"reminded {day()}" in claim["summary"] and "UDYAM-MH-26-0123456" in claim["summary"]
    c.put("/api/money/profile", json={**SELLER, **COVERED, "bank_rate": "5"})
    assert c.get("/api/money/rights").json()["claims"][0]["interest"] < claim["interest"]
    medium = founder("medium@example.com", **{**COVERED, "msme": "medium"})
    make(medium, issued=day(-90), due=day(-75))
    none = medium.get("/api/money/rights").json()
    assert none["claims"] == [] and "Medium" in none["why_not"]
