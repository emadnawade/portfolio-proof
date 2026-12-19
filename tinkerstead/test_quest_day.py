"""Mark O5 (launch/SIC-MUNDUS-LAUNCH-MARKS.md): the quest day follows the person's own calendar when the browser says
its offset (cookie tk-tz, minutes east of UTC), and stays UTC when it says nothing."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import biz, quest
from app.main import app


class Frozen(datetime):
    value = datetime(2026, 12, 3, 19, 0, tzinfo=timezone.utc)

    @classmethod
    def now(cls, tz=None):
        return cls.value if tz else cls.value.replace(tzinfo=None)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(quest, "QUEST_FILE", tmp_path / "quest.json")
    monkeypatch.setattr(biz, "FILE", tmp_path / "workspace.json")
    monkeypatch.setattr(quest, "datetime", Frozen)
    monkeypatch.setattr(quest.settings.__class__, "use_live_llm", property(lambda self: False))
    return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))


def at(year, month, day, hour):
    Frozen.value = datetime(year, month, day, hour, 0, tzinfo=timezone.utc)


def finish_a_task(client, title):
    made = client.post("/api/ws/tasks", json={"title": title, "priority": "med"})
    assert made.status_code in (200, 201), made.text
    done = client.patch(f"/api/ws/tasks/{made.json()['id']}", json={"status": "done"})
    assert done.status_code == 200, done.text


def deeds_today(client):
    return client.get("/api/quest").json()["deeds_today"]


def test_a_deed_at_half_past_midnight_in_india_counts_for_the_indian_day(client):
    client.cookies.set("tk-tz", "330")
    at(2026, 12, 3, 19)                      # 00:30 on 4 December in IST
    finish_a_task(client, "late night task")
    assert deeds_today(client) == 1
    assert quest._read()["deeds_today"]["day"] == "2026-12-04"


def test_the_same_indian_day_still_shows_it_at_22_30(client):
    client.cookies.set("tk-tz", "330")
    at(2026, 12, 3, 19)
    finish_a_task(client, "late night task")
    at(2026, 12, 4, 17)                      # 22:30 on 4 December in IST
    assert deeds_today(client) == 1


def test_the_next_indian_day_starts_at_midnight_there(client):
    client.cookies.set("tk-tz", "330")
    at(2026, 12, 3, 19)
    finish_a_task(client, "late night task")
    at(2026, 12, 4, 19)                      # 00:30 on 5 December in IST
    assert deeds_today(client) == 0


def test_without_an_offset_the_day_is_still_utc(client):
    at(2026, 12, 3, 19)
    finish_a_task(client, "no offset sent")
    assert quest._read()["deeds_today"]["day"] == "2026-12-03"


def test_nonsense_offsets_are_ignored(client):
    for bad in ("abc", "99999", "-99999", "1e9", ""):
        client.cookies.set("tk-tz", bad)
        at(2026, 12, 3, 19)
        assert quest._today().isoformat() == "2026-12-03"
        assert client.get("/api/quest").status_code == 200
