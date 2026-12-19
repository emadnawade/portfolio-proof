"""Plans, Proof Quests and the owner's page: off until switched on, and hard to cheat."""
import re
import time

import pytest

from app import alerts, connect, db, news, nvidia, plans, proofquests
from app.config import settings
from tests.test_launch import ANSWER, MARK, PASSWORD, answer, client, hosted_like, linked  # noqa: F401  (hosted_like is a fixture)
from tools import backup

KEY = "owner-key-used-only-in-tests-0123456789"
QUEST = {"sponsor": "City Health Lab", "title": "Clinics that will try it", "summary": "Show that clinics will give you time.",
         "audience": "clinic owners in Pune", "task": "Open the page and read it", "ask": "book a 20 minute trial",
         "need": 2, "of": 3, "reward": "A pilot meeting", "days": 14}
JOIN = {"idea": "Rota tool", "about": "Rota planning for small clinics", "link": ""}


@pytest.fixture(autouse=True)
def settings_for_money(monkeypatch):
    for name in ("FV_PLANS", "FV_PLANS_SINCE", "FV_ALERT_WEBHOOK", "FV_CONTACT_EMAIL", "FV_NEWS_SOURCE", "FV_PAY_PLUS_MONTH"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FV_OWNER_KEY", KEY)
    monkeypatch.setenv("FV_SECRET_KEY", "a-long-key-used-only-by-these-tests-0123456789")


def boss():
    c = client("boss@example.com")
    c.headers["X-Owner-Key"] = KEY
    return c


def answer(token, **change):
    r = client().post(f"/api/t/{token}", json={**ANSWER, **change})
    assert r.status_code in (200, 201), r.text


def test_with_charging_off_nothing_changes():
    a = client("a@example.com")
    mine = a.get("/api/plan").json()
    assert mine["plan"] == "off" and mine["limits"]["apps"] is None and mine["limits"]["follows"] == 8
    assert a.put("/api/connect/follows", json={"topics": list("abcdefgh")}).status_code == 200
    front = client().get("/api/public/plans").json()
    assert front["charging"] is False and front["pay"] == {"month": "", "year": ""} and front["contact"] == ""


def test_free_and_plus_limits_and_early_members_keep_theirs(monkeypatch):
    monkeypatch.setitem(plans.LIMITS["free"], "per_minute", 100)  # this test is about the daily limit
    early = client("early@example.com")
    monkeypatch.setenv("FV_PLANS", "1")
    monkeypatch.setenv("FV_PLANS_SINCE", str(int(time.time()) + 1))
    monkeypatch.setenv("FV_PAY_PLUS_MONTH", "https://rzp.io/l/example")
    assert early.get("/api/plan").json()["plan"] == "founding"
    monkeypatch.setenv("FV_PLANS_SINCE", "1")  # now everyone counts as new
    a, owner = client("a@example.com"), boss()
    assert a.get("/api/plan").json()["plan"] == "free"
    assert a.put("/api/connect/follows", json={"topics": ["a", "b", "c", "d"]}).status_code == 400
    assert a.put("/api/connect/follows", json={"topics": ["a", "b", "c"]}).status_code == 200
    monkeypatch.setattr(connect, "_request", lambda *x, **k: b"ok")
    hooks = [("slack", "https://hooks.slack.com/services/T/B/x"), ("discord", "https://discord.com/api/webhooks/1/x"),
             ("zapier", "https://hooks.zapier.com/hooks/catch/1/x")]
    codes = [a.post(f"/api/connect/apps/{n}", json={"secret": s}).status_code for n, s in hooks]
    assert codes == [201, 201, 400]
    monkeypatch.setattr(settings.__class__, "ai_provider", property(lambda self: "nvidia"))
    monkeypatch.setattr(nvidia, "chat", lambda *x, **k: "stub")
    codes = [a.post("/api/ai/chat", json={"message": "hi"}).status_code for _ in range(11)]
    assert codes == [200] * 10 + [429]
    assert owner.post("/api/owner/plan", json={"email": "a@example.com", "days": 31}).status_code == 200
    plan = a.get("/api/plan").json()
    assert plan["plan"] == "plus" and plan["limits"]["ai"] == 60 and plan["until"] > time.time() + 30 * 86400
    assert a.post("/api/connect/apps/zapier", json={"secret": hooks[2][1]}).status_code == 201
    owner.post("/api/owner/plan", json={"email": "a@example.com", "days": 0})
    assert a.get("/api/plan").json()["plan"] == "free"
    assert client().get("/api/public/plans").json()["pay"]["month"] == "https://rzp.io/l/example"
    monkeypatch.setenv("FV_PAY_PLUS_MONTH", "javascript:alert(1)")
    assert client().get("/api/public/plans").json()["pay"]["month"] == ""


def test_a_programme_has_five_seats_free_and_more_once_paid(monkeypatch):
    lead = client("lead@example.com")
    code = lead.post("/api/programs", json={"name": "E-cell"}).json()["mine"][0]["code"]
    monkeypatch.setenv("FV_PLANS", "1")
    founders = [client(f"f{i}@example.com") for i in range(6)]
    join = lambda c: c.post("/api/programs/join", json={"code": code, "name": "Founder", "consent": True}).status_code
    assert [join(c) for c in founders] == [201] * 5 + [400]
    assert join(founders[0]) == 201  # already in: changing your name is not a new seat
    assert boss().post("/api/owner/programme", json={"code": code}).json()["seats"] == 25
    assert join(founders[5]) == 201


def test_the_owner_page_needs_the_key_and_a_sign_in(monkeypatch):
    stranger, a = client(), client("a@example.com")
    assert stranger.get("/api/owner", headers={"X-Owner-Key": KEY}).status_code == 401
    assert a.get("/api/owner").status_code == 403
    codes = [a.get("/api/owner", headers={"X-Owner-Key": "guess"}).status_code for _ in range(10)]
    assert codes[:7] == [403] * 7 and codes[-1] == 429
    monkeypatch.setenv("FV_OWNER_KEY", "short")
    assert a.get("/api/owner", headers={"X-Owner-Key": "short"}).status_code == 404
    monkeypatch.delenv("FV_OWNER_KEY")
    assert a.post("/api/owner/plan", json={"email": "a@example.com", "days": 5}).status_code == 404


def test_a_quest_rule_cannot_be_softened_by_the_founder():
    owner, founder = boss(), client("founder@example.com")
    made = owner.post("/api/owner/quests", json=QUEST).json()
    bet_id = founder.post(f"/api/quests/{made['id']}/join", json=JOIN).json()["bet"]
    assert founder.post(f"/api/quests/{made['id']}/join", json=JOIN).status_code == 409
    assert "Proof Quest" in founder.get("/api/today").json()["items"][0]["title"]
    soft = {**MARK, "tester_task": "just say hi", "ask": "say you like it", "need": 1, "of": 99,
            "screen_question": "Are you my friend?", "screen_options": ["yes", "no"], "screen_ok": [0]}
    bet = founder.post(f"/api/bets/{bet_id}/share", json=soft).json()
    assert (bet["ask"], bet["pass_need"], bet["pass_of"], bet["tester_task"]) == (QUEST["ask"], 2, 3, QUEST["task"])
    assert bet["screen_question"] == "" and bet["screen_options"] == []
    edit = {k: bet[k] for k in ("artifact_name", "artifact_url", "product_context", "hypothesis", "prediction_confidence")}
    assert founder.patch(f"/api/bets/{bet_id}", json={**edit, "audience": "my friends"}).json()["audience"] == QUEST["audience"]
    token = bet["share_token"]
    answer(token, accepts=False, contact="")
    answer(token, accepts=False, contact="")
    state = founder.get("/api/quests").json()["quests"][0]["mine"]
    assert state["state"] == "missed"
    # setting the two noes aside does not turn a miss into a pass
    for session in founder.get(f"/api/bets/{bet_id}").json()["sessions"]:
        assert founder.post(f"/api/bets/{bet_id}/sessions/{session['id']}/void", json={"reason": "not my audience"}).status_code == 200
    answer(token)
    answer(token)
    assert founder.get(f"/api/bets/{bet_id}/evidence").json()["yes"] == 2  # their own view leaves the noes out
    mine = founder.get("/api/quests").json()["quests"][0]["mine"]
    assert (mine["state"], mine["yes"]) == ("missed", 1)  # the quest judges every answer


def test_the_sponsor_sees_only_checked_founders_who_asked():
    owner, founder, outside = boss(), client("founder@example.com"), client()
    made = owner.post("/api/owner/quests", json=QUEST).json()
    view = "/api/public/quest-sponsor/" + made["sponsor_path"].rsplit("/", 1)[1]
    with db.connect() as c:
        assert made["sponsor_path"].rsplit("/", 1)[1] not in str(c.all("SELECT * FROM pq_quests"))
    bet_id = founder.post(f"/api/quests/{made['id']}/join", json=JOIN).json()["bet"]
    token = founder.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": 2, "of": 3}).json()["share_token"]
    answer(token, quote="PRIVATE TESTER WORDS")
    answer(token, name="Secret Tester")
    intro = {"share": True, "name": "Maya", "contact": "maya@founder.example"}
    assert founder.post(f"/api/quests/{made['id']}/intro", json={"share": True, "name": "", "contact": ""}).status_code == 400
    assert founder.post(f"/api/quests/{made['id']}/intro", json=intro).status_code == 200
    seen = outside.get(view).json()
    assert seen["passed"] == 1 and seen["introduced"] == []  # passed, but nobody has checked it yet
    entry = owner.get("/api/owner").json()["quests"][0]["entries"][0]
    assert entry["state"] == "met" and entry["introduce"]
    assert owner.post(f"/api/owner/quests/{made['id']}/entries/{entry['ref']}", json={"review": 1}).status_code == 200
    seen = outside.get(view)
    assert seen.json()["introduced"][0]["contact"] == "maya@founder.example"
    for secret in ("PRIVATE TESTER WORDS", "Secret Tester", "tester@example.com", "founder@example.com", "SECRET"):
        assert secret not in seen.text
    founder.post(f"/api/quests/{made['id']}/intro", json={"share": False})
    assert outside.get(view).json()["introduced"] == []
    founder.post(f"/api/quests/{made['id']}/intro", json=intro)
    owner.post(f"/api/owner/quests/{made['id']}/entries/{entry['ref']}", json={"review": -1})
    assert outside.get(view).json()["passed"] == 0
    assert outside.get("/api/public/quest-sponsor/wrong-token").status_code == 404
    newer = owner.post(f"/api/owner/quests/{made['id']}/sponsor-link").json()["sponsor_path"]
    assert outside.get(view).status_code == 404 and newer != made["sponsor_path"]


def test_answers_after_the_quest_closes_do_not_count():
    owner, founder = boss(), client("founder@example.com")
    made = owner.post("/api/owner/quests", json=QUEST).json()
    bet_id = founder.post(f"/api/quests/{made['id']}/join", json=JOIN).json()["bet"]
    token = founder.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": 2, "of": 3}).json()["share_token"]
    with db.connect() as c:
        c.execute("UPDATE pq_quests SET closes = ?", (int(time.time()) - 60,))
    answer(token)
    answer(token)
    mine = founder.get("/api/quests").json()["quests"][0]["mine"]
    assert (mine["state"], mine["yes"]) == ("missed", 0)
    assert founder.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": 2, "of": 3}).status_code == 400
    assert client("late@example.com").post(f"/api/quests/{made['id']}/join", json=JOIN).status_code == 404


def test_leaving_export_and_deleting_the_account():
    owner, founder = boss(), client("founder@example.com")
    made = owner.post("/api/owner/quests", json=QUEST).json()
    bet_id = founder.post(f"/api/quests/{made['id']}/join", json=JOIN).json()["bet"]
    assert founder.delete(f"/api/bets/{bet_id}").status_code == 204  # nobody had answered: joining again is fair
    assert founder.post(f"/api/quests/{made['id']}/join", json=JOIN).status_code == 201
    founder.post("/api/plan/interest", json={"what": "plus"})
    export = founder.get("/api/auth/export").json()
    assert export["proof_quests"][0]["quest"] == QUEST["title"] and export["interested_in_paying_for"] == "plus"
    assert founder.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    with db.connect() as c:
        assert c.all("SELECT * FROM pq_entries") == [] and c.all("SELECT * FROM interest") == []
    assert client("other@example.com").get("/api/quests").json()["quests"][0]["joined_count"] == 0


def test_the_owner_is_nudged_without_anyones_words(monkeypatch):
    sent = []
    monkeypatch.setattr(connect, "send_to", lambda app, url, text, items: sent.append((app["id"], text)))
    a = client("a@example.com")
    assert a.post("/api/plan/interest", json={"what": "plus"}).status_code == 201 and sent == []  # not set up: silent
    monkeypatch.setenv("FV_ALERT_WEBHOOK", "https://hooks.slack.com/services/T/B/owner")
    b = client("b@example.com")
    b.post("/api/plan/interest", json={"what": "quest"})
    b.post("/api/plan/interest", json={"what": "quest"})
    assert len(sent) == 1 and "b@example.com" not in sent[0][1]
    author, reader = client("author@example.com"), client("reader@example.com")
    for c, name in ((author, "Ana"), (reader, "Raj")):
        c.put("/api/square/profile", json={"name": name, "role": "founder"})
    post = author.post("/api/square/posts", json={"kind": "help", "title": "Buy my secret thing"}).json()["id"]
    reader.post("/api/square/reports", json={"kind": "post", "id": post})
    assert len(sent) == 2 and "secret" not in sent[1][1] and "reported" in sent[1][1]
    monkeypatch.setenv("FV_ALERT_WEBHOOK", "https://evil.example/hook")
    assert alerts.tell("x") is False and len(sent) == 2
    owner = boss()
    assert owner.get("/api/owner").json()["reports"][0]["id"] == post
    assert owner.post("/api/owner/reports", json={"action": "delete", "id": post}).status_code == 200
    assert owner.get("/api/owner").json()["reports"] == []


def test_sponsor_card_and_offers_are_checked_and_public():
    owner, a = boss(), client("a@example.com")
    assert a.post("/api/owner/sponsor", json={"name": "x", "text": "y", "url": "https://e.example"}).status_code == 403
    assert owner.post("/api/owner/sponsor", json={"name": "Cloud Co", "text": "Credits", "url": "javascript:alert(1)"}).status_code == 400
    owner.post("/api/owner/sponsor", json={"name": "Cloud Co", "text": "Startup credits", "url": "https://cloud.example/s"})
    offer = owner.post("/api/owner/offers", json={"name": "Bank", "text": "Zero fee account", "url": "https://bank.example"}).json()["offers"][0]
    shown = client().get("/api/public/site").json()
    assert shown["sponsor"]["name"] == "Cloud Co" and shown["offers"][0]["name"] == "Bank"
    owner.delete("/api/owner/offers/" + offer["id"])
    owner.post("/api/owner/sponsor", json={})
    assert client().get("/api/public/site").json() == {"sponsor": None, "offers": []}


def test_charging_moves_news_to_publisher_feeds(monkeypatch):
    news._cache.clear()
    asked = []

    def fake(url):
        asked.append(url)
        return (b"<rss><channel><item><title>Pune clinic software raises seed funding</title><link>https://p.example/1</link>"
                b"<pubDate>Fri, 27 Nov 2026 10:00:00 GMT</pubDate></item><item><title>Rocket launch</title>"
                b"<link>https://p.example/2</link></item></channel></rss>") if "inc42" in url else b"<rss><channel></channel></rss>"

    monkeypatch.setattr(news, "_get", fake)
    assert news.source() == "google"
    monkeypatch.setenv("FV_PLANS", "1")
    assert news.source() == "publishers"
    found = news.search("pune clinic")
    assert [i["source"] for i in found] == ["Inc42"] and "home" not in found[0]
    assert not any("news.google" in u for u in asked) and len(asked) == len(news.PUBLISHERS)
    assert news.fetch("IN", "funding")[0]["title"].startswith("Pune")
    assert news.search("zzzz") == []


def test_the_backup_covers_every_table_that_matters():
    made = {re.search(r"EXISTS (\w+)", s).group(1) for s in db.SCHEMA}
    assert made - set(backup.TABLES) == {"sessions", "counters", "ai_cache"}  # rebuilt or deliberately left out
    assert proofquests.COLUMNS.split(", ")[-1] == "hidden"


def close_quest(quest_id):
    with db.connect() as c:
        c.execute("UPDATE pq_quests SET closes = ? WHERE id = ?", (int(time.time()) + 1, quest_id))
    time.sleep(1.2)


def test_the_reality_check_locks_a_guess_and_reports_what_happened():
    owner = boss()
    made = owner.post("/api/owner/quests", json=QUEST).json()
    url = f"/api/public/reality/{made['id']}"
    public = client()
    guesses = [3, 3, 2, 1, 0]  # out of 3
    yeses = [1, 0, 2, 3, 0]
    for i, (guess, yes) in enumerate(zip(guesses, yeses)):
        founder = client(f"guess{i}@example.com")
        assert founder.post(f"/api/quests/{made['id']}/join", json={**JOIN, "guess": 4}).status_code == 400
        bet_id = founder.post(f"/api/quests/{made['id']}/join", json={**JOIN, "guess": guess}).json()["bet"]
        assert founder.get("/api/quests").json()["quests"][0]["mine"]["guess"] == guess
        bet = founder.get(f"/api/bets/{bet_id}").json()
        edit = {k: bet[k] for k in ("artifact_name", "artifact_url", "product_context", "audience", "hypothesis", "prediction_confidence")}
        assert founder.patch(f"/api/bets/{bet_id}", json={**edit, "guess_yes": 0}).json()["guess_yes"] == guess  # locked
        shared = founder.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": 1, "of": 99})  # the quest overrides these
        assert "share_token" in shared.json(), (i, shared.status_code, shared.text[:300])
        token = shared.json()["share_token"]
        for n in range(3):
            answer(token, accepts=n < yes, contact="t@example.com" if n < yes else "")
        early = public.get(url).json()
        assert early["ready"] is False and "average_guess" not in early and early["founders"] == i + 1
    close_quest(made["id"])
    got = public.get(url).json()
    assert got["ready"] is True and got["compared"] == 5
    assert (got["average_guess"], got["average_yes"]) == (1.8, 1.2)
    assert (got["guessed_high"], got["guessed_low"], got["exact"]) == (2, 1, 2)
    assert "example.com" not in str(got) and "Rota tool" not in str(got)
    assert public.get("/api/public/reality/q_nothing").status_code == 404
    assert public.get(f"/reality/{made['id']}").status_code == 200


def test_a_reveal_with_too_few_says_nothing():
    owner, founder = boss(), client("alone@example.com")
    made = owner.post("/api/owner/quests", json=QUEST).json()
    founder.post(f"/api/quests/{made['id']}/join", json={**JOIN, "guess": 3})
    close_quest(made["id"])
    got = client().get(f"/api/public/reality/{made['id']}").json()
    assert got["closed"] and not got["ready"] and got["compared"] == 0 and "average_guess" not in got


def test_the_commons_shows_only_checked_problems_and_counts_me_too_once():
    stranger = client()
    good = {"text": "The bus timetable at our stop is never right, so people miss work.", "place": "Pune", "consent": True}
    assert stranger.post("/api/public/problems", json={**good, "consent": False}).status_code == 400
    assert stranger.post("/api/public/problems", json={**good, "text": "too short"}).status_code == 400
    for private in ("Call me on 98765 43210 about it", "write to me at someone@example.com please", "see https://example.com for more"):
        assert stranger.post("/api/public/problems", json={**good, "text": private + " every single day"}).status_code == 400, private
    assert stranger.post("/api/public/problems", json=good).status_code == 201
    assert stranger.get("/api/public/problems").json()["problems"] == []  # nothing public before a person checks it
    owner = boss()
    waiting = owner.get("/api/owner").json()["problems"]
    assert [p["text"] for p in waiting] == [good["text"]]
    pid = waiting[0]["id"]
    assert client("x@example.com").post(f"/api/owner/problems/{pid}", json={"action": "show"}).status_code == 403
    assert owner.post(f"/api/owner/problems/{pid}", json={"action": "show"}).status_code == 200
    wall = stranger.get("/api/public/problems").json()["problems"]
    assert wall[0]["text"] == good["text"] and wall[0]["metoo"] == 0
    first = stranger.post(f"/api/public/problems/{pid}/metoo").json()
    again = stranger.post(f"/api/public/problems/{pid}/metoo").json()
    assert (first["metoo"], first["counted"], again["metoo"], again["counted"]) == (1, True, 1, False)
    assert stranger.post(f"/api/problems/{pid}/take").status_code == 401
    builder = client("builder@example.com")
    bet_id = builder.post(f"/api/problems/{pid}/take").json()["bet"]
    assert builder.post(f"/api/problems/{pid}/take").json()["bet"] == bet_id  # once per builder
    bet = builder.get(f"/api/bets/{bet_id}").json()
    assert good["text"] in bet["product_context"] and "Pune" in bet["audience"]
    assert stranger.get("/api/public/problems").json()["problems"][0]["builders"] == 1
    assert builder.get("/api/auth/export").json()["commons_problems_taken"][0]["test"] == bet_id
    builder.post("/api/auth/delete-account", json={"password": PASSWORD})
    assert stranger.get("/api/public/problems").json()["problems"][0]["builders"] == 0
    owner.post(f"/api/owner/problems/{pid}", json={"action": "hide"})
    assert stranger.get("/api/public/problems").json()["problems"] == []
    assert stranger.post(f"/api/public/problems/{pid}/metoo").status_code == 404
    assert stranger.get("/commons").status_code == 200
    assert backup.TABLES["problems"] and backup.TABLES["problem_takes"]


def test_the_commons_limits_posts_from_one_connection(monkeypatch):
    stranger = client()
    good = {"text": "Street lights on our lane stay off for weeks at a time.", "place": "", "consent": True}
    held = float(int(time.time()) // 86400 * 86400 + 100)  # one hour window, whatever the real clock does
    monkeypatch.setattr(time, "time", lambda: held)
    codes = [stranger.post("/api/public/problems", json=good).status_code for _ in range(21)]
    assert codes == [201] * 20 + [429]
    held += 3600
    assert [stranger.post("/api/public/problems", json=good).status_code for _ in range(21)] == [201] * 20 + [429]
    held += 3600  # a fresh hour, but the day's 40 are used: refused posts did not count towards them
    assert stranger.post("/api/public/problems", json=good).status_code == 429


def test_reports_take_a_problem_down_until_a_person_looks(monkeypatch):
    from app import auth as accounts

    stranger, owner = client(), boss()
    text = "The footpath outside the school floods every monsoon and children walk in traffic."
    stranger.post("/api/public/problems", json={"text": text, "place": "", "consent": True})
    pid = owner.get("/api/owner").json()["problems"][0]["id"]
    owner.post(f"/api/owner/problems/{pid}", json={"action": "show"})
    who = ["10.0.0.1"]
    monkeypatch.setattr(accounts, "client_ip", lambda request: who[0])
    for ip, still_up in (("10.0.0.1", 1), ("10.0.0.1", 1), ("10.0.0.2", 1), ("10.0.0.3", 0)):
        who[0] = ip
        assert stranger.post(f"/api/public/problems/{pid}/report").status_code == 200
        assert len(stranger.get("/api/public/problems").json()["problems"]) == still_up, ip
        if ip == "10.0.0.2":
            seen = owner.get("/api/owner").json()["problems"]
            assert (seen[0]["reports"], seen[0]["state"]) == (2, "shown")
    assert stranger.get("/api/public/problems").json()["problems"] == []
    owner.post(f"/api/owner/problems/{pid}", json={"action": "show"})  # looked at: back up, reports settled
    assert len(stranger.get("/api/public/problems").json()["problems"]) == 1
    assert owner.get("/api/owner").json()["problems"] == []


def test_the_poster_can_follow_their_problem_and_gets_the_reply():
    stranger, owner = client(), boss()
    text = "Our hostel water cooler has been broken since August and nobody replies."
    code = stranger.post("/api/public/problems", json={"text": text, "place": "", "consent": True}).json()["follow"]

    def status():
        return client().post("/api/public/problems/follow", json={"token": code}).json()

    assert (status()["state"], status()["reply"]) == ("waiting", "")
    assert client().post("/api/public/problems/follow", json={"token": "not-the-code-0000"}).status_code == 404
    with db.connect() as c:
        assert code not in str(c.all("SELECT * FROM problem_notes"))  # only its hash is kept
    pid = status()["id"]
    owner.post(f"/api/owner/problems/{pid}", json={"action": "hide", "reply": "Too specific to one building. Tell us what others face too."})
    assert status()["state"] == "not shown" and status()["reply"].startswith("Too specific")
    owner.post(f"/api/owner/problems/{pid}", json={"action": "show"})
    wall = stranger.get("/api/public/problems").json()["problems"]
    assert wall[0]["reply"].startswith("Too specific") and wall[0]["team"] is False
    assert owner.post("/api/owner/problems", json={"text": "Shop owners cannot tell which bills are still unpaid.", "place": "Pune"}).status_code == 201
    assert sorted(p["team"] for p in stranger.get("/api/public/problems").json()["problems"]) == [False, True]
    assert owner.post("/api/owner/problems", json={"text": "call 98765 43210 about this thing", "place": ""}).status_code == 400
    assert client("nobody@example.com").post("/api/owner/problems", json={"text": "x" * 30}).status_code == 403
    owner.post(f"/api/owner/problems/{pid}", json={"action": "delete"})
    assert client().post("/api/public/problems/follow", json={"token": code}).status_code == 404
    assert backup.TABLES["problem_notes"]


def test_a_reply_can_be_added_later_and_late_checks_are_counted():
    stranger, owner = client(), boss()
    code = stranger.post("/api/public/problems", json={"text": "Our market has no clean drinking water for stall holders.", "place": "", "consent": True}).json()["follow"]
    pid = owner.get("/api/owner").json()["problems"][0]["id"]
    owner.post(f"/api/owner/problems/{pid}", json={"action": "show"})
    assert [p["id"] for p in owner.get("/api/owner").json()["wall"]] == [pid]
    owner.post(f"/api/owner/problems/{pid}", json={"action": "show", "reply": "A builder has a test: /t/abcdefgh1234?s=wall"})
    assert "/t/abcdefgh1234" in stranger.get("/api/public/problems").json()["problems"][0]["reply"]
    client().post("/api/public/problems/follow", json={"token": code})
    assert "problem_checked_later" not in db.counted(7)  # asking straight after posting is not coming back
    with db.connect() as c:
        c.execute("UPDATE problems SET created = created - 90000 WHERE id = ?", (pid,))
    for _ in range(3):
        client().post("/api/public/problems/follow", json={"token": code})
    assert db.counted(7)["problem_checked_later"] == 1


def test_review_a_new_problem_is_never_crowded_out_and_replies_can_be_cleared():
    stranger, owner = client(), boss()
    with db.connect() as c:
        for i in range(600):
            c.execute("INSERT INTO problems (id, text, place, created, state, metoo) VALUES (?, ?, '', ?, 'shown', 0)",
                      (f"pr_old{i}", f"An older problem number {i} on the wall", i))
    assert stranger.post("/api/public/problems", json={"text": "A brand new problem\x00 with a stray control byte.", "place": "", "consent": True}).status_code == 201
    queue = owner.get("/api/owner").json()["problems"]
    assert [p["text"] for p in queue] == ["A brand new problem with a stray control byte."]
    pid = queue[0]["id"]

    def reply_on_wall():
        with db.connect() as c:
            return c.one("SELECT reply FROM problem_notes WHERE problem_id = ?", (pid,))[0]

    owner.post(f"/api/owner/problems/{pid}", json={"action": "show", "reply": "Here is a test: /t/abcdefgh1234"})
    owner.post(f"/api/owner/problems/{pid}", json={"action": "show"})  # no reply sent: kept
    assert reply_on_wall().startswith("Here is a test")
    owner.post(f"/api/owner/problems/{pid}", json={"action": "show", "reply": ""})  # emptied: cleared
    assert reply_on_wall() == ""


def test_review_a_looked_at_report_cannot_take_it_down_again(monkeypatch):
    from app import auth as accounts

    stranger, owner = client(), boss()
    stranger.post("/api/public/problems", json={"text": "The only pharmacy near us shuts at six every evening.", "place": "", "consent": True})
    pid = owner.get("/api/owner").json()["problems"][0]["id"]
    owner.post(f"/api/owner/problems/{pid}", json={"action": "show"})
    who = ["10.0.0.1"]
    monkeypatch.setattr(accounts, "client_ip", lambda request: who[0])

    def report_from_three():
        for ip in ("10.0.0.1", "10.0.0.2", "10.0.0.3"):
            who[0] = ip
            assert stranger.post(f"/api/public/problems/{pid}/report").status_code == 200

    report_from_three()
    assert stranger.get("/api/public/problems").json()["problems"] == []
    owner.post(f"/api/owner/problems/{pid}", json={"action": "show"})
    report_from_three()
    assert len(stranger.get("/api/public/problems").json()["problems"]) == 1


def test_review_a_deleted_test_is_not_a_builder():
    stranger, owner, builder = client(), boss(), client("maker@example.com")
    owner.post("/api/owner/problems", json={"text": "Tailors cannot remember which cloth belongs to whom.", "place": ""})
    pid = stranger.get("/api/public/problems").json()["problems"][0]["id"]
    bet_id = builder.post(f"/api/problems/{pid}/take").json()["bet"]
    assert stranger.get("/api/public/problems").json()["problems"][0]["builders"] == 1
    assert builder.delete(f"/api/bets/{bet_id}").status_code == 204
    assert stranger.get("/api/public/problems").json()["problems"][0]["builders"] == 0


def test_review_a_quest_decided_early_is_told_to_keep_collecting_and_reported():
    owner = boss()
    made = owner.post("/api/owner/quests", json=QUEST).json()  # 2 of 3 to pass
    founders = []
    for i in range(5):
        founder = client(f"early{i}@example.com")
        bet_id = founder.post(f"/api/quests/{made['id']}/join", json={**JOIN, "guess": 2}).json()["bet"]
        token = founder.post(f"/api/bets/{bet_id}/share", json={**MARK, "need": 1, "of": 99}).json()["share_token"]
        for _ in range(2):  # two yeses of three: decided, but not all in
            answer(token)
        founders.append((founder, bet_id))
    first, bet_id = founders[0]
    assert "Keep your link open until all 3" in first.get(f"/api/bets/{bet_id}/evidence").json()["next_step"]
    assert any(i["title"].startswith("Keep collecting:") for i in first.get("/api/today").json()["items"])
    close_quest(made["id"])
    got = client().get(f"/api/public/reality/{made['id']}").json()
    assert got["ready"] is False and got["compared"] == 0
    from app import proofquests as quests

    full = quests._reveal(made["id"])
    assert full["founders"] == 5 and full["compared"] == 0

