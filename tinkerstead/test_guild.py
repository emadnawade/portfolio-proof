"""The village workers: local only, one job at a time, and lessons kept only when usable."""
import pytest

from app import db, guild


def test_the_checkers_verdict_and_lesson_are_read_carefully():
    assert guild.verdict_of("FIX\n- too long\nLESSON: Count the words before finishing.") == (True, "Count the words before finishing.")
    assert guild.verdict_of("PASS\nAll met.\nLESSON: none") == (False, "")
    assert guild.verdict_of("PASS. Nothing to fix.")[0] is False  # the word fix inside a sentence is not a verdict
    assert guild.verdict_of("**FIX**\n**LESSON:** short") == (True, "")


def test_the_closest_lessons_are_given_first():
    lessons = ["Check the tone of emails.", "Count the bullet points.", "Name the audience."]
    assert guild.pick_lessons(lessons, "Write three bullet points", 1) == ["Count the bullet points."]


def test_a_failed_check_leads_to_one_rewrite_and_the_lesson_reaches_the_maker():
    seen = []

    def model(_model, system, user, _seed):
        seen.append(system + user)
        if system.startswith("You are the checker"):
            return "FIX\n- missing the word free\nLESSON: Use every required word."
        return "draft" if "Rewrite" not in system else "better draft"

    got = guild.work("m", "founders", "a job", ["Keep it short and plain."], say=model)
    assert got == {"result": "better draft", "lesson": "Use every required word.", "fixed": True}
    assert len(seen) == 4 and "Keep it short and plain." in seen[1]


def test_quick_is_one_call_with_the_persons_rules():
    seen = []
    got = guild.quick("m", "founders", "a job", ["Sign off as Sam."], say=lambda _m, _s, user: seen.append(user) or "done")
    assert got["result"] == "done" and got["lesson"] == "" and len(seen) == 1 and "Sign off as Sam." in seen[0]


def test_nothing_is_remembered_unless_the_person_keeps_it(monkeypatch, tmp_path):
    monkeypatch.delenv("FV_AUTH", raising=False)
    monkeypatch.setattr(guild, "FILE", tmp_path / "guild.json")
    monkeypatch.setattr(guild, "models", lambda: ["m"])
    monkeypatch.setattr(guild, "ask", lambda _m, system, _u, _s=None: "FIX\nLESSON: Always count the words." if "checker" in system else "text")
    monkeypatch.setattr(guild, "work", lambda m, v, g, rules, step: guild.verdict_of("LESSON: Always count the words.") and
                        {"result": "text", "lesson": "Always count the words.", "fixed": True})
    monkeypatch.setattr(guild.quest, "deed", lambda *a: None)
    monkeypatch.setattr(guild.threading, "Thread", lambda target, args, daemon: type("T", (), {"start": lambda self: target(*args)})())
    guild.start({"goal": "write the thing", "village": "founders", "team": True})
    assert guild.village()["lessons"] == [] and guild.village()["quests"][0]["learned"] == "Always count the words."
    guild.keep({"village": "founders", "text": "Always count the words."})
    assert [x["text"] for x in guild.village()["lessons"]] == ["Always count the words."]


def test_it_never_runs_where_accounts_are_on(monkeypatch):
    monkeypatch.setenv("FV_AUTH", "1")
    assert db.auth_enabled()
    assert guild.village() == {"here": False}
    for call in (lambda: guild.start({}), lambda: guild.keep({}), guild.forget):
        with pytest.raises(Exception, match="portable"):
            call()
