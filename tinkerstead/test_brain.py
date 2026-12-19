"""The business brain, on a made-up business: 12 loose ends planted, 10 things in order."""
from datetime import date, timedelta

import pytest

from tests.test_launch import client, hosted_like  # noqa: F401  (hosted_like is a fixture)

TODAY = date.today()


def ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


def add(c, coll, **item):
    r = c.post(f"/api/ws/{coll}", json=item)
    assert r.status_code == 201, r.text
    return r.json()


def bill(c, name, due_in, rupees="5000", issue=True, **more):
    r = c.post("/api/money/invoices", json={"client_name": name, "items": [{"desc": "Work", "qty": 1, "rate": rupees}], "tax_rate": 0,
                                            "issued": ago(60), "due": (TODAY + timedelta(days=due_in)).isoformat(), **more})
    assert r.status_code == 201, r.text
    inv = r.json()
    if issue:
        r = c.post(f"/api/money/invoices/{inv['id']}/issue")
        assert r.status_code == 200, r.text
    return inv


def business(c):
    assert c.put("/api/money/profile", json={"name": "Maya Studio", "upi": "maya@bank"}).status_code == 200
    later, secret = ago(-5), "PRIVATE: they haggle, push for 20 percent"
    # planted: 12
    add(c, "clients", name="Won Unbilled", stage="won", value=40000, notes=secret, email="won@x.example", phone="9876543210")
    add(c, "clients", name="Won Unpriced", stage="won")
    add(c, "clients", name="No Date", stage="talking", notes=secret)
    add(c, "clients", name="No Date Two", stage="lead")
    add(c, "clients", name="Late Follow", stage="proposal", next_action="Send quote", next_date=ago(4), notes=secret)
    owes = add(c, "clients", name="Owes While Selling", stage="proposal", next_date=later)  # 2 loose ends: owes, chase
    bill(c, "Owes While Selling", -9, "12000", client_id=owes["id"])
    bill(c, "Late Payer", -20, "7500")
    bill(c, "Drafted Only", 10, "3000", issue=False)
    add(c, "meetings", title="Kickoff", who="Quiet Meeting", date=ago(3))
    add(c, "meetings", title="Pitch", who="Another Quiet", date=ago(10), status="done")
    add(c, "clients", name="Late Follow Two", stage="lead", next_date=ago(1))
    # in order: 10
    won = add(c, "clients", name="Won And Billed", stage="won", value=9000)
    bill(c, "Won And Billed", 10, client_id=won["id"])
    add(c, "clients", name="Has Date", stage="talking", next_date=later)
    add(c, "clients", name="Lost One", stage="lost")
    add(c, "clients", name="Due Today", stage="lead", next_date=TODAY.isoformat())
    paid = bill(c, "Paid Up", -30, "1000")
    assert c.post(f"/api/money/invoices/{paid['id']}/payments", json={"amount": "1000", "date": ago(2)}).status_code in (200, 201)
    chased = bill(c, "Just Chased", -8)
    assert c.post(f"/api/money/invoices/{chased['id']}/reminded").status_code == 200
    bill(c, "Not Due Yet", 12)
    add(c, "meetings", title="With notes", who="Noted", date=ago(2), notes="Agreed the price")
    add(c, "meetings", title="Old one", who="Long Ago", date=ago(90))
    add(c, "meetings", title="Next week", who="Future", date=later)


PLANTED = {("unbilled", "Won Unbilled"), ("unbilled", "Won Unpriced"), ("nodate", "No Date"), ("nodate", "No Date Two"),
           ("followup", "Late Follow"), ("followup", "Late Follow Two"), ("owes", "Owes While Selling"), ("chase", "Owes While Selling"),
           ("chase", "Late Payer"), ("unsent", "Drafted Only"), ("nonotes", "Quiet Meeting"), ("nonotes", "Another Quiet")}


def found(c):
    return {(e["kind"], e["who"]) for e in c.get("/api/brain").json()["loose"]}


def test_it_finds_the_planted_loose_ends_and_nothing_else():
    a = client("a@example.com")
    business(a)
    assert found(a) == PLANTED


def test_safe_fixes_only_dates_and_drafts_once_and_undoable():
    a = client("a@example.com")
    business(a)
    before_inv = a.get("/api/money").json()["invoices"]
    did = a.post("/api/brain/tidy").json()["did"]
    assert sorted(d["kind"] for d in did) == ["date", "date", "invoice"]
    after = a.get("/api/money").json()["invoices"]
    new = [i for i in after if i["id"] not in {x["id"] for x in before_inv}]
    assert len(new) == 1 and new[0]["status"] == "draft" and new[0]["sums"]["total"] == 4_000_000 and new[0]["number"] == ""
    assert a.post("/api/brain/tidy").json()["did"] == []  # twice adds nothing
    assert ("unsent", "Won Unbilled") in found(a)  # the draft is still the person's job to check and issue
    for d in did:  # undo, through the same routes the page uses
        if d["kind"] == "invoice":
            assert a.delete(f"/api/money/invoices/{d['id']}").status_code == 204
        else:
            assert a.patch(f"/api/ws/clients/{d['id']}", json=d["was"]).status_code == 200
    assert found(a) == PLANTED


def test_messages_use_the_records_and_never_the_private_notes():
    a = client("a@example.com")
    business(a)
    ends = a.get("/api/brain").json()["loose"]
    for e in ends:
        if e.get("message") == "client":
            text = a.get(f"/api/today/draft?kind=client&id={e['id']}").json()["text"]
        elif e.get("message") == "invoice":
            text = a.get(f"/api/money/invoices/{e['id']}/reminder").json()["text"]
            assert ("₹12,000" in text) if e["who"] == "Owes While Selling" else ("₹7,500" in text)
        else:
            continue
        assert "PRIVATE" not in text and "haggle" not in text


def test_the_copy_for_your_ai_holds_no_addresses_phones_or_notes():
    a = client("a@example.com")
    business(a)
    text = a.get("/api/brain").json()["text"]
    assert "Won Unbilled" in text and "₹40,000" in text
    assert "PRIVATE" not in text and "won@x.example" not in text and "9876543210" not in text and "maya@bank" not in text


def test_two_people_with_one_name_are_not_guessed():
    a = client("a@example.com")
    assert a.put("/api/money/profile", json={"name": "Maya Studio"}).status_code == 200
    add(a, "clients", name="Sam", stage="won", value=100)
    add(a, "clients", name="Sam", stage="won", value=200)
    bill(a, "Sam", 10)
    # whose bill is it? unknown, so both are still reported as never billed
    assert [e["who"] for e in a.get("/api/brain").json()["loose"] if e["kind"] == "unbilled"] == ["Sam", "Sam"]


def test_no_one_sees_another_account_and_nothing_leaves_the_server(monkeypatch):
    import socket
    import urllib.request

    def refuse(*_a, **_k):
        raise AssertionError("the brain must not open a connection")

    a = client("a@example.com")
    business(a)
    with monkeypatch.context() as cut:  # no outside address can be looked up while the brain reads and tidies
        cut.setattr(socket, "create_connection", refuse)
        cut.setattr(socket, "getaddrinfo", refuse)
        with pytest.raises(AssertionError):
            urllib.request.urlopen("https://example.com", timeout=3)  # the block really blocks
        assert found(a) == PLANTED
        assert a.post("/api/brain/tidy").json()["did"]
    b = client("b@example.com")
    seen = b.get("/api/brain").json()
    assert seen["loose"] == [] and seen["people"] == [] and seen["unknown"]
    assert b.post("/api/brain/tidy").json()["did"] == []
    assert client().get("/api/brain").status_code == 401 and client().post("/api/brain/tidy").status_code == 401
