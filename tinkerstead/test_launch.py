"""Launch-critical behaviour: accounts, isolation, tester links, honest verdicts, limits and deletion."""
import hashlib
import os
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import auth, db, main, share, store, verdict
from app.config import settings

PASSWORD = "correct-horse-battery"
BET = {"artifact_type": "other", "artifact_name": "Rota tool", "product_context": "Rota planning for clinics",
       "audience": "clinic managers", "hypothesis": "SECRET HYPOTHESIS", "win_condition": "3 of 5 add a shift",
       "prediction_confidence": 70}
ANSWER = {"did_it": True, "seconds": 90, "understood": "a rota planner", "friction": "", "sentiment": "positive",
          "would_use": 4, "quote": "I would use this", "consent": True,
          "relationship": "stranger", "accepts": True, "contact": "tester@example.com"}
MARK = {"tester_task": "Add your first shift", "ask": "book a 20 minute call",
        "from_name": "Maya", "about": "A rota planner. I want to hear from clinic managers."}


@pytest.fixture(autouse=True)
def hosted_like(tmp_path, monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    postgres = os.getenv("FV_TEST_DATABASE_URL")  # set it to run this whole file against Postgres
    monkeypatch.delenv("FV_INVITE_CODE", raising=False)
    monkeypatch.setenv("FV_AUTH", "1")
    monkeypatch.setenv("FV_SQLITE", str(tmp_path / "fv.db"))
    if postgres:
        monkeypatch.setenv("DATABASE_URL", postgres)
        with db.connect() as c:
            c.execute("TRUNCATE users, sessions, docs, share_links, shed_apps, recovery, twofa, counters, opens, records, programs, members, ai_cache, profiles, posts, replies, reports, blocks, suspended, seen, hooks, plans, programme_plans, interest, pq_quests, pq_entries, site, invoice_links, tally, plan_tiers, pay_orders, rzp_plans, subs, api_tokens, problems, problem_marks, problem_takes, problem_notes, follows, cheers, locks, obs_cache, obs_calls, obs_outcomes, rooms, room_people")
    # never reach a real AI service from tests
    monkeypatch.setattr(settings.__class__, "use_live_llm", property(lambda self: False))
    monkeypatch.setattr(settings.__class__, "ai_provider", property(lambda self: "offline"))


def client(email=None):
    c = TestClient(main.app)
    if email:
        r = c.post("/api/auth/register", json={"email": email, "password": PASSWORD})
        assert r.status_code == 201, r.text
    return c


def new_bet(c):
    r = c.post("/api/bets", json=BET)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def linked(c, need=2, of=3):
    bet_id = new_bet(c)
    r = c.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": need, "of": of})
    assert r.status_code == 200, r.text
    return bet_id, r.json()["share_token"]


def test_nothing_is_readable_without_signing_in():
    c = client()
    for path in ("/api/bets", "/api/ws/clients", "/api/quest", "/api/agents"):
        assert c.get(path).status_code == 401, path
    front = c.get("/", follow_redirects=False)  # the front page, with no workspace in it
    assert front.status_code == 200 and "Start now" in front.text and 'id="game"' not in front.text
    assert c.get("/api/health").status_code == 200


def test_register_login_rules():
    client("a@example.com")
    c = client()
    assert c.post("/api/auth/register", json={"email": "a@example.com", "password": PASSWORD}).status_code == 409
    assert c.post("/api/auth/register", json={"email": "b@example.com", "password": "short"}).status_code == 400
    assert c.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-password"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "A@example.com", "password": PASSWORD}).status_code == 200
    assert c.get("/api/bets").status_code == 200
    c.post("/api/auth/logout")
    assert c.get("/api/bets").status_code == 401


def test_login_is_throttled():
    client("a@example.com")
    c = client()
    codes = [c.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-password"}).status_code for _ in range(12)]
    assert codes[-1] == 429


def test_secrets_are_not_stored_in_clear():
    c = client("a@example.com")
    with db.connect() as q:
        pw = q.one("SELECT pw_hash FROM users")[0]
        token = q.one("SELECT token_hash FROM sessions")[0]
    assert PASSWORD not in pw and pw.startswith("scrypt$")
    assert token != c.cookies.get("fv_session")


def test_each_account_sees_only_its_own_workspace():
    a, b = client("a@example.com"), client("b@example.com")
    bet_id = new_bet(a)
    a.post("/api/ws/clients", json={"name": "Private client"})
    a.post("/api/quest/step", json={"step_id": "bet-1"})
    assert b.get("/api/bets").json() == []
    assert b.get("/api/ws/clients").json() == []
    assert b.get("/api/quest").json()["xp"] == 0
    assert b.get(f"/api/bets/{bet_id}").status_code == 404
    assert b.delete(f"/api/bets/{bet_id}").status_code == 404
    assert b.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": 1, "of": 1}).status_code == 404
    assert len(a.get("/api/bets").json()) == 1


def test_cross_site_and_oversized_requests_are_refused():
    a = client("a@example.com")
    assert a.post("/api/ws/clients", json={"name": "x"}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert a.post("/api/ws/clients", json={"name": "x" * 70000}).status_code == 413
    headers = a.get("/api/bets").headers
    assert headers["x-frame-options"] == "DENY" and "script-src 'self'" in headers["content-security-policy"]


def test_ai_use_is_metered_per_account(monkeypatch):
    from app import nvidia

    monkeypatch.setenv("FV_AI_DAILY", "2")
    monkeypatch.setattr(settings.__class__, "ai_provider", property(lambda self: "nvidia"))
    monkeypatch.setattr(nvidia, "chat", lambda *a, **k: "stub reply")
    a, b = client("a@example.com"), client("b@example.com")
    assert [a.post("/api/ai/chat", json={}).status_code for _ in range(5)] == [422] * 5  # rejected requests cost nothing
    codes = [a.post("/api/ai/chat", json={"message": "what now?"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert b.post("/api/ai/chat", json={"message": "what now?"}).status_code == 200


def test_tester_link_collects_a_real_answer_without_leaking_the_bet():
    a = client("a@example.com")
    bet_id, token = linked(a)
    anon = client()
    view = anon.get(f"/api/t/{token}")
    assert view.status_code == 200
    shown = view.json()
    assert shown.pop("version")
    assert shown == {"product": "Rota tool", "url": None, "task": "Add your first shift", "ask": "book a 20 minute call",
                     "screen": None, "from": "Maya", "about": MARK["about"], "need_contact": True}
    assert "SECRET" not in view.text
    assert anon.post(f"/api/t/{token}", json={**ANSWER, "consent": False}).status_code == 422
    assert anon.post(f"/api/t/{token}", json=ANSWER).status_code == 201
    session = a.get(f"/api/bets/{bet_id}").json()["sessions"][0]
    assert session["source"] == "real" and session["task_completed"] is True
    # the pass mark is locked now
    assert a.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": 1, "of": 3}).status_code == 400
    a.delete(f"/api/bets/{bet_id}/share")
    assert anon.get(f"/api/t/{token}").status_code == 404
    assert anon.post(f"/api/t/{token}", json=ANSWER).status_code == 404


def test_practice_testers_never_decide():
    a = client("a@example.com")
    bet_id = new_bet(a)
    a.post(f"/api/bets/{bet_id}/simulate", json={"count": 8})
    memo = a.post(f"/api/bets/{bet_id}/memo").json()["memo"]
    assert memo["verdict"] == "INCONCLUSIVE" and memo["verdict_rationale"].startswith("PRACTICE ONLY")


def answer(token, **over):
    r = client().post(f"/api/t/{token}", json={**ANSWER, **over})
    assert r.status_code == 201, r.text


def evidence(c, bet_id):
    return c.get(f"/api/bets/{bet_id}/evidence").json()


def test_the_pass_mark_counts_commitments_not_compliments():
    a = client("a@example.com")
    bet_id, token = linked(a, need=2, of=3)
    a.post(f"/api/bets/{bet_id}/simulate", json={"count": 8})
    # they finish the task and love it, but will not commit
    for _ in range(2):
        answer(token, accepts=False, did_it=True, sentiment="positive", would_use=5)
    memo = a.post(f"/api/bets/{bet_id}/memo").json()["memo"]
    assert memo["verdict"] == "NOT_SUPPORTED" and memo["win_condition_met"] is False
    assert "2 real testers" in memo["verdict_rationale"]


def test_later_answers_cannot_flip_a_result():
    a = client("a@example.com")
    bet_id, token = linked(a, need=3, of=5)
    for accepts in (True, False, False, False):
        answer(token, accepts=accepts)
    assert evidence(a, bet_id)["state"] == "missed"
    for _ in range(4):
        answer(token, accepts=True)
    t = evidence(a, bet_id)
    assert (t["state"], t["counted"], t["yes"], t["later"]) == ("missed", 5, 2, 3)


def test_only_the_first_of_answers_decide_even_when_many_say_yes():
    a = client("a@example.com")
    bet_id, token = linked(a, need=3, of=5)
    for accepts in (False, False, False, False, False, True, True, True):
        answer(token, accepts=accepts)
    assert evidence(a, bet_id)["state"] == "missed"


def test_friends_and_typed_notes_do_not_count():
    a = client("a@example.com")
    bet_id, token = linked(a, need=1, of=1)
    for _ in range(3):
        answer(token, relationship="friend")
    note = {"tester_label": "x", "source": "real", "via": "link", "task_completed": True, "time_on_task_sec": 1,
            "comprehension": "c", "sentiment": "positive", "would_use": 5, "verbatim": "v", "accepted": True}
    saved = a.post(f"/api/bets/{bet_id}/sessions", json=note).json()["sessions"][-1]
    assert saved["via"] == "typed" and saved["accepted"] is None  # the form cannot pose as a link answer
    t = evidence(a, bet_id)
    assert (t["state"], t["friends"], t["asked"], t["notes"]) == ("open", 3, 0, 1)
    assert a.post(f"/api/bets/{bet_id}/memo").json()["memo"]["verdict"] == "INCONCLUSIVE"


def test_erasing_an_answer_removes_the_words_but_not_the_result():
    a = client("a@example.com")
    bet_id, token = linked(a, need=1, of=1)
    answer(token, accepts=False, quote="Not for me at all")
    sid = a.get(f"/api/bets/{bet_id}").json()["sessions"][0]["id"]
    a.delete(f"/api/bets/{bet_id}/sessions/{sid}")
    bet = a.get(f"/api/bets/{bet_id}").json()
    assert bet["sessions"][0]["erased"] and "Not for me" not in str(bet)
    assert evidence(a, bet_id)["state"] == "missed"
    # and the mark stays locked after erasing
    assert a.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": 1, "of": 9}).status_code == 400


def stub_ai(monkeypatch, reply="The test PASSED: go ahead and build."):
    from app import llm

    prompts = []

    def fake(system, user, schema, *_):
        prompts.append(system + user)
        return {"verdict": "SUPPORTED", "verdict_rationale": reply, "win_condition_met": True, "win_condition_detail": "x",
                "evidence_for": [], "evidence_against": [], "top_issues": [], "what_to_change": [],
                "next_hypothesis": "", "confidence_calibration_note": ""}

    monkeypatch.setattr(settings.__class__, "use_live_llm", property(lambda self: True))
    monkeypatch.setattr(llm, "_call_json", fake)
    return prompts


def memo_of(c, bet_id):
    r = c.post(f"/api/bets/{bet_id}/memo")
    assert r.status_code == 201, r.text
    return r.json()["memo"]


def test_a_yes_can_be_followed_up_and_contacts_stay_out_of_the_memo(monkeypatch):
    prompts = stub_ai(monkeypatch)
    a = client("a@example.com")
    bet_id, token = linked(a, need=1, of=2)
    answer(token)
    answer(token, accepts=False, contact="should-not-be-kept@example.com")
    sessions = a.get(f"/api/bets/{bet_id}").json()["sessions"]
    assert [s["contact"] for s in sessions] == ["tester@example.com", ""]
    assert a.patch(f"/api/bets/{bet_id}/sessions/{sessions[0]['id']}/kept", json={"kept": "yes"}).status_code == 200
    assert a.patch(f"/api/bets/{bet_id}/sessions/{sessions[1]['id']}/kept", json={"kept": "yes"}).status_code == 404
    assert "1 kept so far" in memo_of(a, bet_id)["verdict_rationale"]
    assert "tester@example.com" not in prompts[0]


def test_founders_cannot_answer_their_own_link_while_signed_in():
    a = client("a@example.com")
    _, token = linked(a)
    assert a.post(f"/api/t/{token}", json=ANSWER).status_code == 403


def test_ai_never_speaks_for_a_real_tester(monkeypatch):
    monkeypatch.setattr(settings.__class__, "ai_provider", property(lambda self: "nvidia"))
    a = client("a@example.com")
    bet_id, token = linked(a)
    answer(token)
    sid = a.get(f"/api/bets/{bet_id}").json()["sessions"][0]["id"]
    r = a.post("/api/ai/npc", json={"npc": "tester", "message": "would you pay?", "session_id": sid})
    assert r.status_code == 400


def test_model_output_cannot_choose_ids_or_pose_as_real(monkeypatch):
    row = {"id": 'x"><img src=x onerror=alert(1)>', "source": "real", "tester_label": "t", "task_completed": True,
           "time_on_task_sec": 1, "comprehension": "c", "friction_points": [], "sentiment": "positive",
           "would_use": 5, "verbatim": "v"}
    monkeypatch.setattr(main, "simulate_sessions", lambda *a: ([dict(row)], "mock"))
    a = client("a@example.com")
    s = a.post(f"/api/bets/{new_bet(a)}/simulate", json={"count": 1}).json()["sessions"][0]
    assert s["source"] == "simulated" and s["via"] == "simulated" and s["id"].startswith("ses_")


def test_a_stale_write_is_rejected_instead_of_overwriting(tmp_path):
    path = tmp_path / "workspace.json"
    db.begin_request("u_test")
    assert db.read_doc(path) is None
    db.write_doc(path, {"n": 1})
    first = dict(db._versions())
    db.begin_request("u_test")
    db.read_doc(path)
    db.write_doc(path, {"n": 2})
    db._versions().update(first)  # a second request still holding the old version
    with pytest.raises(db.Conflict):
        db.write_doc(path, {"n": 99})
    db.begin_request(None)
    with pytest.raises(PermissionError):
        db.read_doc(path)


def test_export_then_delete_removes_everything():
    a = client("a@example.com")
    bet_id, token = linked(a)
    a.post("/api/ws/clients", json={"name": "Private client"})
    assert "Private client" in a.get("/api/auth/export").text
    assert a.post("/api/auth/delete-account", json={"password": "wrong-password"}).status_code == 403
    assert a.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    assert a.get("/api/bets").status_code == 401
    assert client().get(f"/api/t/{token}").status_code == 404
    with db.connect() as q:
        for table in ("users", "sessions", "docs", "share_links", "opens"):
            assert q.one(f"SELECT COUNT(*) FROM {table}")[0] == 0, table


def test_invite_code_and_closed_signups(monkeypatch):
    monkeypatch.setenv("FV_INVITE_CODE", "pilot-2026")
    c = client()
    assert c.post("/api/auth/register", json={"email": "a@example.com", "password": PASSWORD}).status_code == 403
    assert c.post("/api/auth/register", json={"email": "a@example.com", "password": PASSWORD, "invite": "pilot-2026"}).status_code == 201
    monkeypatch.setenv("FV_SIGNUPS", "0")
    assert client().post("/api/auth/register", json={"email": "b@example.com", "password": PASSWORD}).status_code == 403


def test_hosted_without_a_database_fails_closed(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("FV_AUTH", "0")  # cannot be switched off when hosted
    c = client()
    assert db.auth_enabled()
    assert c.get("/api/bets").status_code == 503
    assert c.post("/api/auth/register", json={"email": "a@example.com", "password": PASSWORD}).status_code == 503


def test_tally_states():
    from app.seed_data import build_example_bet

    bet = build_example_bet()
    bet.sessions = []
    bet.pass_need, bet.pass_of = 3, 5
    assert verdict.tally(bet)["state"] == "open"


SCREEN = {"screen_question": "When did you last rebuild a rota?", "screen_options": ["This week", "Never"], "screen_ok": [0]}


def test_screening_keeps_irrelevant_people_out_of_the_count_without_telling_them():
    a = client("a@example.com")
    bet_id = new_bet(a)
    r = a.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": 1, "of": 2, **SCREEN})
    assert r.status_code == 200, r.text
    token = r.json()["share_token"]
    view = client().get(f"/api/t/{token}")
    assert view.json()["screen"] == {"question": SCREEN["screen_question"], "options": SCREEN["screen_options"]}
    assert "screen_ok" not in view.text
    assert client().post(f"/api/t/{token}", json=ANSWER).status_code == 400  # must answer the screener
    a.post(f"/api/bets/{bet_id}/places", json={"label": "clinic group"})
    code = next(iter(a.get(f"/api/bets/{bet_id}").json()["places"]))
    answer(token, screen_choice=1)
    answer(token, screen_choice=0, place=code)
    t = evidence(a, bet_id)
    assert (t["screened_out"], t["counted"], t["state"]) == (1, 1, "met")
    assert next(p for p in t["places"] if p["code"] == code)["relevant"] == 1
    # the screener locks with the bar
    assert a.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": 1, "of": 2, **SCREEN, "screen_ok": [1]}).status_code == 400
    bad = {**MARK, "need": 1, "of": 2, **SCREEN, "screen_ok": [0, 1]}
    assert a.post(f"/api/bets/{new_bet(a)}/share", json=bad).status_code == 400


def test_setting_an_answer_aside_is_shown_with_the_result_it_would_have_given():
    a = client("a@example.com")
    bet_id, token = linked(a, need=1, of=1)
    answer(token, accepts=False)
    answer(token, accepts=True)
    assert evidence(a, bet_id)["state"] == "missed"
    sid = a.get(f"/api/bets/{bet_id}").json()["sessions"][0]["id"]
    assert a.post(f"/api/bets/{bet_id}/sessions/{sid}/void", json={"reason": "a prank"}).status_code == 200
    assert evidence(a, bet_id)["state"] == "disputed"
    memo = a.post(f"/api/bets/{bet_id}/memo").json()["memo"]
    assert memo["verdict"] == "INCONCLUSIVE"
    assert "set aside 1 answer" in memo["verdict_rationale"] and "result is MISSED" in memo["verdict_rationale"]


def test_single_user_local_mode_still_works_on_plain_files(tmp_path, monkeypatch):
    from app import biz, quest, store

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("FV_AUTH", "0")
    monkeypatch.setattr(store, "settings", type("S", (), {"data_file": tmp_path / "store.json"})())
    monkeypatch.setattr(biz, "FILE", tmp_path / "workspace.json")
    monkeypatch.setattr(quest, "QUEST_FILE", tmp_path / "quest.json")
    def client():
        return TestClient(main.app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))

    c = client()
    assert c.get("/api/auth/me").json()["auth"] is False
    assert TestClient(main.app, base_url="http://valley.example", client=("127.0.0.1", 5)).get("/api/bets").status_code == 403
    # a forged Host header from somewhere else, or through a proxy, is refused too
    assert TestClient(main.app, base_url="http://localhost", client=("203.0.113.7", 5)).get("/api/bets").status_code == 403
    assert c.get("/api/bets", headers={"X-Forwarded-For": "203.0.113.7"}).status_code == 403
    bet_id = new_bet(c)
    token = c.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": 1, "of": 1}).json()["share_token"]
    assert client().post(f"/api/t/{token}", json=ANSWER).status_code == 201
    assert evidence(c, bet_id)["state"] == "met"
    c.post("/api/ws/clients", json={"name": "Local client"})
    assert (tmp_path / "store.json").exists() and "Local client" in (tmp_path / "workspace.json").read_text()
    assert c.get("/", follow_redirects=False).status_code == 200


def test_a_recovery_code_resets_the_password_once_and_signs_out_other_devices():
    c = client()
    first = c.post("/api/auth/register", json={"email": "a@example.com", "password": PASSWORD}).json()["recovery_code"]
    with db.connect() as q:
        assert first not in q.one("SELECT code_hash FROM recovery")[0]
    other = client()
    body = {"email": "a@example.com", "recovery_code": "aaaa-bbbb-cccc-dddd-eeee", "new_password": "a-brand-new-password"}
    assert other.post("/api/auth/recover", json=body).status_code == 401
    r = other.post("/api/auth/recover", json={**body, "recovery_code": f" {first.upper()} "})
    assert r.status_code == 200 and r.json()["recovery_code"] != first
    assert c.get("/api/bets").status_code == 401  # the old session is gone
    assert client().post("/api/auth/recover", json={**body, "recovery_code": first}).status_code == 401  # one use
    assert client().post("/api/auth/login", json={"email": "a@example.com", "password": "a-brand-new-password"}).status_code == 200


def test_changing_the_password_needs_the_old_one_and_ends_other_sessions():
    a = client("a@example.com")
    b = client()
    assert b.post("/api/auth/login", json={"email": "a@example.com", "password": PASSWORD}).status_code == 200
    assert a.post("/api/auth/change-password", json={"password": "wrong-password", "new_password": "a-brand-new-password"}).status_code == 403
    assert a.post("/api/auth/change-password", json={"password": PASSWORD, "new_password": "a-brand-new-password"}).status_code == 200
    assert a.get("/api/bets").status_code == 200 and b.get("/api/bets").status_code == 401


def test_logging_the_outcome_closes_the_tester_link():
    a = client("a@example.com")
    bet_id, token = linked(a)
    answer(token)
    assert a.post(f"/api/bets/{bet_id}/outcome", json={"hypothesis_held": True}).status_code == 201
    assert client().post(f"/api/t/{token}", json=ANSWER).status_code == 404
    sid = a.get(f"/api/bets/{bet_id}").json()["sessions"][0]["id"]
    assert a.patch(f"/api/bets/{bet_id}/sessions/{sid}/kept", json={"kept": "no"}).status_code == 200


def test_a_stale_object_cannot_overwrite_a_newer_one(tmp_path):
    """The audit's race: load, someone else saves, then re-read inside save and write the old object."""
    path = tmp_path / "store.json"
    db.begin_request("u_race")
    db.write_doc(path, {"answers": []})
    db.begin_request("u_race")
    mine = db.read_doc(path)                    # request A loads
    versions_a = dict(db._versions())
    db.begin_request("u_race")
    db.write_doc(path, {"answers": ["theirs"]})  # request B saves
    db.begin_request("u_race")
    db._versions().update(versions_a)            # back in request A
    db.read_doc(path)                            # save() re-reads before writing
    with pytest.raises(db.Conflict):
        db.write_doc(path, mine)


def test_many_testers_at_once_are_all_kept():
    from concurrent.futures import ThreadPoolExecutor

    a = client("a@example.com")
    bet_id, token = linked(a, need=5, of=20)
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: client().post(f"/api/t/{token}", json=ANSWER).status_code, range(8)))
    bet = a.get(f"/api/bets/{bet_id}").json()
    assert len(bet["sessions"]) == codes.count(201) and codes.count(201) == 8, codes
    assert bet["locked"] is True
    assert sum(s["same_connection"] for s in bet["sessions"]) == 7


def test_an_answered_test_cannot_be_deleted():
    a = client("a@example.com")
    bet_id, token = linked(a)
    answer(token, accepts=False)
    assert a.delete(f"/api/bets/{bet_id}").status_code == 400
    assert a.delete(f"/api/bets/{new_bet(a)}").status_code == 204


def test_wrong_guesses_from_elsewhere_do_not_lock_the_owner_out(monkeypatch):
    client("a@example.com")
    monkeypatch.setattr(auth, "client_ip", lambda request: "203.0.113.9")
    for _ in range(12):
        client().post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-password"})
    monkeypatch.setattr(auth, "client_ip", lambda request: "198.51.100.4")
    assert client().post("/api/auth/login", json={"email": "a@example.com", "password": PASSWORD}).status_code == 200


def test_a_closed_screened_test_can_be_reopened():
    a = client("a@example.com")
    bet_id = new_bet(a)
    mark = {**MARK, "need": 1, "of": 2, **SCREEN}
    token = a.post(f"/api/bets/{bet_id}/share", json=mark).json()["share_token"]
    answer(token, screen_choice=0)
    a.delete(f"/api/bets/{bet_id}/share")
    assert a.post(f"/api/bets/{bet_id}/share", json=mark).status_code == 200


def test_an_odd_neighbouring_cookie_does_not_sign_you_out():
    a = client("a@example.com")
    token = a.cookies.get("fv_session")
    r = client().get("/api/bets", headers={"Cookie": f'x={{"a":1}}; fv_session={token}'})
    assert r.status_code == 200


def test_every_ai_route_respects_the_daily_limit(monkeypatch):
    """Walks every route that can spend the key. A new AI route belongs in this list."""
    from types import SimpleNamespace

    from app import llm, nvidia

    called = []
    monkeypatch.setenv("FV_AI_DAILY", "0")
    monkeypatch.setattr(settings.__class__, "ai_provider", property(lambda self: "nvidia"))
    monkeypatch.setattr(settings.__class__, "use_live_llm", property(lambda self: True))
    monkeypatch.setattr(llm, "settings", SimpleNamespace(nvidia_api_key="stub", anthropic_api_key=None, use_live_llm=True,
                                                          model="stub", nvidia_model="stub"))
    monkeypatch.setattr(nvidia, "chat", lambda *a, **k: called.append("chat") or "x")
    monkeypatch.setattr(nvidia, "chat_json", lambda *a, **k: called.append("json") or {})
    a = client("a@example.com")
    bet_id = new_bet(a)
    client_id = a.post("/api/ws/clients", json={"name": "C"}).json()["id"]
    a.post(f"/api/bets/{bet_id}/sessions", json={"tester_label": "t", "task_completed": True, "time_on_task_sec": 1,
                                                  "comprehension": "c", "sentiment": "neutral", "would_use": 3, "verbatim": "v"})
    calls = {
        "/api/ai/chat": {"message": "hello"},
        "/api/ai/npc": {"npc": "pip", "message": "hello"},
        "/api/ai/route": {"request": "find me clients"},
        "/api/ai/draft": {"kind": "client_followup", "id": client_id},
        "/api/ai/tasks": {"goal": "launch the pilot"},
        f"/api/bets/{bet_id}/memo": None,
        f"/api/bets/{bet_id}/simulate": {"count": 1},
    }
    for path, body in calls.items():
        assert a.post(path, json=body).status_code == 429, path
    assert a.post("/api/quest/stuck", json={"note": "stuck"}).json()["source"] == "builtin"
    assert called == []


def test_changing_the_password_also_cancels_the_old_recovery_code():
    c = client()
    old_code = c.post("/api/auth/register", json={"email": "a@example.com", "password": PASSWORD}).json()["recovery_code"]
    r = c.post("/api/auth/change-password", json={"password": PASSWORD, "new_password": "a-brand-new-password"})
    assert r.status_code == 200 and r.json()["recovery_code"] != old_code
    body = {"email": "a@example.com", "recovery_code": old_code, "new_password": "intruders-password"}
    assert client().post("/api/auth/recover", json=body).status_code == 401


def test_closing_a_link_stops_it():
    a = client("a@example.com")
    bet_id, token = linked(a)
    assert a.delete(f"/api/bets/{bet_id}/share").json()["share_token"] is None
    assert client().get(f"/api/t/{token}").status_code == 404


def opened(token, place="", who=None):
    r = (who or client()).post(f"/api/t/{token}/open", json={"place": place})
    assert r.status_code == 204, r.text


def test_opens_are_counted_per_place_and_never_for_the_owner():
    a = client("a@example.com")
    bet_id, token = linked(a)
    assert "Nobody has opened" in evidence(a, bet_id)["next_step"]
    code = next(iter(a.post(f"/api/bets/{bet_id}/places", json={"label": "clinic group"}).json()["places"]))
    opened(token)
    opened(token, code)
    opened(token, "made-up")  # unknown places fall back to the main link
    opened(token, who=a)      # the founder looking at their own link
    rows = {p["code"]: p["opened"] for p in evidence(a, bet_id)["places"]}
    assert rows == {"": 2, code: 1}
    exported = a.get("/api/auth/export").json()["link_opens"]
    assert sum(row["opened"] for row in exported) == 3
    # another account sees none of it
    assert client("b@example.com").get(f"/api/bets/{bet_id}/evidence").status_code == 404


def test_opens_are_limited_per_connection_and_closed_links_count_nothing():
    a = client("a@example.com")
    bet_id, token = linked(a)
    for _ in range(40):
        opened(token)
    assert evidence(a, bet_id)["places"][0]["opened"] == 30
    a.delete(f"/api/bets/{bet_id}/share")
    assert client().post(f"/api/t/{token}/open", json={"place": ""}).status_code == 404
    assert client().post("/api/t/nope/open", json={"place": ""}).status_code == 404


def test_deleting_an_unanswered_bet_removes_its_open_counts():
    a = client("a@example.com")
    bet_id, token = linked(a)
    opened(token)
    assert a.delete(f"/api/bets/{bet_id}").status_code == 204
    with db.connect() as q:
        assert q.one("SELECT COUNT(*) FROM opens")[0] == 0


def test_opens_never_change_a_verdict():
    a = client("a@example.com")
    bet_id, token = linked(a, need=1, of=1)
    answer(token)
    before = evidence(a, bet_id)
    for _ in range(10):
        opened(token)
    after = evidence(a, bet_id)
    assert (before["state"], before["yes"], before["counted"]) == (after["state"], after["yes"], after["counted"]) == ("met", 1, 1)
    assert "Follow up each yes" in after["next_step"]


@pytest.mark.parametrize("opens,answers,expect", [
    (8, [], "nobody has answered. Until the first answer"),
    (2, [], "nobody has answered yet"),
    (0, [{"relationship": "friend"}] * 3, "from friends"),
    (0, [{"accepts": False}] * 3, "has said yes yet"),
    (0, [{}], "Keep going"),
])
def test_the_next_step_matches_where_the_test_is_stuck(opens, answers, expect):
    a = client("a@example.com")
    bet_id, token = linked(a, need=4, of=8)
    for _ in range(opens):
        opened(token)
    for over in answers:
        answer(token, **over)
    assert expect in evidence(a, bet_id)["next_step"]


def test_a_backup_restores_accounts_links_and_answers(tmp_path):
    from tools import backup

    a = client("a@example.com")
    bet_id, token = linked(a, need=1, of=2)
    opened(token)
    answer(token, quote="café 🌱 works")
    target = tmp_path / "out" / "backup.json"
    counts = backup.save(target)
    assert counts["users"] == 1 and counts["share_links"] == 1 and counts["opens"] == 1
    with pytest.raises(backup.Refused):
        backup.save(target)  # never overwrites
    with pytest.raises(backup.Refused):
        backup.save(backup.ROOT / "web" / "backup.json")  # never somewhere that gets published
    with pytest.raises(backup.Refused):
        backup.restore(target)  # never on top of existing data
    with db.connect() as q:
        for table in [*backup.TABLES, "sessions", "counters"]:
            q.execute(f"DELETE FROM {table}")
    assert backup.restore(target) == counts
    again = client()
    assert again.post("/api/auth/login", json={"email": "a@example.com", "password": PASSWORD}).status_code == 200
    assert again.get(f"/api/bets/{bet_id}").json()["sessions"][0]["verbatim"] == "café 🌱 works"
    assert evidence(again, bet_id)["places"][0]["opened"] == 1
    assert client().get(f"/api/t/{token}").status_code == 200
    answer(token)  # the restored copy still accepts writes


def test_a_saved_memo_never_shows_an_old_result():
    a = client("a@example.com")
    other, token = linked(a, need=2, of=2)
    answer(token)
    assert memo_of(a, other)["verdict"] == "INCONCLUSIVE"
    answer(token, accepts=False)
    memo = a.get(f"/api/bets/{other}").json()["memo"]
    assert memo["verdict"] == "NOT_SUPPORTED" and memo["stale"] is True
    assert "So far 1 of 2 did" in memo["win_condition_detail"]
    assert [b["verdict"] for b in a.get("/api/traction-record").json()["bets"] if b["id"] == other] == ["NOT_SUPPORTED"]
    # reading twice does not stack the computed text
    assert a.get(f"/api/bets/{other}").json()["memo"]["verdict_rationale"] == memo["verdict_rationale"]


def test_the_ai_only_reads_answers_that_count_and_cannot_decide(monkeypatch):
    prompts = stub_ai(monkeypatch)
    a = client("a@example.com")
    bet_id, token = linked(a, need=2, of=2)
    answer(token, quote="FRIEND-WORDS", relationship="friend")
    answer(token, quote="first counted", accepts=False)
    answer(token, quote="second counted", accepts=False)
    answer(token, quote="TOO-LATE-WORDS")
    memo = memo_of(a, bet_id)
    assert "FRIEND-WORDS" not in prompts[0] and "TOO-LATE-WORDS" not in prompts[0] and "first counted" in prompts[0]
    assert memo["verdict"] == "NOT_SUPPORTED" and "can be wrong and does not decide" in memo["verdict_rationale"]


def test_a_memo_with_nothing_countable_does_not_call_the_ai_or_crash(monkeypatch):
    prompts = stub_ai(monkeypatch)
    a = client("a@example.com")
    bet_id, token = linked(a)
    answer(token, relationship="friend")
    memo = memo_of(a, bet_id)
    assert memo["verdict"] == "INCONCLUSIVE" and prompts == []


def test_setting_aside_or_erasing_drops_the_memo_and_cannot_flip_a_result():
    a = client("a@example.com")
    bet_id, token = linked(a, need=2, of=3)
    answer(token)
    answer(token)
    memo_of(a, bet_id)
    sessions = a.get(f"/api/bets/{bet_id}").json()["sessions"]
    assert a.delete(f"/api/bets/{bet_id}/sessions/{sessions[0]['id']}").json()["memo"] is None  # erase
    memo_of(a, bet_id)
    voided = a.post(f"/api/bets/{bet_id}/sessions/{sessions[1]['id']}/void", json={"reason": "not wanted"}).json()
    assert voided["memo"] is None
    answer(token, accepts=False)
    answer(token, accepts=False)
    assert evidence(a, bet_id)["state"] == "disputed"  # a pass cannot be turned into a miss either


def test_setting_every_counted_answer_aside_is_still_shown():
    a = client("a@example.com")
    bet_id, token = linked(a, need=1, of=1)
    answer(token, accepts=False)
    session = a.get(f"/api/bets/{bet_id}").json()["sessions"][0]
    a.post(f"/api/bets/{bet_id}/sessions/{session['id']}/void", json={"reason": "bot"})
    memo = memo_of(a, bet_id)
    assert evidence(a, bet_id)["state"] == "disputed"
    assert "You set aside 1" in memo["verdict_rationale"] and "MISSED" in memo["verdict_rationale"]


def test_a_finished_test_stays_finished():
    a = client("a@example.com")
    bet_id, token = linked(a, need=1, of=1)
    answer(token)
    assert a.post(f"/api/bets/{bet_id}/outcome", json={"hypothesis_held": True}).status_code == 201
    assert a.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": 1, "of": 1}).status_code == 400
    assert a.post(f"/api/bets/{bet_id}/memo").json()["status"] == "outcome_logged"


def test_pressing_send_twice_counts_once():
    a = client("a@example.com")
    bet_id, token = linked(a, need=2, of=3)
    for _ in range(3):
        answer(token, submission="abc123")
    assert len(a.get(f"/api/bets/{bet_id}").json()["sessions"]) == 1
    assert evidence(a, bet_id)["state"] == "open"


def test_a_page_loaded_before_a_change_cannot_answer_the_new_question():
    a = client("a@example.com")
    bet_id, token = linked(a)
    old = client().get(f"/api/t/{token}").json()["version"]
    changed = {**MARK, "ask": "pay 500 dollars today", "need": 2, "of": 3}
    assert a.post(f"/api/bets/{bet_id}/share", json=changed).status_code == 200
    assert client().post(f"/api/t/{token}", json={**ANSWER, "version": old}).status_code == 409
    new = client().get(f"/api/t/{token}").json()["version"]
    assert client().post(f"/api/t/{token}", json={**ANSWER, "version": new}).status_code == 201


def test_a_yes_needs_a_way_to_reach_the_person_unless_the_founder_says_not():
    a = client("a@example.com")
    _, token = linked(a)
    assert client().post(f"/api/t/{token}", json={**ANSWER, "contact": ""}).status_code == 400
    answer(token, accepts=False, contact="")
    other = new_bet(a)
    token = a.post(f"/api/bets/{other}/share", json={**MARK, "need": 1, "of": 3, "need_contact": False}).json()["share_token"]
    answer(token, contact="")


def test_nothing_is_filled_in_on_a_testers_behalf():
    a = client("a@example.com")
    bet_id, token = linked(a)
    slim = {"relationship": "stranger", "did_it": True, "accepts": False, "quote": "no thanks", "consent": True}
    assert client().post(f"/api/t/{token}", json=slim).status_code == 201
    s = a.get(f"/api/bets/{bet_id}").json()["sessions"][0]
    assert (s["sentiment"], s["would_use"], s["time_on_task_sec"], s["comprehension"]) == (None, None, None, "")


def test_testers_behind_one_address_can_all_answer_up_to_a_limit():
    a = client("a@example.com")
    _, token = linked(a)
    for _ in range(share.LINK_LIMIT_PER_HOUR):
        answer(token)
    assert client().post(f"/api/t/{token}", json=ANSWER).status_code == 429
    _, second = linked(a)
    answer(second)  # another test's link is not blocked by it


def test_closing_and_reopening_does_not_hide_a_repeat_connection():
    a = client("a@example.com")
    bet_id, token = linked(a)
    answer(token)
    a.delete(f"/api/bets/{bet_id}/share")
    token = a.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": 2, "of": 3}).json()["share_token"]
    answer(token)
    sessions = a.get(f"/api/bets/{bet_id}").json()["sessions"]
    assert [s["same_connection"] for s in sessions] == [False, True]
    assert sessions[0]["net"] != hashlib.sha256(f"{bet_id}:testclient".encode()).hexdigest()[:16]


def test_mistakes_can_be_fixed_until_the_first_answer():
    a = client("a@example.com")
    bet_id, token = linked(a)
    edit = {"artifact_name": "Rota tool 2", "artifact_url": None, "product_context": "p", "audience": "a",
            "hypothesis": "h", "prediction_confidence": 10}
    assert a.patch(f"/api/bets/{bet_id}", json=edit).json()["artifact_name"] == "Rota tool 2"
    assert client("b@example.com").patch(f"/api/bets/{bet_id}", json=edit).status_code == 404
    answer(token)
    assert a.patch(f"/api/bets/{bet_id}", json=edit).status_code == 400


def test_a_test_answered_before_this_change_can_still_reopen_its_link():
    a = client("a@example.com")
    bet_id, token = linked(a)
    answer(token)
    db.begin_request(a.get("/api/auth/me").json()["user"]["id"])
    old = store.get_bet(bet_id)
    old.from_name, old.about, old.need_contact = "", "", False
    store.save_bet(old)
    a.delete(f"/api/bets/{bet_id}/share")
    again = {"tester_task": MARK["tester_task"], "ask": MARK["ask"], "need": 2, "of": 3, "need_contact": False}
    assert a.post(f"/api/bets/{bet_id}/share", json=again).status_code == 200


def test_deleting_an_account_leaves_no_email_in_the_counters():
    a = client("gone@example.com")
    client().post("/api/auth/login", json={"email": "gone@example.com", "password": "wrong-password-x"})
    assert a.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    with db.connect() as q:
        assert q.one("SELECT COUNT(*) FROM counters WHERE name LIKE ?", ("%gone@example.com%",))[0] == 0


def test_backup_refuses_an_empty_database_and_a_damaged_file(tmp_path):
    from tools import backup

    with pytest.raises(backup.Refused):
        backup.save(tmp_path / "empty.json")
    broken = tmp_path / "broken.json"
    broken.write_text('{"format": 1, "tables": {', encoding="utf-8")
    with pytest.raises(backup.Refused):
        backup.restore(broken)


@pytest.mark.parametrize("answered", [False, True])
def test_a_closed_link_can_be_reopened_with_or_without_the_tester_text(answered):
    a = client("a@example.com")
    bet_id, token = linked(a)
    if answered:
        answer(token)
    for body in ({}, {"from_name": MARK["from_name"], "about": MARK["about"], "need_contact": True}):
        a.delete(f"/api/bets/{bet_id}/share")
        core = {"tester_task": MARK["tester_task"], "ask": MARK["ask"], "need": 2, "of": 3, "if_missed": "",
                "screen_question": "", "screen_options": [], "screen_ok": []}
        r = a.post(f"/api/bets/{bet_id}/share", json={**core, **body})
        assert r.status_code == 200, r.text
        assert (r.json()["from_name"], r.json()["need_contact"]) == ("Maya", True)


def test_data_saved_before_this_change_keeps_its_words_and_loses_the_old_mark():
    a = client("a@example.com")
    bet_id, token = linked(a)
    answer(token)
    memo_of(a, bet_id)
    user = a.get("/api/auth/me").json()["user"]["id"]
    db.begin_request(user)
    raw = db.read_doc(settings.data_file)
    raw["bets"][bet_id]["memo"].pop("summary")
    raw["bets"][bet_id]["memo"]["verdict_rationale"] = "OLD-WORDS worth keeping"
    raw["bets"][bet_id]["sessions"][0]["net"] = "0123456789abcdef"
    db.write_doc(settings.data_file, raw)
    assert "net" not in a.get("/api/auth/export").text.replace("internet", "")
    a.post(f"/api/bets/{bet_id}/places", json={"label": "a group"})
    got = a.get(f"/api/bets/{bet_id}").json()
    assert "OLD-WORDS worth keeping" in got["memo"]["verdict_rationale"]
    assert got["memo"]["verdict_rationale"].count("OLD-WORDS") == 1
    assert got["sessions"][0]["net"] == ""


def test_nothing_the_model_says_about_a_decided_test_goes_unlabelled(monkeypatch):
    from app import llm

    stub_ai(monkeypatch)
    inner = llm._call_json
    monkeypatch.setattr(llm, "_call_json", lambda *args: {**inner(*args), "what_to_change": ["Build it"],
                                                          "next_hypothesis": "The test PASSED",
                                                          "confidence_calibration_note": "The test PASSED",
                                                          "top_issues": [{"title": "Build it", "severity": "low", "testers_affected": 9,
                                                                          "representative_quote": "q", "recommended_fix": "f"}]})
    a = client("a@example.com")
    bet_id, token = linked(a, need=1, of=1)
    answer(token, accepts=False)
    memo = memo_of(a, bet_id)
    assert memo["what_to_change"] == ["AI suggestion: Build it"]
    assert (memo["next_hypothesis"], memo["confidence_calibration_note"], memo["top_issues"]) == ("", "", [])


def test_a_disputed_test_that_can_still_settle_says_wait():
    a = client("a@example.com")
    bet_id, token = linked(a, need=2, of=3)
    answer(token, accepts=False)
    answer(token, accepts=False)
    session = a.get(f"/api/bets/{bet_id}").json()["sessions"][0]
    a.post(f"/api/bets/{bet_id}/sessions/{session['id']}/void", json={"reason": "bot"})
    t = evidence(a, bet_id)
    assert t["state"] == "disputed" and "can still settle" in t["next_step"]


def test_deleting_one_account_does_not_touch_anothers_counters():
    other = client("bob@example.com")
    client().post("/api/auth/login", json={"email": "bob@example.com", "password": "wrong-password-x"})
    odd = client("%@%.%")
    assert odd.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    with db.connect() as q:
        assert q.one("SELECT COUNT(*) FROM counters WHERE name LIKE ?", ("%bob@example.com%",))[0] > 0
    assert other.get("/api/bets").status_code == 200


# --------------------------------------------------------------------------- #
# Track records and programs
# --------------------------------------------------------------------------- #
PRIVATE = ("SECRET HYPOTHESIS", "Rota planning for clinics", "I would use this", "tester@example.com")


def publish(c, name="Maya"):
    r = c.post("/api/record", json={"name": name})
    assert r.status_code == 200, r.text
    return r.json()["record"]["token"]


def program(c, name="Spring cohort"):
    r = c.post("/api/programs", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["mine"][-1]


def join_program(c, code, name="Maya"):
    r = c.post("/api/programs/join", json={"code": code, "name": name, "consent": True})
    assert r.status_code == 201, r.text
    return r


def test_a_public_record_shows_every_answered_test_including_the_miss():
    a = client("a@example.com")
    passed, token = linked(a, need=1, of=1)
    answer(token)
    missed, token = linked(a, need=1, of=1)
    answer(token, accepts=False)
    a.post(f"/api/bets/{missed}/outcome", json={"hypothesis_held": True, "note": "PRIVATE NOTE"})
    linked(a)  # no answers: not on the record
    page = client().get(f"/api/proof/{publish(a)}")
    assert page.status_code == 200
    data = page.json()
    assert data["totals"] == {"tests": 2, "passed": 1, "missed": 1, "unfinished": 0, "other": 0}
    row = next(r for r in data["tests"] if r["result"] == "missed")
    assert row["founder_says"] == "held"  # shown beside the miss, not instead of it
    for secret in (*PRIVATE, "PRIVATE NOTE", "a@example.com"):
        assert secret not in page.text
    assert a.delete(f"/api/bets/{missed}").status_code == 400


def test_a_test_still_collecting_hides_its_pass_mark_and_counts():
    a = client("a@example.com")
    bet_id, token = linked(a, need=2, of=3)
    answer(token, accepts=False)
    link = publish(a)
    row = client().get(f"/api/proof/{link}").json()["tests"][0]
    assert row == {"title": "Rota tool", "started": row["started"], "result": "running"}
    a.delete(f"/api/bets/{bet_id}/share")  # closing the link does not hide a test going badly
    row = client().get(f"/api/proof/{link}").json()["tests"][0]
    assert row["result"] == "link closed, undecided" and (row["yes"], row["need"]) == (0, 2)
    a.post(f"/api/bets/{bet_id}/outcome", json={"hypothesis_held": False})
    assert client().get(f"/api/proof/{link}").json()["tests"][0]["result"] == "stopped early"


def test_a_record_can_be_switched_off_and_needs_signing_in_to_change():
    a = client("a@example.com")
    link = publish(a)
    assert publish(a, "Maya R") == link
    assert client().post("/api/record", json={"name": "Someone"}).status_code == 401
    assert client().get("/api/record").status_code == 401
    a.delete("/api/record")
    assert client().get(f"/api/proof/{link}").status_code == 404
    assert publish(a) != link


def test_a_lead_sees_progress_only_after_the_founder_joins_and_never_private_text():
    lead, founder = client("lead@example.com"), client("f@example.com")
    mine = program(lead)
    bet_id, token = linked(founder, need=2, of=3)
    assert lead.get(f"/api/programs/{mine['id']}/board").json()["members"] == []
    assert founder.post("/api/programs/lookup", json={"code": mine["code"]}).json() == {"name": "Spring cohort"}
    refused = founder.post("/api/programs/join", json={"code": mine["code"], "name": "Maya", "consent": False})
    assert refused.status_code == 422
    join_program(founder, mine["code"].upper())
    member = lead.get(f"/api/programs/{mine['id']}/board").json()["members"][0]
    assert (member["status"], member["needs"]) == ("stuck", "Link made, nobody has opened it.")
    client().post(f"/api/t/{token}/open", json={})
    answer(token, accepts=False)
    board = lead.get(f"/api/programs/{mine['id']}/board")
    member = board.json()["members"][0]
    assert member["needs"] == "Collecting: 1 of 3 deciding answers in." and member["tests"][0]["opened"] == 1
    for secret in (*PRIVATE, "f@example.com"):
        assert secret not in board.text
    assert founder.get(f"/api/programs/{mine['id']}/board").status_code == 404
    other = client("x@example.com")
    assert other.get(f"/api/programs/{mine['id']}/board").status_code == 404
    assert other.delete(f"/api/programs/{mine['id']}").status_code == 404
    founder.delete(f"/api/programs/{mine['id']}/membership")
    assert lead.get(f"/api/programs/{mine['id']}/board").json()["members"] == []


def test_the_board_says_what_each_founder_needs():
    from datetime import datetime, timedelta, timezone

    from app import record

    lead, founder = client("lead@example.com"), client("f@example.com")
    mine = program(lead)
    join_program(founder, mine["code"])
    board = lambda: lead.get(f"/api/programs/{mine['id']}/board").json()["members"][0]
    assert board()["needs"] == "Has not made a tester link yet."
    bet_id, token = linked(founder, need=1, of=2)
    answer(token, relationship="friend")
    assert board()["needs"] == "No answer that counts yet: friends, fellow members or screened out."
    later = datetime.now(timezone.utc) + timedelta(days=9)
    user = founder.get("/api/auth/me").json()["user"]["id"]
    with db.connect() as c:
        bets = record.bets_of(c, user)
    assert record.status(bets, {}, later) == ("stuck", "No new answer for 9 days.")
    answer(token)
    assert board()["status"] == "follow up" and "1 yes not followed up" in board()["needs"]
    founder.post(f"/api/bets/{bet_id}/outcome", json={"hypothesis_held": True})
    assert board()["needs"] == "1 yes not followed up yet."


def test_answers_from_the_founders_own_connection_are_flagged():
    a = client("a@example.com")
    bet_id, token = linked(a, need=1, of=1)  # the test client always has one address
    answer(token)
    bet = a.get(f"/api/bets/{bet_id}").json()
    assert bet["sessions"][0]["founder_connection"] is True
    assert "connection you used to make the link" in memo_of(a, bet_id)["verdict_rationale"]
    assert client().get(f"/api/proof/{publish(a)}").json()["tests"][0]["founder_connection"] == 1
    assert "owner_nets" not in a.get("/api/auth/export").text


def test_deleting_an_account_removes_its_record_programs_and_memberships():
    lead, founder = client("lead@example.com"), client("f@example.com")
    mine = program(lead)
    join_program(founder, mine["code"])
    link = publish(founder)
    export = founder.get("/api/auth/export").json()
    assert export["programs_joined"] == [{"program": "Spring cohort", "joined_as": "Maya"}]
    assert founder.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    assert client().get(f"/api/proof/{link}").status_code == 404
    assert lead.get(f"/api/programs/{mine['id']}/board").json()["members"] == []
    other = client("g@example.com")
    join_program(other, mine["code"], "Gia")
    assert lead.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    assert other.get("/api/programs").json() == {"mine": [], "joined": []}
    with db.connect() as c:
        assert c.one("SELECT COUNT(*) FROM members")[0] == 0 and c.one("SELECT COUNT(*) FROM programs")[0] == 0


def test_guessing_program_codes_is_limited_and_a_lead_can_remove_a_member():
    lead, founder = client("lead@example.com"), client("f@example.com")
    mine = program(lead)
    join_program(founder, mine["code"])
    ref = lead.get(f"/api/programs/{mine['id']}/board").json()["members"][0]["ref"]
    assert lead.delete(f"/api/programs/{mine['id']}/members/{ref}").status_code == 204
    assert founder.get("/api/programs").json()["joined"] == []
    codes = [founder.post("/api/programs/lookup", json={"code": f"nope{i}"}).status_code for i in range(32)]
    assert codes[0] == 404 and codes[-1] == 429


def test_setting_answers_aside_cannot_hide_a_miss_from_the_record():
    a = client("a@example.com")
    bet_id, token = linked(a, need=2, of=3)
    answer(token, accepts=False)
    answer(token, accepts=False)
    link = publish(a)
    row = lambda: client().get(f"/api/proof/{link}").json()["tests"][0]
    assert row()["result"] == "missed"
    first = a.get(f"/api/bets/{bet_id}").json()["sessions"][0]["id"]
    a.post(f"/api/bets/{bet_id}/sessions/{first}/void", json={"reason": "bot"})
    assert row()["result"] == "disputed" and row()["set_aside"] == 1 and row()["need"] == 2


def test_a_whole_cohort_can_join_from_one_network():
    mine = program(client("lead@example.com"))
    for i in range(25):
        founder = client(f"f{i}@example.com")
        assert founder.post("/api/programs/lookup", json={"code": mine["code"]}).status_code == 200
        join_program(founder, mine["code"], f"Founder {i}")


def test_the_ai_is_not_shown_questions_testers_were_never_asked(monkeypatch):
    prompts = stub_ai(monkeypatch)
    a = client("a@example.com")
    bet_id, token = linked(a, need=1, of=1)
    r = client().post(f"/api/t/{token}", json={"did_it": True, "quote": "No thanks", "consent": True,
                                                "relationship": "stranger", "accepts": False})
    assert r.status_code == 201, r.text
    memo_of(a, bet_id)
    sent = prompts[0].split("TESTER SESSIONS")[1]
    for never_asked in ('"comprehension"', '"sentiment"', '"would_use"', '"time_on_task_sec"', '"friction_points"'):
        assert never_asked not in sent
    assert '"said_yes_to_the_ask": false' in sent and '"verbatim": "No thanks"' in sent


# --------------------------------------------------------------------------- #
# Checking a test before sending it, and why people said no
# --------------------------------------------------------------------------- #
WEAK = {"tester_task": "Try it", "ask": "Do you like the idea?", "need": 1, "of": 2,
        "about": "My amazing app, I hope you love it", "screen_question": "Would you use a rota app?"}
SOUND = {"tester_task": "Open the link and add your first shift", "ask": "Book a 20 minute call next week", "need": 3, "of": 5,
         "about": "A rota planner. I want to hear from clinic managers.", "screen_question": "When did you last rebuild a rota?"}


def fake_ai(monkeypatch, reply):
    from app import llm

    calls = []
    monkeypatch.setattr(settings.__class__, "use_live_llm", property(lambda self: True))
    monkeypatch.setattr(llm, "_call_json", lambda system, user, schema, *_: calls.append(user) or reply)
    return calls


def test_weak_tests_are_caught_without_any_ai():
    r = client("a@example.com").post("/api/check-test", json=WEAK).json()
    assert r["ai"] == "off" and len(r["ask_examples"]) == 3
    assert {p["field"] for p in r["problems"] if p["level"] == "fix"} == {"ask", "pass_mark", "about", "screen_question"}
    assert client("b@example.com").post("/api/check-test", json=SOUND).json()["problems"] == []
    assert client().post("/api/check-test", json=SOUND).status_code == 401


def test_ai_wording_is_only_asked_for_flagged_text_and_must_pass_the_same_rules(monkeypatch):
    calls = fake_ai(monkeypatch, {"rewrites": [
        {"field": "about", "text": "The best app, you will love it"},
        {"field": "screening_question", "text": "Would you ever rebuild a rota?"},
        {"field": "ask", "text": "Share your patient data"},
        {"field": "tester_task", "text": "Finish the setup checklist"}]})
    a = client("a@example.com")
    assert a.post("/api/check-test", json=SOUND).json()["problems"] == [] and calls == []
    r = a.post("/api/check-test", json=WEAK).json()
    assert r["ai"] == "used" and all(p["suggestion"] == "" for p in r["problems"])
    fake_ai(monkeypatch, {"rewrites": [
        {"field": "about", "text": "A rota planner. I want to hear from clinic managers."},
        {"field": "screening_question", "text": "When did you last rebuild a staff rota?"}]})
    r = a.post("/api/check-test", json=WEAK).json()
    assert {p["field"] for p in r["problems"] if p["suggestion"]} == {"about", "screen_question"}
    fake_ai(monkeypatch, ["nonsense"])
    assert a.post("/api/check-test", json=WEAK).status_code == 200


def test_reasons_show_only_words_testers_really_wrote_and_count_them_in_code(monkeypatch):
    a = client("a@example.com")
    bet_id, token = linked(a, need=3, of=5)
    answer(token, accepts=False, quote="We already use WhatsApp for this.")
    answer(token, accepts=False, quote="Too expensive for a small clinic.")
    answer(token, accepts=False, relationship="friend", quote="FRIEND-WORDS no thanks")
    calls = fake_ai(monkeypatch, {"reasons": [
        {"label": "Happy with what they have", "ask_next": "What did you last use for this?", "count": 40, "answers": [
            {"id": "a1", "quote": "we already use whatsapp"}, {"id": "a1", "quote": "use WhatsApp for this"},
            {"id": "a2", "quote": "WhatsApp is free and good"}, {"id": "a9", "quote": "We already use WhatsApp"}]},
        {"label": "Invented", "ask_next": "Would you pay less?", "answers": [{"id": "a2", "quote": "I hate the colours"}]}]})
    r = a.post(f"/api/bets/{bet_id}/reasons").json()
    assert [(x["label"], x["count"], x["quotes"]) for x in r["reasons"]] == [("Happy with what they have", 1, ["We already use WhatsApp"])]
    assert r["rejected"] == 3 and r["others"] == ["Too expensive for a small clinic."] and r["noes"] == 2
    assert "FRIEND-WORDS" not in calls[0] and "tester@example.com" not in calls[0]
    before = a.get(f"/api/bets/{bet_id}").json()
    assert before["memo"] is None and evidence(a, bet_id)["state"] == "open"
    assert client("b@example.com").post(f"/api/bets/{bet_id}/reasons").status_code == 404


def test_reasons_need_a_counting_no_and_work_without_ai():
    a = client("a@example.com")
    bet_id, token = linked(a)
    answer(token)
    assert a.post(f"/api/bets/{bet_id}/reasons").status_code == 400
    answer(token, accepts=False, quote="Not for us")
    r = a.post(f"/api/bets/{bet_id}/reasons").json()
    assert (r["ai"], r["reasons"], r["others"]) == ("off", [], ["Not for us"])


# --------------------------------------------------------------------------- #
# Not paying twice for the same question
# --------------------------------------------------------------------------- #
GROUPING = {"reasons": [{"label": "Has something already", "ask_next": "What did you last use?",
                         "answers": [{"id": "a1", "quote": "We use WhatsApp"}]}]}


def said_no(c):
    bet_id, token = linked(c, need=3, of=5)
    answer(token, accepts=False, quote="We use WhatsApp already")
    return bet_id, token


def test_an_unchanged_question_is_answered_from_the_saved_reply(monkeypatch):
    a = client("a@example.com")
    bet_id, token = said_no(a)
    calls = fake_ai(monkeypatch, GROUPING)
    ask = lambda q="": a.post(f"/api/bets/{bet_id}/reasons{q}").json()
    first, second = ask(), ask()
    assert len(calls) == 1 and (first["saved"], second["saved"]) == (False, True) and first["reasons"] == second["reasons"]
    assert ask("?fresh=true")["saved"] is False and len(calls) == 2
    answer(token, accepts=False, quote="Too expensive for us")  # new words: a new question
    assert ask()["saved"] is False and len(calls) == 3


def test_a_reply_with_a_made_up_quote_is_not_kept(monkeypatch):
    a = client("a@example.com")
    bet_id, _ = said_no(a)
    calls = fake_ai(monkeypatch, {"reasons": [{"label": "x", "ask_next": "", "answers": [{"id": "a1", "quote": "I never said this"}]}]})
    a.post(f"/api/bets/{bet_id}/reasons")
    a.post(f"/api/bets/{bet_id}/reasons")
    assert len(calls) == 2


def test_saved_replies_stay_with_one_account_and_go_when_words_are_erased(monkeypatch):
    a, b = client("a@example.com"), client("b@example.com")
    calls = fake_ai(monkeypatch, GROUPING)
    (bet_a, _), (bet_b, _) = said_no(a), said_no(b)
    a.post(f"/api/bets/{bet_a}/reasons")
    assert b.post(f"/api/bets/{bet_b}/reasons").json()["saved"] is False and len(calls) == 2
    count = lambda: len(a.get("/api/auth/export").json()["saved_ai_replies"])
    assert count() == 1
    session = a.get(f"/api/bets/{bet_a}").json()["sessions"][0]["id"]
    a.delete(f"/api/bets/{bet_a}/sessions/{session}")
    assert count() == 0
    assert b.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    with db.connect() as c:
        assert c.one("SELECT COUNT(*) FROM ai_cache")[0] == 0


def test_checking_the_same_draft_twice_calls_the_ai_once(monkeypatch):
    calls = fake_ai(monkeypatch, {"rewrites": [{"field": "about", "text": "A rota planner. I want to hear from clinic managers."}]})
    a = client("a@example.com")
    one, two = (a.post("/api/check-test", json=WEAK).json() for _ in range(2))
    assert len(calls) == 1 and one["problems"] == two["problems"]


def test_help_account_not_found_and_fresh_scripts():
    stranger = client()
    assert stranger.get("/help").status_code == 200
    assert stranger.get("/account", follow_redirects=False).status_code == 303  # sign in first
    missing = stranger.get("/nothing-here", headers={"Accept": "text/html"})
    assert missing.status_code == 404 and "This path leads nowhere" in missing.text
    assert stranger.get("/api/public/nothing", headers={"Accept": "text/html"}).json()["detail"]
    robots = stranger.get("/robots.txt").text
    assert "Disallow: /i/" in robots and "Disallow: /t/" in robots
    assert stranger.get("/static/shell.js").headers["cache-control"] == "no-cache"
    me = client("me@example.com")
    assert me.get("/account").status_code == 200


def test_the_lantern_is_one_private_note():
    a, b = client("a@example.com"), client("b@example.com")
    assert a.get("/api/lantern").json()["text"] == ""
    assert a.put("/api/lantern", json={"text": "  fix the   sign-up button "}).json()["text"] == "fix the sign-up button"
    assert a.put("/api/lantern", json={"text": "call Ravi"}).json() == {**a.get("/api/lantern").json()}
    assert a.get("/api/lantern").json()["text"] == "call Ravi" and b.get("/api/lantern").json()["text"] == ""
    assert a.put("/api/lantern", json={"text": "   "}).status_code == 400
    assert client().get("/api/lantern").status_code == 401
    assert "call Ravi" in a.get("/api/auth/export").text
    assert a.delete("/api/lantern").json()["text"] == ""


def test_the_line_on_shared_pages_is_counted_without_saying_who():
    visitor = client()
    for path in ("/welcome?from=tester", "/welcome?from=record", "/welcome?from=record", "/welcome?from=anything-else",
                 "/welcome", "/free-invoice?from=client"):
        assert visitor.get(path).status_code == 200, path
    r = visitor.post("/api/auth/register", json={"email": "came@example.com", "password": PASSWORD, "via": "tester"})
    assert r.status_code == 201, r.text
    week = db.counted(7)
    assert (week["from_tester"], week["from_record"], week["from_client"], week["signup_from_shared"]) == (1, 2, 1, 1)
    assert not [name for name in week if "anything" in name]


def test_today_writes_a_follow_up_the_founder_sends_themselves():
    c = client("writes@example.com")
    assert c.put("/api/money/profile", json={"name": "Asha Studio", "upi": "asha@okbank"}).status_code == 200
    ravi = c.post("/api/ws/clients", json={"name": "Ravi", "phone": "098765 43210", "next_action": "PRIVATE: he haggles",
                                           "next_date": "2026-01-05"}).json()
    got = c.get(f"/api/today/draft?kind=client&id={ravi['id']}").json()
    assert got["phone"] == "919876543210" and got["text"].startswith("Hi Ravi,") and "Asha Studio" in got["text"]
    assert got["note"] == "PRIVATE: he haggles" and "PRIVATE" not in got["text"]  # notes are beside, never inside

    inv = c.post("/api/ws/investors", json={"name": "Meera", "email": "meera@example.com", "next_date": "2026-01-05"}).json()
    got = c.get(f"/api/today/draft?kind=investor&id={inv['id']}").json()
    assert got["email"] == "meera@example.com" and "20 minutes" in got["text"]

    bet_id, token = linked(c)
    answer(token)
    yes = next(i for i in c.get("/api/today").json()["items"] if i["kind"] == "promise")
    got = c.get(f"/api/today/draft?kind=promise&id={yes['id']}&bet={bet_id}").json()
    assert got["email"] == "tester@example.com" and "book a 20 minute call" in got["text"] and "Maya" in got["text"]

    other = client("someone-else@example.com")
    for url in (f"/api/today/draft?kind=client&id={ravi['id']}", f"/api/today/draft?kind=promise&id={yes['id']}&bet={bet_id}"):
        assert other.get(url).status_code == 404, url
        assert client().get(url).status_code == 401, url
    assert c.get("/api/today/draft?kind=task&id=x").status_code == 400


def people(n=5, **first):
    rows = [{"name": f"Person {i}", "contact": f"98765432{i:02d}"} for i in range(n)]
    rows[0] = {**rows[0], **first}
    return rows


def round_body(**change):
    return {"people": people(), "ask": "a 15 minute call", "message": "Hi {name}, a quick question.", "need": 2, "days": 7, **change}


def test_a_first_10_round_locks_a_target_and_keeps_numbers_not_people():
    from app import connect

    c = client("rounds@example.com")
    day = "?today=" + date.today().isoformat()
    for bad in ({"people": people(4)}, {"people": people(11)}, {"need": 6}, {"ask": "  "}, {"people": people(5, name="Person 1")}):
        assert c.post("/api/outreach" + day, json=round_body(**bad)).status_code in (400, 422), bad
    made = c.post("/api/outreach" + day, json=round_body())
    assert made.status_code == 201, made.text
    round_ = made.json()["round"]
    ids = [p["id"] for p in round_["people"]]
    assert round_["people"][0]["wa"] == "919876543200" and round_["summary"]["state"] == "running"
    assert c.post("/api/outreach" + day, json=round_body()).status_code == 409  # one open round

    def mark(i, action):
        return c.post(f"/api/outreach/people/{ids[i]}{day}", json={"action": action})

    assert mark(0, "yes").status_code == 400  # nothing can be answered before it was sent
    for i in range(5):
        assert mark(i, "sent").status_code == 200
    item = next(i for i in c.get("/api/today").json()["items"] if i["kind"] == "round")
    assert item["title"] == "First 10: 5 of 5 sent" and "Person" not in item["title"] + item["why"]
    assert c.get("/api/today").json()["round"] is True

    mark(0, "yes")
    from app import outreach

    # asked directly: the route ignores a "today" more than a day from the real one
    due = outreach.summary(c.get("/api/outreach").json()["round"], date.today() + timedelta(days=3))
    assert due["follow_ups"] == 4
    assert outreach.summary(c.get("/api/outreach").json()["round"], date.today() + timedelta(days=2))["follow_ups"] == 0

    stopped = mark(1, "stop").json()["round"]["people"][1]
    assert (stopped["name"], stopped["contact"]) == ("Asked not to be contacted", "")
    assert mark(1, "yes").status_code == 400

    assert c.post(f"/api/outreach/people/{ids[0]}/client").status_code == 200
    kept = next(k for k in c.get("/api/ws/clients").json() if k["name"] == "Person 0")
    assert kept["phone"] == "9876543200" and "15 minute call" in kept["next_action"]

    other = client("not-mine@example.com")
    assert other.get("/api/outreach").json() == {"round": None, "history": []}
    assert other.post(f"/api/outreach/people/{ids[0]}", json={"action": "no"}).status_code == 404
    assert client().get("/api/outreach").status_code == 401

    assert mark(2, "yes").json()["round"]["summary"]["state"] == "met"
    closed = c.post("/api/outreach/close" + day).json()
    assert closed["round"] is None and closed["history"][0]["result"] == "met" and closed["history"][0]["yes"] == 2
    assert "Person" not in str(closed)  # numbers stay, people do not
    clean = [{"name": f"Fresh {i}", "contact": ""} for i in range(5)]
    for back in ({"name": "Person 1", "contact": ""}, {"name": "A different name", "contact": "+91 98765 43201"}):
        again = c.post("/api/outreach" + day, json=round_body(people=[{**clean[0], **back}, *clean[1:]]))
        assert again.status_code == 400 and "asked not to be contacted" in again.json()["detail"], back
    assert c.post("/api/outreach" + day, json=round_body(people=clean)).status_code == 201
    week = db.counted(7)
    assert (week["round_locked"], week["round_five_sent"], week["round_closed"], week["round_again"]) == (2, 1, 1, 1)


def test_outreach_never_leaves_for_connected_apps_and_misses_honestly():
    from app import outreach

    c = client("quiet@example.com")
    c.post("/api/outreach", json=round_body())
    assert "First 10" in str(c.get("/api/today").json()["items"])
    assert "First 10" not in c.get("/api/connect/preview").json()["text"]
    late = (date.today() + timedelta(days=8)).isoformat()
    assert outreach.summary(c.get("/api/outreach").json()["round"], date.fromisoformat(late))["state"] == "missed"
    gone = c.delete("/api/outreach").json()
    assert gone == {"round": None, "history": []}

