"""Your kind of work: first steps and titles follow it, from real data, and a startup's view is unchanged."""
from app import db, mywork
from tests.test_launch import BET, client, hosted_like  # noqa: F401  (hosted_like is a fixture)


def steps(c):
    return {s["text"]: s["done"] for s in c.get("/api/kind").json()["steps"]}


def test_nothing_changes_until_a_kind_is_chosen():
    c = client("new@example.com")
    got = c.get("/api/kind").json()
    assert got["kind"] == "" and got["steps"] == [] and len(got["kinds"]) == 6
    state = c.get("/api/quest").json()
    assert state["plain"] is False and state["next"]["goes_to"] and state["title"] == "Napkin Sketcher"
    assert client().get("/api/kind").status_code == 401
    assert c.put("/api/kind", json={"kind": "wizard"}).status_code == 400


def test_a_shop_gets_shop_steps_ticked_by_real_data_and_neutral_titles():
    c = client("shop@example.com")
    assert c.put("/api/kind", json={"kind": "shop"}).status_code == 200
    assert list(steps(c)) == ["Add a customer", "Make your first invoice, with a UPI QR", "Write down one thing you pay for", "Finish one thing"]
    assert not any(steps(c).values())
    state = c.get("/api/quest").json()
    assert (state["plain"], state["next"], state["title"]) == (True, None, "Newcomer")
    assert "startup" not in str(c.get("/api/kind").json()["steps"]).lower()
    assert c.post("/api/ws/clients", json={"name": "Ravi"}).status_code == 201
    assert steps(c)["Add a customer"] is True
    task = c.post("/api/ws/tasks", json={"title": "Sweep the shop"}).json()
    c.patch(f"/api/ws/tasks/{task['id']}", json={"status": "done"})
    assert steps(c)["Finish one thing"] is True
    assert db.counted(7)["kind_shop"] == 1


def test_every_kind_has_steps_and_one_person_never_sees_anothers():
    a, b = client("a-kind@example.com"), client("b-kind@example.com")
    for kind in mywork.KINDS:
        got = a.put("/api/kind", json={"kind": kind}).json()
        assert got["steps"] and all(s["href"].startswith("/") for s in got["steps"]), kind
    assert b.get("/api/kind").json()["kind"] == ""
    a.put("/api/kind", json={"kind": "student"})
    due = {"question": "Will I pass the mock test this week?", "prediction": "Yes, above sixty percent.",
           "rule": "Met if the mark is above 60.", "judge_by": __import__("datetime").date.today().isoformat(), "field": "other"}
    assert a.post("/api/locks", json=due).status_code == 201
    assert steps(a)["Lock a prediction about your next result"] is True
    a.put("/api/kind", json={"kind": "startup"})
    assert a.get("/api/quest").json()["title"] == "Napkin Sketcher" and a.get("/api/quest").json()["next"]


def test_a_bet_ticks_the_idea_test_step_only_once_it_is_out():
    c = client("founder-kind@example.com")
    c.put("/api/kind", json={"kind": "startup"})
    assert c.post("/api/bets", json=BET).status_code == 201
    assert steps(c)["Test one idea on real people"] is False
