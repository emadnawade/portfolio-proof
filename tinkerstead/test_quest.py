"""Quest Mode rules: XP, forgiving streaks, parking lot, sprint anti-cheat, offline unstick."""
from datetime import date, timedelta

import pytest

from app import quest


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(quest, "QUEST_FILE", tmp_path / "quest.json")
    monkeypatch.setattr(quest.settings.__class__, "use_live_llm", property(lambda self: False))
    return tmp_path


def test_first_step_awards_xp_and_streak():
    r = quest.complete_step("bet-1")
    assert r["xp"] == 10 and r["streak"] == 1
    assert any(a["id"] == "first-step" and a["unlocked"] for a in r["achievements"])


def test_no_double_xp():
    quest.complete_step("bet-1")
    r = quest.complete_step("bet-1")
    assert r["xp"] == 10


def test_unknown_step():
    with pytest.raises(KeyError):
        quest.complete_step("nope")


def test_only_one_next_step_shown_in_order():
    assert quest.view()["next"]["step_id"] == "bet-1"
    quest.complete_step("bet-1")
    assert quest.view()["next"]["step_id"] == "bet-2"


def test_level_up_and_boss():
    for q in quest.QUESTS:
        for s in q.steps:
            r = quest.complete_step(s.id)
    assert r["next"] is None and r["level"] >= 2
    ids = {a["id"] for a in r["achievements"] if a["unlocked"]}
    assert {"boss-down", "loop-closed"} <= ids


def test_two_days_off_are_free(monkeypatch):
    day = [date(2026, 1, 2)]                  # a Friday
    monkeypatch.setattr(quest, "_today", lambda: day[0])
    quest.complete_step("bet-1")
    day[0] += timedelta(days=3)               # back on Monday: the weekend costs nothing
    r = quest.complete_step("bet-2")
    assert r["streak"] == 2 and r["shields"] == 1


def test_longer_break_spends_shield_before_reset(monkeypatch):
    day = [date(2026, 1, 1)]
    monkeypatch.setattr(quest, "_today", lambda: day[0])
    quest.complete_step("bet-1")
    day[0] += timedelta(days=4)               # three days off: one beyond the free two
    r = quest.complete_step("bet-2")
    assert r["streak"] == 2 and r["shields"] == 0


def test_long_gap_resets_streak_but_keeps_xp(monkeypatch):
    day = [date(2026, 1, 1)]
    monkeypatch.setattr(quest, "_today", lambda: day[0])
    quest.complete_step("bet-1")
    day[0] += timedelta(days=10)
    r = quest.complete_step("bet-2")
    assert r["streak"] == 1 and r["xp"] == 25


def test_parking_lot_and_daily_cap():
    for i in range(8):
        r = quest.park_idea(f"idea {i}")
    assert r["parked_total"] == 8
    assert r["xp"] == quest.MAX_PARKED_XP_PER_DAY      # capped, not farmable
    assert any(a["id"] == "parked-5" and a["unlocked"] for a in r["achievements"])
    iid = r["parked"][0]["id"]
    assert len(quest.resolve_idea(iid, "dropped")["parked"]) == 7
    with pytest.raises(ValueError):
        quest.park_idea("   ")
    with pytest.raises(ValueError):
        quest.resolve_idea(iid, "bogus")


def test_sprint_cannot_be_claimed_instantly(monkeypatch):
    t = [1000.0]
    monkeypatch.setattr(quest, "_now", lambda: t[0])
    quest.start_sprint(5)
    r = quest.finish_sprint()
    assert r["xp"] == 0 and r["sprints_done"] == 0
    t[0] += 5 * 60
    r = quest.finish_sprint()
    assert r["xp"] == 10 and r["sprints_done"] == 1 and r["active_sprint"] is None


def test_bad_sprint_length_and_no_sprint():
    with pytest.raises(ValueError):
        quest.start_sprint(3)
    with pytest.raises(ValueError):
        quest.finish_sprint()


def test_unstick_offline_returns_tinier_step():
    r = quest.unstick("blank page")
    assert r["source"] == "builtin" and r["hint"] and r["step_id"] == "bet-1"


def test_sprint_xp_stops_after_daily_limit_and_returns_next_day(monkeypatch):
    t, day = [1000.0], [date(2026, 1, 1)]
    monkeypatch.setattr(quest, "_now", lambda: t[0])
    monkeypatch.setattr(quest, "_today", lambda: day[0])

    def sprint():
        before = quest.view()["xp"]
        quest.start_sprint(25)
        t[0] += 25 * 60
        return quest.finish_sprint()["xp"] - before

    assert [sprint() for _ in range(6)] == [50, 50, 50, 50, 40, 0]   # 4 x 25 + the last 20 paid minutes
    r = quest.view()
    assert r["sprints_done"] == 6 and r["sprint_xp_minutes_left"] == 0
    day[0] += timedelta(days=1)
    assert quest.view()["sprint_xp_minutes_left"] == 120
    assert sprint() == 50


def test_rest_pays_once_per_day_and_keeps_streak(monkeypatch):
    day = [date(2026, 1, 1)]
    monkeypatch.setattr(quest, "_today", lambda: day[0])
    quest.complete_step("bet-1")
    day[0] += timedelta(days=1)
    r = quest.log_rest("dayoff")
    assert r["xp"] == 35 and r["streak"] == 2 and r["rested_today"] == ["dayoff"]
    assert any(a["id"] == "rested" and a["unlocked"] for a in r["achievements"])
    assert quest.log_rest("dayoff")["xp"] == 35
    assert quest.log_rest("break")["xp"] == 40
    day[0] += timedelta(days=1)
    assert quest.view()["rested_today"] == []
    with pytest.raises(ValueError):
        quest.log_rest("nap-forever")
