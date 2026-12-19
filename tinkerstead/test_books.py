"""Money: the arithmetic, the numbering, who can see an invoice, and the forecast."""
import csv
import io
from datetime import date, timedelta

import pytest

from app import db, money
from tests.test_launch import PASSWORD, client, hosted_like  # noqa: F401  (hosted_like is a fixture)

TODAY = date.today()
GSTIN_MH, GSTIN_MH2, GSTIN_KA = "27ABCDE1234F1Z5", "27PQRSX6789K1Z2", "29ABCDE1234F1Z3"
SELLER = {"name": "Asha Studio", "upi": "asha@okbank", "email": "billing@example.com"}


def day(offset=0):
    return (TODAY + timedelta(days=offset)).isoformat()


def draft(**change):
    return {"client_name": "Mehta Clinics", "items": [{"desc": "Website", "qty": "1", "rate": "10000"}], "tax_rate": 0,
            "issued": day(-40), "due": day(-25), **change}


def make(c, issue=True, **change):
    r = c.post("/api/money/invoices", json=draft(**change))
    assert r.status_code == 201, r.text
    inv = r.json()
    if issue:
        r = c.post(f"/api/money/invoices/{inv['id']}/issue", json={})
        assert r.status_code == 200, r.text
        inv = r.json()
    return inv


def founder(email="asha@example.com", **profile):
    c = client(email)
    assert c.put("/api/money/profile", json={**SELLER, **profile}).status_code == 200
    return c


def test_paise_never_drift_and_indian_grouping():
    assert money.paise("1,23,456.785") == 12345679 and money.paise("₹0.1") == 10
    inv = {"items": [{"qty": 3, "rate": money.paise("33.33")}, {"qty": 0.5, "rate": money.paise("0.01")}],
           "tax_rate": 18, "same_state": True, "payments": []}
    s = money.totals(inv)
    assert s["subtotal"] == 9999 + 1 and s["tax"] == 1800 and s["cgst"] + s["sgst"] == s["tax"] and s["igst"] == 0
    assert s["total"] == 11800
    assert money.rupees(123456750) == "₹12,34,567.50" and money.rupees(100000) == "₹1,000" and money.rupees(5) == "₹0.05"
    for bad in ("abc", "-1", "1e30", "NaN"):
        with pytest.raises(Exception):
            money.paise(bad)


def test_the_financial_year_starts_in_april():
    assert money.financial_year(date(2027, 3, 31)) == "26-27" and money.financial_year(date(2027, 4, 1)) == "27-28"


def test_numbers_follow_on_and_issued_invoices_are_frozen():
    c = founder(next_number=8, prefix="AS")
    a = make(c, issued="2026-05-01", due="2026-05-20")
    b = make(c, issued="2026-05-02", due="2026-05-20")
    assert (a["number"], b["number"]) == ("AS/26-27/0008", "AS/26-27/0009")
    assert len(a["number"]) <= 16
    assert make(c, issued="2027-04-02", due="2027-04-20")["number"] == "AS/27-28/0001"  # a new year starts again
    assert c.put(f"/api/money/invoices/{a['id']}", json=draft()).status_code == 400
    assert c.delete(f"/api/money/invoices/{a['id']}").status_code == 400
    assert c.post(f"/api/money/invoices/{a['id']}/issue", json={}).status_code == 400
    c.put("/api/money/profile", json={**SELLER, "upi": "someone-else@okbank"})
    assert c.get(f"/api/money/invoices/{a['id']}/view").json()["seller"]["upi"] == "asha@okbank"
    d = make(c, issue=False)
    assert d["number"] == "" and c.delete(f"/api/money/invoices/{d['id']}").status_code == 204
    cancelled = c.post(f"/api/money/invoices/{b['id']}/cancel", json={}).json()
    assert cancelled["state"] == "cancelled" and cancelled["number"] == "AS/26-27/0009"


def test_gst_needs_a_gstin_and_the_states_decide_the_split():
    c = founder()
    inv = make(c, issue=False, tax_rate=18)
    r = c.post(f"/api/money/invoices/{inv['id']}/issue", json={})
    assert r.status_code == 400 and "GSTIN" in r.json()["detail"]
    c.put("/api/money/profile", json={**SELLER, "gstin": GSTIN_MH})
    other = make(c, tax_rate=18, client_gstin=GSTIN_KA, same_state=True)  # the box was wrong; the GSTINs decide
    assert other["sums"]["igst"] == 180000 and other["sums"]["cgst"] == 0
    same = make(c, tax_rate=18, client_gstin=GSTIN_MH2, same_state=False)
    assert same["sums"]["cgst"] == same["sums"]["sgst"] == 90000 and same["sums"]["total"] == 1180000


def test_bad_input_is_refused():
    c = founder()
    for change in ({"client_name": ""}, {"items": []}, {"items": [{"desc": "", "rate": "5"}]}, {"due": day(-60)},
                   {"issued": "0002-01-01"}, {"tax_rate": 90}, {"client_gstin": "123"},
                   {"items": [{"desc": "x", "qty": "1", "rate": "-4"}]}):
        assert c.post("/api/money/invoices", json=draft(**change)).status_code == 400, change
    for profile in ({"upi": "not an id"}, {"upi": "a@b&am=1"}, {"gstin": "ABC"}, {"prefix": "a b/c"}, {"name": ""}):
        assert c.put("/api/money/profile", json={**SELLER, **profile}).status_code == 400, profile


def test_part_payments_with_tax_deducted():
    c = founder()
    inv = make(c)
    url = f"/api/money/invoices/{inv['id']}/payments"
    part = c.post(url, json={"amount": "5000", "tds": "1000", "date": day()}).json()
    assert part["state"] == "overdue" and part["sums"]["balance"] == 400000
    assert c.post(url, json={"amount": "4000.01", "date": day()}).status_code == 400  # more than is owed
    assert c.post(url, json={"amount": "0", "date": day()}).status_code == 400
    assert c.post(f"/api/money/invoices/{inv['id']}/cancel", json={}).status_code == 400
    done = c.post(url, json={"amount": "4000", "date": day()}).json()
    assert done["state"] == "paid" and done["sums"]["balance"] == 0 and money.upi_link(done) == ""
    undone = c.delete(f"{url}/{done['payments'][-1]['id']}").json()
    assert undone["sums"]["balance"] == 400000
    totals = c.get("/api/money").json()["totals"]
    assert totals["owed"] == totals["overdue"] == 400000 and totals["received_this_month"] == 500000


def test_the_client_link_shows_one_invoice_and_can_be_turned_off():
    c, other = founder(), client("other@example.com")
    inv = make(c, client_email="mehta@example.com", client_phone="9800000000")
    draft_only = make(c, issue=False)
    assert c.post(f"/api/money/invoices/{draft_only['id']}/link", json={}).status_code == 400
    token = c.post(f"/api/money/invoices/{inv['id']}/link", json={}).json()["link"]
    assert c.post(f"/api/money/invoices/{inv['id']}/link", json={}).json()["link"] == token
    stranger = client()
    seen = stranger.get(f"/api/public/invoice/{token}").json()
    assert seen["number"] == inv["number"] and seen["sums"]["total"] == 1000000
    assert seen["upi"].startswith("upi://pay?pa=asha@okbank&pn=Asha%20Studio&am=10000.00&cu=INR&tn=INV%2F")
    for private in ("mehta@example.com", "9800000000", "reminders", token, "asha@example.com"):
        assert private not in stranger.get(f"/api/public/invoice/{token}").text, private
    qr = stranger.get(f"/api/public/invoice/{token}/qr.svg")
    assert qr.status_code == 200 and qr.headers["content-type"].startswith("image/svg+xml") and "<script" not in qr.text
    assert stranger.get(f"/i/{token}").status_code == 200
    assert stranger.get("/api/money").status_code == 401
    # nobody else can reach it through their own account
    assert other.get(f"/api/money/invoices/{inv['id']}/view").status_code == 404
    assert other.delete(f"/api/money/invoices/{inv['id']}/link").status_code == 404
    c.delete(f"/api/money/invoices/{inv['id']}/link")
    assert stranger.get(f"/api/public/invoice/{token}").status_code == 404


def test_cancelled_suspended_and_deleted_close_the_link():
    c = founder()
    first, second = make(c), make(c)
    one = c.post(f"/api/money/invoices/{first['id']}/link", json={}).json()["link"]
    two = c.post(f"/api/money/invoices/{second['id']}/link", json={}).json()["link"]
    c.post(f"/api/money/invoices/{first['id']}/cancel", json={})
    assert client().get(f"/api/public/invoice/{one}").status_code == 404
    with db.connect() as con:
        uid = con.one("SELECT id FROM users WHERE email = ?", ("asha@example.com",))[0]
        con.execute("INSERT INTO suspended (user_id, created) VALUES (?, ?)", (uid, 1))
    assert client().get(f"/api/public/invoice/{two}").status_code == 404
    with db.connect() as con:
        con.execute("DELETE FROM suspended WHERE user_id = ?", (uid,))
    assert client().get(f"/api/public/invoice/{two}").status_code == 200
    exported = c.get("/api/auth/export").json()
    assert exported["documents"]["money"]["invoices"][1]["number"] == second["number"]
    assert c.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    assert client().get(f"/api/public/invoice/{two}").status_code == 404
    with db.connect() as con:
        assert con.one("SELECT COUNT(*) FROM invoice_links")[0] == 0


def test_reminders_get_plainer_and_are_never_sent_for_you():
    c = founder()
    for late, tone in ((-3, "Heads up"), (5, "Gentle"), (20, "Firm"), (60, "Last reminder")):
        inv = make(c, issued=day(-100), due=day(-late), client_phone="098000 00000")
        r = c.get(f"/api/money/invoices/{inv['id']}/reminder").json()
        assert r["tone"] == tone and inv["number"] in r["text"] and "₹10,000" in r["text"] and "asha@okbank" in r["text"]
        assert r["phone"] == "919800000000"
    paid = make(c)
    c.post(f"/api/money/invoices/{paid['id']}/payments", json={"amount": "10000", "date": day()})
    assert c.get(f"/api/money/invoices/{paid['id']}/reminder").status_code == 400


def test_today_and_the_week_show_money_and_leave_a_chased_one_alone():
    c = founder()
    late, soon = make(c), make(c, issued=day(), due=day(3))
    c.post("/api/money/costs", json={"name": "Domain", "amount": "900", "every": "year", "next": day(5), "category": "software"})
    items = [i for i in c.get("/api/today").json()["items"] if i["kind"] == "money"]
    assert [i["title"] for i in items] == ["Mehta Clinics owes ₹10,000", "Domain renews: ₹900"]
    assert items[0]["href"] == f"/money#invoice={late['id']}" and "25 days overdue" in items[0]["why"]
    week = {d["date"]: d["items"] for d in c.get("/api/week").json()["days"]}
    assert any(i["id"] == soon["id"] for i in week[day(3)])
    c.post(f"/api/money/invoices/{late['id']}/reminded", json={})
    assert not any(i["id"] == late["id"] for i in c.get("/api/today").json()["items"])


def test_monthly_costs_keep_their_day():
    cost = {"next": "2027-01-31", "every": "month"}
    got = [d.isoformat() for d in money.occurrences(cost, date(2027, 1, 1), date(2027, 4, 30))]
    assert got == ["2027-01-31", "2027-02-28", "2027-03-31", "2027-04-30"]
    old = {"next": "2024-02-29", "every": "year"}
    assert [d.isoformat() for d in money.occurrences(old, date(2027, 1, 1), date(2028, 12, 31))] == ["2027-02-28", "2028-02-29"]


def _issued(name, rate, due, payments=()):
    return {"status": "issued", "client_name": name, "due": due.isoformat(), "items": [{"qty": 1, "rate": rate}],
            "payments": [{"amount": a, "date": d.isoformat()} for a, d in payments]}


def test_the_forecast_says_when_cash_runs_out():
    today = date(2027, 1, 1)
    data = {"costs": [{"amount": 50_000_00, "every": "month", "next": "2027-01-05"}], "other_monthly": 0, "invoices": []}
    out = money.forecast(data, {"cash": 120000, "burn": 999999}, today)
    assert out["from"] == "costs" and out["runs_out_usual"] == out["runs_out_none"] == "2027-03-05"
    assert [m["end_none"] for m in out["months"]][:3] == [70_000_00, 20_000_00, -30_000_00] and len(out["months"]) == 6
    # a client who pays ten days late, and an invoice from them due soon
    data["invoices"] = [_issued("Mehta", 1_00_00, date(2026, 11, 1), [(1_00_00, date(2026, 11, 11))]),
                        _issued("mehta", 100_000_00, date(2027, 1, 20)),
                        _issued("Old Debtor", 500_000_00, date(2026, 6, 1))]
    out = money.forecast(data, {"cash": 120000}, today)
    assert out["usual_delay"] == 10 and out["expected"] == 100_000_00 and out["not_counted"] == 500_000_00
    assert out["runs_out_usual"] == "2027-05-05" and out["runs_out_none"] == "2027-03-05"
    assert out["months"][0]["in"] == 100_000_00


def test_without_listed_costs_the_forecast_uses_monthly_spend():
    out = money.forecast({"costs": [], "other_monthly": 0, "invoices": []}, {"cash": 100000, "burn": 31000}, date(2027, 1, 1))
    assert out["from"] == "monthly spend" and out["months"][0]["out"] == 31_000_00 and out["runs_out_none"] == "2027-04-01"
    empty = money.forecast({"costs": [], "other_monthly": 0, "invoices": []}, {}, date(2027, 1, 1))
    assert not empty["ready"] and empty["runs_out_usual"] is None


def test_costs_total_by_year_and_point_out_overlaps():
    c = founder()
    for name, amount, every, category in (("CRM", "1000", "month", "crm"), ("Rent", "30000", "quarter", "rent"),
                                          ("Domain", "900", "year", "software")):
        assert c.post("/api/money/costs", json={"name": name, "amount": amount, "every": every, "next": day(1),
                                                "category": category}).status_code == 201
    got = c.get("/api/money").json()
    assert got["totals"]["yearly_costs"] == (12000 + 120000 + 900) * 100 and got["totals"]["yearly_covered"] == 12000 * 100
    assert [x["name"] for x in got["costs"]] == ["Rent", "CRM", "Domain"]
    assert c.post("/api/money/costs", json={"name": "x", "amount": "1", "every": "week", "next": day()}).status_code == 400
    assert c.delete(f"/api/money/costs/{got['costs'][0]['id']}").status_code == 204


def test_the_accountant_file_cannot_run_formulas():
    c = founder()
    make(c, client_name='=HYPERLINK("http://bad")')
    make(c, issue=False)
    r = c.get("/api/money/export.csv")
    assert r.headers["content-disposition"].startswith("attachment") and r.text.startswith("﻿")
    rows = list(csv.reader(io.StringIO(r.text.lstrip("﻿"))))
    assert len(rows) == 2 and rows[1][3].startswith("'=") and rows[1][10] == "10000.00" and rows[1][-1] == "overdue"
    assert c.get("/api/money/export.csv?what=nothing").status_code == 404


def test_contacts_come_over_once():
    c = founder()
    people = [{"name": "Ravi", "email": "ravi@example.com", "phone": "9800000001", "company": "R Labs"},
              {"name": "Ravi again", "email": "RAVI@example.com"}, {"name": "", "email": "x@example.com"},
              {"name": "Meena", "company": "M Co", "stage": "won"}]
    got = c.post("/api/ws/clients/import", json={"rows": people}).json()
    assert got == {"added": 2, "already_there": 1, "without_a_name": 1, "over_the_limit": 0}
    assert c.post("/api/ws/clients/import", json={"rows": people}).json()["added"] == 0
    saved = c.get("/api/ws/clients").json()
    assert [(x["name"], x["stage"]) for x in saved] == [("Ravi", "lead"), ("Meena", "lead")] and saved[0]["phone"] == "9800000001"
    assert c.post("/api/ws/clients/import", json={"rows": [{"name": "a"}] * 201}).status_code == 400


def test_money_and_phone_numbers_stay_out_of_what_leaves():
    from app.ai import _no_contact

    c = founder()
    make(c)
    c.post("/api/ws/tasks", json={"title": "Order cards", "due": day()})
    text = c.get("/api/connect/preview").json()["text"]
    assert "Order cards" in text and "Mehta" not in text and "₹" not in text
    assert _no_contact({"name": "Ravi", "phone": "12345", "notes": "ok"}) == {"name": "Ravi", "notes": "ok"}


def test_a_reported_invoice_can_be_shut_down():
    from app.moderation import block_invoice, restore

    c = founder()
    first, second = make(c), make(c)
    one = c.post(f"/api/money/invoices/{first['id']}/link", json={}).json()["link"]
    two = c.post(f"/api/money/invoices/{second['id']}/link", json={}).json()["link"]
    said = block_invoice(f"https://example.com/i/{one}")
    assert said.startswith("Closed 2 link(s)")
    assert client().get(f"/api/public/invoice/{two}").status_code == 404
    assert c.post(f"/api/money/invoices/{first['id']}/link", json={}).status_code == 403
    user = said.split("suspended ")[1].split(".")[0]
    assert restore(user).startswith("Restored")
    assert client().get(f"/api/public/invoice/{one}").status_code == 404  # the old address stays dead
    fresh = c.post(f"/api/money/invoices/{first['id']}/link", json={}).json()["link"]
    assert fresh != one and client().get(f"/api/public/invoice/{fresh}").status_code == 200
    assert block_invoice("nothing") == "No active invoice link like that."


MAKER = {"seller": {"name": "Asha Studio", "upi": "asha@okbank"}, "number": "INV/26-27/0001", "client_name": "Mehta Clinics",
         "items": [{"desc": "Website", "rate": "45000"}], "tax_rate": 0, "issued": day(), "due": day(15)}


def tally():
    with db.connect() as c:
        return {name: n for name, n in c.all("SELECT name, n FROM tally")}


def test_the_free_maker_needs_no_account_and_keeps_nothing():
    stranger = client()
    r = stranger.post("/api/public/invoice-maker", json=MAKER)
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["view"]["sums"]["total"] == 4500000 and got["view"]["number"] == "INV/26-27/0001"
    assert got["view"]["upi"].startswith("upi://pay?pa=asha@okbank") and got["qr"].startswith("data:image/svg+xml;base64,")
    with db.connect() as c:
        for table in ("docs", "invoice_links", "users"):
            assert c.one(f"SELECT COUNT(*) FROM {table}")[0] == 0, table
    assert tally() == {"free_invoice": 1}
    no_upi = stranger.post("/api/public/invoice-maker", json={**MAKER, "seller": {"name": "A"}}).json()
    assert no_upi["qr"] == "" and no_upi["view"]["upi"] == ""
    for change in ({"seller": "x"}, {"seller": {"name": ""}}, {"seller": {"name": "A", "upi": "bad"}}, {"number": "<script>"},
                   {"number": ""}, {"tax_rate": 18}, {"items": []}, {"due": day(-9)}):
        assert stranger.post("/api/public/invoice-maker", json={**MAKER, **change}).status_code == 400, change
    assert stranger.post("/api/public/invoice-maker", json=MAKER, headers={"Origin": "https://elsewhere.example"}).status_code == 403
    assert stranger.get("/free-invoice").status_code == 200


def test_the_free_maker_and_new_links_are_limited(monkeypatch):
    monkeypatch.setattr(money, "MAKER_PER_HOUR", 2)
    monkeypatch.setattr(money, "LINKS_PER_DAY", 1)
    stranger = client()
    assert [stranger.post("/api/public/invoice-maker", json=MAKER).status_code for _ in range(3)] == [200, 200, 429]
    c = founder()
    first, second = make(c), make(c)
    assert c.post(f"/api/money/invoices/{first['id']}/link", json={}).status_code == 200
    assert c.post(f"/api/money/invoices/{first['id']}/link", json={}).status_code == 200  # the same link again is free
    assert c.post(f"/api/money/invoices/{second['id']}/link", json={}).status_code == 429


def test_the_owner_sees_how_far_people_get_and_nothing_about_who(monkeypatch):
    key = "owner-key-used-only-in-tests-0123456789"
    monkeypatch.setenv("FV_OWNER_KEY", key)
    client().get("/free-invoice")
    client().post("/api/public/invoice-maker", json=MAKER)
    c = client()
    assert c.post("/api/auth/register", json={"email": "from-tool@example.com", "password": PASSWORD, "via": "invoice"}).status_code == 201
    c.put("/api/money/profile", json=SELLER)
    inv = make(c)
    make(c)  # only the first ever invoice counts
    c.post(f"/api/money/invoices/{inv['id']}/link", json={})
    c.post("/api/plan/interest", json={"what": "plus"})
    c.headers["X-Owner-Key"] = key
    week = c.get("/api/owner").json()["funnel"]["week"]
    assert week == {"free_invoice_page": 1, "free_invoice": 1, "signup": 1, "signup_from_free_invoice": 1,
                    "first_invoice": 1, "client_link": 1, "would_pay": 1}
    with db.connect() as con:
        assert "from-tool" not in str([tuple(x) for x in con.all("SELECT * FROM tally")])
