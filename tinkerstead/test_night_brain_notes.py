"""Notes typed on a business brain card are saved with the meetings update route, and the loose end closes."""
from datetime import date, timedelta

from tests.test_launch import client, hosted_like  # noqa: F401  (hosted_like is a fixture)


def quiet(c):
    return [e for e in c.get("/api/brain").json()["loose"] if e["kind"] == "nonotes"]


def test_saving_notes_from_the_card_closes_only_that_loose_end():
    a = client("a@example.com")
    when = (date.today() - timedelta(days=3)).isoformat()
    for who in ("Asha", "Ravi"):
        assert a.post("/api/ws/meetings", json={"title": "Call", "who": who, "date": when}).status_code == 201
    end = next(e for e in quiet(a) if e["who"] == "Asha")
    path = f"/api/ws/meetings/{end['id']}"  # the card's id is the meeting's id

    b = client("b@example.com")
    assert b.patch(path, json={"notes": "not mine"}).status_code == 404

    assert a.patch(path, json={"notes": "   \n "}).status_code == 200
    assert len(quiet(a)) == 2  # blank notes are still nothing written down

    saved = a.patch(path, json={"notes": "Agreed the price\nSend the quote Friday"})
    assert saved.status_code == 200
    assert saved.json()["notes"] == "Agreed the price\nSend the quote Friday"
    assert saved.json()["status"] == "planned" and saved.json()["date"] == when  # nothing else changes
    assert [e["who"] for e in quiet(a)] == ["Ravi"]
