"""Town Square and Today: members only, safe to use, and member answers never decide a test."""
import time
from datetime import date, timedelta

from app import db, square, verdict
from tests.test_launch import ANSWER, BET, PASSWORD, client, hosted_like, linked  # noqa: F401  (hosted_like is a fixture)


def member(email, name="Maya"):
    c = client(email)
    assert c.put("/api/square/profile", json={"name": name, "role": "founder"}).status_code == 200
    return c


def post(c, title="Anyone free for a chat?", **extra):
    r = c.post("/api/square/posts", json={"kind": "help", "title": title, **extra})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_square_is_for_signed_in_people_who_made_a_profile():
    assert client().get("/api/square").status_code == 401
    quiet = client("quiet@example.com")
    assert quiet.get("/api/square").json()["me"] is None
    assert quiet.post("/api/square/posts", json={"kind": "help", "title": "Hello there"}).status_code == 403
    assert quiet.get("/api/square").json()["people"] == []  # nobody is listed without choosing to be


def test_others_see_only_what_was_typed():
    a, b = member("a@example.com", "Asha"), member("b@example.com", "Bo")
    post(a, body="Line one\n\n\n\nLine two‮ hidden trick\x07")
    seen = b.get("/api/square").json()
    assert "example.com" not in str(seen) and "user_id" not in str(seen)
    assert seen["posts"][0]["body"] == "Line one\n\nLine two hidden trick"
    assert seen["posts"][0]["who"]["name"] == "Asha" and seen["posts"][0]["mine"] is False


def test_replies_deleting_and_only_your_own():
    a, b = member("a@example.com"), member("b@example.com", "Bo")
    pid = post(a)
    assert b.post(f"/api/square/posts/{pid}/replies", json={"body": "Yes, Tuesday"}).status_code == 201
    thread = a.get(f"/api/square/posts/{pid}").json()["thread"]
    assert thread[0]["body"] == "Yes, Tuesday" and thread[0]["mine"] is False
    assert a.delete(f"/api/square/replies/{thread[0]['id']}").status_code == 404
    assert b.delete(f"/api/square/posts/{pid}").status_code == 404
    assert a.delete(f"/api/square/posts/{pid}").status_code == 204
    assert b.get(f"/api/square/posts/{pid}").status_code == 404


def test_three_reports_hide_and_blocking_works_both_ways():
    author = member("author@example.com", "Ana")
    pid = post(author, "Buy my thing now")
    assert author.post("/api/square/reports", json={"kind": "post", "id": pid}).status_code == 404
    others = [member(f"r{i}@example.com", f"R{i}") for i in range(3)]
    others[0].post("/api/square/reports", json={"kind": "post", "id": pid})
    others[0].post("/api/square/reports", json={"kind": "post", "id": pid})  # the same person twice counts once
    others[1].post("/api/square/reports", json={"kind": "post", "id": pid})
    assert others[2].get("/api/square").json()["posts"]
    others[2].post("/api/square/reports", json={"kind": "post", "id": pid})
    assert others[2].get("/api/square").json()["posts"] == []
    assert author.get("/api/square").json()["posts"][0]["hidden"] is True

    x, y = member("x@example.com", "Xi"), member("y@example.com", "Yo")
    xp = post(x, "A post from Xi")
    ref = next(p for p in y.get("/api/square").json()["people"] if p["name"] == "Xi")["ref"]
    assert y.post("/api/square/blocks", json={"ref": ref}).status_code == 201
    assert not [p for p in y.get("/api/square").json()["posts"] if p["id"] == xp]
    assert y.post(f"/api/square/posts/{xp}/replies", json={"body": "hi"}).status_code == 404
    assert "Yo" not in str(x.get("/api/square").json()["people"])  # and the blocked one does not see the blocker
    assert y.delete(f"/api/square/blocks/{ref}").status_code == 204
    assert [p for p in y.get("/api/square").json()["posts"] if p["id"] == xp]


def test_daily_limit_on_posts():
    a = member("a@example.com")
    for i in range(square.LIMITS["post"]):
        post(a, f"Post number {i}")
    assert a.post("/api/square/posts", json={"kind": "help", "title": "One too many"}).status_code == 429


def test_a_test_post_carries_only_your_own_open_link():
    a, b = member("a@example.com"), member("b@example.com", "Bo")
    bet_id, token = linked(a)
    assert b.post("/api/square/posts", json={"kind": "test", "title": "Try this please", "bet_id": bet_id}).status_code == 400
    r = a.post("/api/square/posts", json={"kind": "test", "title": "Try this please", "bet_id": bet_id})
    assert r.status_code == 201 and r.json()["link"] == f"/t/{token}"
    assert b.get("/api/square").json()["posts"][0]["link"] == f"/t/{token}"
    a.delete(f"/api/bets/{bet_id}/share")
    assert b.get("/api/square").json()["posts"][0]["link"] is None


def test_answers_from_fellow_members_are_feedback_and_never_decide():
    founder, fellow = member("a@example.com"), member("b@example.com", "Bo")
    bet_id, token = linked(founder, need=1, of=1)
    assert fellow.get(f"/api/t/{token}").json()["member"] is True
    assert "member" not in client().get(f"/api/t/{token}").json()
    assert fellow.post(f"/api/t/{token}", json={**ANSWER, "submission": "m1"}).status_code == 201
    t = founder.get(f"/api/bets/{bet_id}/evidence").json()
    assert t["members"] == 1 and t["counted"] == 0 and t["yes"] == 0 and t["state"] == "open"
    # a person outside the valley still decides it
    assert client().post(f"/api/t/{token}", json={**ANSWER, "submission": "s1"}).status_code == 201
    t = founder.get(f"/api/bets/{bet_id}/evidence").json()
    assert t["counted"] == 1 and t["state"] == "met"


def test_a_tester_cannot_claim_or_deny_membership():
    founder = member("a@example.com")
    bet_id, token = linked(founder, need=1, of=1)
    assert client().post(f"/api/t/{token}", json={**ANSWER, "member": True}).status_code in (201, 422)
    assert founder.get(f"/api/bets/{bet_id}/evidence").json().get("members", 0) == 0


def test_leaving_and_deleting_the_account_remove_everything():
    a, b = member("a@example.com"), member("b@example.com", "Bo")
    mine = post(a)
    b.post(f"/api/square/posts/{mine}/replies", json={"body": "here"})
    theirs = post(b, "Bo asks something")
    a.post(f"/api/square/posts/{theirs}/replies", json={"body": "my answer"})
    export = a.get("/api/auth/export").json()["town_square"]
    assert export["profile"]["name"] == "Maya" and export["posts"] and export["replies"][0]["body"] == "my answer"
    assert a.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    seen = b.get("/api/square").json()
    assert [p["id"] for p in seen["posts"]] == [theirs] and seen["posts"][0]["replies"] == 0
    assert "Maya" not in str(seen)
    assert b.delete("/api/square/profile").status_code == 200
    assert b.get("/api/square").json() == {"me": None, "posts": [], "people": [], "blocked": []}


def test_today_gathers_what_needs_you():
    a, b = member("a@example.com"), member("b@example.com", "Bo")
    today = date.today()
    a.post("/api/ws/tasks", json={"title": "Late thing", "due": (today - timedelta(days=2)).isoformat()})
    a.post("/api/ws/tasks", json={"title": "Today thing", "due": today.isoformat()})
    a.post("/api/ws/tasks", json={"title": "Someday thing"})
    a.post("/api/ws/clients", json={"name": "Clinic One", "next_action": "send quote", "next_date": today.isoformat()})
    a.post("/api/ws/clients", json={"name": "Won already", "stage": "won", "next_date": today.isoformat()})
    linked(a)
    pid = post(a)
    b.post(f"/api/square/posts/{pid}/replies", json={"body": "yes"})
    found = a.get(f"/api/today?today={today.isoformat()}").json()["items"]
    titles = [i["title"] for i in found]
    assert titles[0] == "Late thing" and "2 days late" in found[0]["why"]
    assert "Today thing" in titles and "Follow up with Clinic One" in titles and "Find testers: Rota tool" in titles
    assert any(i["kind"] == "reply" and i["href"] == f"/square#{pid}" for i in found)
    assert "Someday thing" not in titles and "Follow up with Won already" not in titles
    assert b.get("/api/today").json()["items"] == []  # nobody else's work leaks in
    assert client().get("/api/today").status_code == 401
    assert a.get("/api/today?today=yesterday").status_code == 400


def test_pages_exist_and_member_rule_is_written_down():
    c = client("a@example.com")
    for path in ("/today", "/square"):
        assert c.get(path).status_code == 200
    assert "members" in verdict.__doc__


def test_the_operator_can_see_reports_and_remove_things():
    import importlib.util
    import pathlib

    path = pathlib.Path(__file__).resolve().parent.parent / "tools" / "moderate.py"
    spec = importlib.util.spec_from_file_location("moderate", path)
    moderate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(moderate)
    a, b = member("a@example.com"), member("b@example.com", "Bo")
    pid = post(a, "Something rude")
    b.post(f"/api/square/posts/{pid}/replies", json={"body": "hmm"})
    b.post("/api/square/reports", json={"kind": "post", "id": pid})
    found = moderate.reports()
    assert found[0]["id"] == pid and found[0]["reports"] == 1 and "Something rude" in found[0]["text"]
    assert moderate.act("hide", pid).startswith("hide")
    assert b.get("/api/square").json()["posts"] == []
    moderate.act("show", pid)
    assert b.get("/api/square").json()["posts"] and moderate.reports() == []
    moderate.act("delete", pid)
    assert a.get("/api/square").json()["posts"] == [] and moderate.act("hide", pid) == "Nothing with that id."


def ref_of(viewer, name):
    return next(p for p in viewer.get("/api/square").json()["people"] if p["name"] == name)["ref"]


def test_leaving_and_rejoining_does_not_undo_a_block():
    alice, hank = member("a@example.com", "Alice"), member("h@example.com", "Hank")
    pid = post(alice, "Alice asks for help")
    alice.post("/api/square/blocks", json={"ref": ref_of(alice, "Hank")})
    assert hank.delete("/api/square/profile").status_code == 200
    assert hank.put("/api/square/profile", json={"name": "New Name"}).status_code == 200
    assert hank.get(f"/api/square/posts/{pid}").status_code == 404
    assert hank.post(f"/api/square/posts/{pid}/replies", json={"body": "me again"}).status_code == 404
    assert len(alice.get("/api/square").json()["blocked"]) == 1


def test_a_profile_can_be_reported_hidden_and_the_account_suspended():
    import importlib.util
    import pathlib

    path = pathlib.Path(__file__).resolve().parent.parent / "tools" / "moderate.py"
    spec = importlib.util.spec_from_file_location("moderate", path)
    moderate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(moderate)

    bad = member("bad@example.com", "Call 99999 \U0001F680")
    pid = post(bad, "A rude post here")
    others = [member(f"r{i}@example.com", f"R{i}") for i in range(3)]
    target = ref_of(others[0], "Call 99999 \U0001F680")
    for o in others:
        assert o.post("/api/square/reports", json={"kind": "profile", "id": target}).status_code == 201
    seen = others[0].get("/api/square").json()
    assert "99999" not in str(seen) and seen["posts"][0]["who"]["name"] == "A member under review"
    assert bad.get("/api/square").json()["me"]["hidden"] is True
    found = moderate.reports()
    assert found[0]["kind"] == "profile" and "99999" in found[0]["text"]
    assert moderate.act("suspend", pid).startswith("suspend")
    assert others[0].get("/api/square").json()["posts"] == []
    assert bad.post("/api/square/posts", json={"kind": "help", "title": "Still here?"}).status_code == 403
    assert bad.delete("/api/square/profile").status_code == 200
    assert bad.put("/api/square/profile", json={"name": "Fresh start"}).status_code == 403  # leaving does not lift it
    assert others[0].get("/api/auth/export").json()["town_square"]["reports_you_filed"] == []


def test_today_links_each_open_test_to_itself():
    a = client("a@example.com")
    first, _ = linked(a)
    second, _ = linked(a)
    hrefs = {i["href"] for i in a.get("/api/today").json()["items"] if i["kind"] == "test"}
    assert hrefs == {f"/decide?bet={first}", f"/decide?bet={second}"}


def promises(c):
    return [i for i in c.get("/api/today").json()["items"] if i["kind"] == "promise"]


def test_a_yes_stays_on_today_until_followed_up_even_after_the_test_is_finished():
    a = client("a@example.com")
    bet_id, token = linked(a, need=1, of=1)
    assert client().post(f"/api/t/{token}", json={**ANSWER, "submission": "y1", "name": "Dr Rao"}).status_code == 201
    found = promises(a)
    assert found[0]["title"] == "Dr Rao said yes" and "tester@example.com" in found[0]["why"]
    assert a.post(f"/api/bets/{bet_id}/outcome", json={"hypothesis_held": True}).status_code == 201
    assert promises(a)
    session = found[0]["id"]
    at = f"/api/bets/{bet_id}/sessions/{session}"
    later = (date.today() + timedelta(days=7)).isoformat()
    assert a.patch(at + "/later", json={"date": later}).status_code == 200 and not promises(a)
    assert a.patch(at + "/later", json={"date": date.today().isoformat()}).status_code == 200 and promises(a)
    assert a.patch(at + "/kept", json={"kept": "yes"}).status_code == 200 and not promises(a)


def test_a_yes_becomes_one_client_and_erasing_it_erases_the_copy():
    a, other = client("a@example.com"), client("b@example.com")
    bet_id, token = linked(a)
    client().post(f"/api/t/{token}", json={**ANSWER, "submission": "y1", "name": "Dr Rao"})
    client().post(f"/api/t/{token}", json={**ANSWER, "submission": "n1", "accepts": False})
    sessions = a.get(f"/api/bets/{bet_id}").json()["sessions"]
    yes = next(s for s in sessions if s["accepted"])
    no = next(s for s in sessions if not s["accepted"])
    at = f"/api/bets/{bet_id}/sessions/{yes['id']}"
    body = {"date": date.today().isoformat()}
    assert other.post(at + "/client", json=body).status_code == 404  # somebody else's test
    assert a.post(f"/api/bets/{bet_id}/sessions/{no['id']}/client", json=body).status_code == 404
    first, second = a.post(at + "/client", json=body), a.post(at + "/client", json=body)
    assert first.status_code == 201 and first.json()["id"] == second.json()["id"]
    clients = a.get("/api/ws/clients").json()
    assert len(clients) == 1 and clients[0]["email"] == "tester@example.com" and clients[0]["name"] == "Dr Rao"
    assert a.delete(at).status_code == 200  # the tester asked for their words to be erased
    left = a.get("/api/ws/clients").json()[0]
    assert left["name"] == "Erased contact" and not left.get("email") and "tester@example.com" not in str(left)
    assert not promises(a) and a.post(at + "/client", json=body).status_code == 404


def test_friends_and_members_yeses_are_not_chased():
    a, fellow = client("a@example.com"), client("b@example.com")
    bet_id, token = linked(a)
    client().post(f"/api/t/{token}", json={**ANSWER, "submission": "f1", "relationship": "friend"})
    fellow.post(f"/api/t/{token}", json={**ANSWER, "submission": "m1"})
    assert not promises(a)


def test_done_whats_next_sets_the_next_step_and_keeps_a_short_history():
    a, other = client("a@example.com"), client("b@example.com")
    today = date.today().isoformat()
    cid = a.post("/api/ws/clients", json={"name": "Clinic One", "next_action": "send quote", "next_date": today}).json()["id"]
    later = (date.today() + timedelta(days=5)).isoformat()
    assert other.post(f"/api/ws/clients/{cid}/log", json={"note": "x", "next": "y", "next_date": later}).status_code == 404
    r = a.post(f"/api/ws/clients/{cid}/log", json={"note": "They want  a call", "next": "call them", "next_date": later})
    assert r.status_code == 200
    item = r.json()
    assert item["next_action"] == "call them" and item["next_date"] == later
    assert item["history"][0] == {"date": today, "done": "send quote", "note": "They want a call"}
    assert not [i for i in a.get("/api/today").json()["items"] if i["kind"] == "client"]
    for i in range(30):
        a.post(f"/api/ws/clients/{cid}/log", json={"note": f"n{i}", "next": "again", "next_date": later})
    assert len(a.get("/api/ws/clients").json()[0]["history"]) == 20
    assert a.post(f"/api/ws/clients/{cid}/log", json={"next_date": "tomorrow"}).status_code == 400
    assert a.post(f"/api/ws/tasks/{cid}/log", json={}).status_code == 404


def test_the_week_shows_seven_days_and_nothing_done_closed_or_late():
    a = client("a@example.com")
    start = date.today()
    at = lambda n: (start + timedelta(days=n)).isoformat()
    for title, n, status in [("late", -1, "todo"), ("now", 0, "todo"), ("next week", 7, "todo"), ("too far", 8, "todo"), ("finished", 1, "done")]:
        a.post("/api/ws/tasks", json={"title": title, "due": at(n), "status": status})
    a.post("/api/ws/clients", json={"name": "Open", "next_date": at(2)})
    a.post("/api/ws/clients", json={"name": "Closed", "stage": "lost", "next_date": at(2)})
    days = a.get(f"/api/week?today={at(0)}").json()["days"]
    assert [d["date"] for d in days] == [at(i) for i in range(8)]
    titles = [i["title"] for d in days for i in d["items"]]
    assert titles == ["now", "Open: follow up", "next week"]


def test_a_reply_stays_on_today_until_it_is_read():
    a, b = member("a@example.com"), member("b@example.com", "Bo")
    pid = post(a)
    b.post(f"/api/square/posts/{pid}/replies", json={"body": "yes"})
    replies = lambda: [i for i in a.get("/api/today").json()["items"] if i["kind"] == "reply"]
    assert replies()
    b.get(f"/api/square/posts/{pid}")  # someone else reading it changes nothing
    assert replies()
    a.get(f"/api/square/posts/{pid}")
    assert not replies()


def test_a_testers_phone_number_never_reaches_an_ai_prompt():
    from app import ai, biz

    a = client("a@example.com")
    bet_id, token = linked(a)
    client().post(f"/api/t/{token}", json={**ANSWER, "submission": "p1", "name": "Dr Rao", "contact": "+91 98765 43210"})
    session = a.get(f"/api/bets/{bet_id}").json()["sessions"][0]["id"]
    today = date.today().isoformat()
    a.post(f"/api/bets/{bet_id}/sessions/{session}/client", json={"date": today})
    item = a.get("/api/ws/clients").json()[0]
    assert item["contact"] == "+91 98765 43210" and "98765" not in item.get("notes", "")
    a.post(f"/api/ws/clients/{item['id']}/log", json={"note": "rang 98765 43210 and rao@x.com", "next": "again", "next_date": today})
    item = a.get("/api/ws/clients").json()[0]
    sent = str(ai._no_contact(item))
    assert "98765" not in sent and "rao@x.com" not in sent and "Dr Rao" in sent and today in sent
    assert "98765" not in str(biz.SCHEMA)
    # followed up in one place only, and erasing takes the notes about them too
    assert not promises(a)
    assert a.delete(f"/api/bets/{bet_id}/sessions/{session}").status_code == 200
    assert "98765" not in str(a.get("/api/ws/clients").json())


def test_done_without_a_date_changes_nothing():
    a = client("a@example.com")
    today = date.today().isoformat()
    cid = a.post("/api/ws/clients", json={"name": "Clinic", "next_action": "send quote", "next_date": today}).json()["id"]
    assert a.post(f"/api/ws/clients/{cid}/log", json={"note": "spoke"}).status_code == 400
    kept = a.get("/api/ws/clients").json()[0]
    assert kept["next_action"] == "send quote" and kept["next_date"] == today and not kept.get("history")


def test_the_ai_and_the_screens_speak_of_the_same_test():
    from app import ai, db

    a = client("a@example.com")
    a.post("/api/bets", json={**BET, "hypothesis": "OLDER IDEA"})
    a.post("/api/bets", json={**BET, "hypothesis": "NEWER IDEA"})
    with db.connect() as c:
        uid = c.one("SELECT id FROM users WHERE email = ?", ("a@example.com",))[0]
    db.begin_request(uid)
    assert "NEWER IDEA" in ai._context() and "OLDER IDEA" not in ai._context()


def test_the_plain_work_screen_needs_a_sign_in():
    assert client().get("/work", follow_redirects=False).headers["location"] == "/login"
    page = client("a@example.com").get("/work")
    assert page.status_code == 200 and "work.js" in page.text


def test_visitors_get_the_front_page_and_members_get_the_valley():
    visitor = client()
    front = visitor.get("/")
    assert "Log in" in front.text and "trailer" in front.text and 'id="game"' not in front.text
    assert visitor.get("/sw.js").status_code == 200 and visitor.get("/static/manifest.webmanifest").status_code == 200
    for name in ("trailer.mp4", "trailer.webm", "poster.jpg", "icon-192.png", "icon-512.png"):
        assert visitor.get(f"/static/media/{name}").status_code == 200, name
    member_page = client("a@example.com").get("/")
    assert 'id="game"' in member_page.text


def test_meetings_show_on_today_and_the_week_and_are_validated():
    a, other = client("a@example.com"), client("b@example.com")
    today = date.today().isoformat()
    for bad in ({"link": "http://x.example"}, {"link": "javascript:alert(1)"}, {"time": "25:00"}, {"time": "9am"}, {"link": "https://a b"}):
        assert a.post("/api/ws/meetings", json={"title": "Call", **bad}).status_code == 400, bad
    made = a.post("/api/ws/meetings", json={"title": "Demo call", "who": "Priya", "date": today, "time": "09:30",
                                           "link": "https://meet.jit.si/x", "notes": "line one\nline two"})
    assert made.status_code == 201 and made.json()["notes"] == "line one\nline two" and made.json()["status"] == "planned"
    item = next(i for i in a.get("/api/today").json()["items"] if i["kind"] == "meeting")
    assert "09:30" in item["why"] and "Priya" in item["why"] and item["link"] == "https://meet.jit.si/x"
    assert any(i["title"] == "09:30 Demo call" for d in a.get("/api/week").json()["days"] for i in d["items"])
    assert other.get("/api/ws/meetings").json() == []
    a.patch(f"/api/ws/meetings/{made.json()['id']}", json={"status": "done"})
    assert not [i for i in a.get("/api/today").json()["items"] if i["kind"] == "meeting"]


def test_meeting_notes_to_tasks_scrubs_contacts_and_drops_inventions(monkeypatch):
    from app import ai, nvidia
    from app.config import settings

    a = client("a@example.com")
    mid = a.post("/api/ws/meetings", json={"title": "Call", "notes": "Asha will send the quote to rao@clinic.example, ring +91 98765 43210"}).json()["id"]
    assert a.post("/api/ai/meeting-tasks", json={"meeting_id": mid}).status_code == 503  # AI off: say so, change nothing
    monkeypatch.setattr(settings.__class__, "ai_provider", property(lambda self: "nvidia"))
    sent = {}

    def fake(system, user, schema, max_tokens):
        sent["user"] = user
        return {"tasks": [{"title": "Send the quote", "who": "Asha"}, {"title": "Send the quote", "who": "Asha"},
                          {"title": "Book a room", "who": "Invented Person"}, 7, {"who": "x"}]}

    monkeypatch.setattr(nvidia, "chat_json", fake)
    got = a.post("/api/ai/meeting-tasks", json={"meeting_id": mid}).json()["tasks"]
    assert "98765" not in sent["user"] and "rao@clinic.example" not in sent["user"] and "Asha" in sent["user"]
    assert got == [{"title": "Send the quote", "who": "Asha"}, {"title": "Book a room", "who": ""}]
    assert a.get("/api/ws/tasks").json() == []  # nothing is added until the founder picks
    assert client("b@example.com").post("/api/ai/meeting-tasks", json={"meeting_id": mid}).status_code == 404


def test_finishing_real_work_earns_xp_once_and_is_capped():
    from app import quest

    a = client("a@example.com")
    xp = lambda: a.get("/api/quest").json()
    tid = a.post("/api/ws/tasks", json={"title": "One"}).json()["id"]
    assert xp()["xp"] == 0  # adding work earns nothing
    a.patch(f"/api/ws/tasks/{tid}", json={"status": "done"})
    assert xp()["xp"] == quest.DEED_XP["task"] and xp()["deeds_today"] == 1
    for status in ("todo", "done", "done"):  # reopening and finishing again is not new work
        a.patch(f"/api/ws/tasks/{tid}", json={"status": status})
    assert xp()["xp"] == quest.DEED_XP["task"]
    cid = a.post("/api/ws/clients", json={"name": "Clinic"}).json()["id"]
    today = date.today().isoformat()
    for _ in range(3):
        a.post(f"/api/ws/clients/{cid}/log", json={"note": "rang", "next": "x", "next_date": today})
    assert xp()["xp"] == quest.DEED_XP["task"] + quest.DEED_XP["followup"]
    mid = a.post("/api/ws/meetings", json={"title": "Call"}).json()["id"]
    a.patch(f"/api/ws/meetings/{mid}", json={"status": "done"})
    assert any(b["id"] == "met" for b in xp()["badges"])
    for i in range(12):
        t_id = a.post("/api/ws/tasks", json={"title": f"t{i}"}).json()["id"]
        a.patch(f"/api/ws/tasks/{t_id}", json={"status": "done"})
    got = xp()
    assert got["xp"] == quest.DEED_XP_PER_DAY and got["deeds_today"] == 15
    assert any(b["id"] == "tasks-10" for b in got["badges"])
    assert client("b@example.com").get("/api/quest").json()["xp"] == 0


def test_recording_a_decision_and_a_kept_promise_count():
    a = client("a@example.com")
    bet_id, token = linked(a, need=1, of=1)
    client().post(f"/api/t/{token}", json={**ANSWER, "submission": "y1"})
    session = a.get(f"/api/bets/{bet_id}").json()["sessions"][0]["id"]
    a.patch(f"/api/bets/{bet_id}/sessions/{session}/kept", json={"kept": "yes"})
    a.post(f"/api/bets/{bet_id}/outcome", json={"hypothesis_held": True})
    got = a.get("/api/quest").json()
    assert got["deeds_today"] == 2 and got["xp"] == 25


def test_quick_add_by_ai_checks_everything_the_model_says(monkeypatch):
    from app import ai, nvidia
    from app.config import settings

    a = client("a@example.com")
    cid = a.post("/api/ws/clients", json={"name": "City Clinic"}).json()["id"]
    today = date.today()
    assert a.post("/api/ai/quick", json={"text": "call tomorrow"}).status_code == 503   # no AI: say so
    monkeypatch.setattr(settings.__class__, "ai_provider", property(lambda self: "nvidia"))
    sent, reply = {}, {}

    def fake(system, user, schema, max_tokens):
        sent["user"] = user
        return dict(reply)

    monkeypatch.setattr(nvidia, "chat_json", fake)
    reply.update(kind="followup", title="email City Clinic the quote", day="+3", time="00:00", who="City Clinic")
    got = a.post("/api/ai/quick", json={"text": "email City Clinic the quote in 3 days, 98765 43210", "today": today.isoformat()}).json()
    assert got["date"] == (today + timedelta(days=3)).isoformat() and got["time"] == "" and got["clientId"] == cid
    assert got["kind"] == "followup" and "98765" not in sent["user"] and "City Clinic" in sent["user"]
    assert a.get("/api/ws/clients").json()[0].get("next_date", "") == ""   # nothing saved by reading
    reply.update(kind="followup", title="Buy a yacht and celebrate loudly", day="2020-01-01", time="25:99", who="Invented Man")
    got = a.post("/api/ai/quick", json={"text": "water the plants"}).json()
    assert got == {**got, "title": "water the plants", "kind": "task", "who": "", "time": "", "said": False, "clientId": ""}


def test_day_codes_become_dates_in_code():
    from app.ai import day_from_code

    saturday = date(2026, 11, 28)
    want = {"today": "2026-11-28", "tomorrow": "2026-11-29", "+14": "2026-12-12", "fri": "2026-12-04", "friday": "2026-12-04",
            "sat": "2026-12-05", "nextweek-mon": "2026-11-30", "nextweek-fri": "2026-12-04", "01-03": "2027-01-03", "12-05": "2026-12-05",
            "": "", "02-31": "", "someday": "", "+999": "", "monkey": "", "2026-12-01": ""}
    for code, expected in want.items():
        assert day_from_code(code, saturday) == expected, code


def test_following_and_cheering():
    a, b, c = member("fa@example.com", "Asha"), member("fb@example.com", "Bo"), member("fc@example.com", "Chi")
    ref = next(p["ref"] for p in b.get("/api/square").json()["people"] if p["name"] == "Asha")
    r = a.post("/api/square/posts", json={"kind": "win", "title": "First paying customer today"})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert b.post("/api/square/follows", json={"ref": ref}).status_code == 201
    assert a.post("/api/square/follows", json={"ref": ref}).status_code == 400  # not yourself
    assert a.get("/api/square").json()["me"]["followers"] == 1
    assert all("followers" not in p for p in b.get("/api/square").json()["people"])  # nobody else sees it
    assert b.post(f"/api/square/posts/{pid}/cheer").json() == {"cheers": 1, "cheered": True}
    assert c.post(f"/api/square/posts/{pid}/cheer").json()["cheers"] == 2
    assert b.post(f"/api/square/posts/{pid}/cheer").json() == {"cheers": 1, "cheered": False}  # press again to take back
    assert a.post(f"/api/square/posts/{pid}/cheer").status_code == 400
    friend = b.get("/api/square/friends").json()["friends"][0]
    assert (friend["name"], friend["post"]["title"], friend["post"]["kind"]) == ("Asha", "First paying customer today", "win")
    assert "example.com" not in str(b.get("/api/square/friends").json())
    seen = b.get("/api/square").json()
    assert next(p for p in seen["posts"] if p["id"] == pid)["following"] is True
    # blocking removes the follow both ways, and their cheer disappears from view
    bo = next(p["ref"] for p in a.get("/api/square").json()["people"] if p["name"] == "Bo")
    assert a.post("/api/square/blocks", json={"ref": bo}).status_code == 201
    assert b.get("/api/square/friends").json()["friends"] == []
    assert b.post("/api/square/follows", json={"ref": ref}).status_code == 404
    c.post("/api/square/follows", json={"ref": ref})
    assert "Asha" in c.get("/api/auth/export").json()["town_square"]["people_you_follow"]
    a.delete("/api/square/profile")  # leaving takes the follows and cheers with it
    assert c.get("/api/square/friends").json()["friends"] == []
    assert client().get("/api/square/friends").status_code == 401


def lock_body(**change):
    return {"question": "Will the thermal model match the test?", "prediction": "Within 2 degrees on all 5 points.",
            "rule": "Met only if all 5 readings differ by 2.0 C or less.", "judge_by": (date.today() + timedelta(days=30)).isoformat(),
            "field": "space", "name": "Team Red", **change}


def test_a_locked_prediction_cannot_be_reworded_and_is_judged_once():
    import hashlib

    a, b, anyone = client("lock-a@example.com"), client("lock-b@example.com"), client()
    for bad in ({"question": "short"}, {"judge_by": "2001-01-01"}, {"judge_by": "soon"}, {"prediction": "see https://example.com now"},
                {"rule": "mail me@example.com to see it"}):
        assert a.post("/api/locks", json=lock_body(**bad)).status_code == 400, bad
    dated = a.post("/api/locks", json=lock_body(prediction="Launch before 2027-03-15 with 1000000 samples."))  # numbers are fine
    assert dated.status_code == 201, dated.text
    made = a.post("/api/locks", json=lock_body()).json()
    seen = anyone.get(f"/api/public/locks/{made['id']}").json()
    assert hashlib.sha256(seen["text"].encode()).hexdigest() == seen["hash"] == made["hash"]
    assert seen["result"] == "" and seen["author_locks"] == {"made": 2, "removed": 0, "judged": 0}
    assert "example.com" not in str(seen) and "user_id" not in str(seen)
    assert b.post(f"/api/locks/{made['id']}/result", json={"result": "met"}).status_code == 404
    assert anyone.post(f"/api/locks/{made['id']}/result", json={"result": "met"}).status_code == 401
    assert a.patch(f"/api/locks/{made['id']}", json={"prediction": "other"}).status_code in (404, 405)
    assert a.post(f"/api/locks/{made['id']}/result", json={"result": "not met", "note": "Two points were 3 C off."}).status_code == 200
    assert a.post(f"/api/locks/{made['id']}/result", json={"result": "met"}).status_code == 409
    assert anyone.get(f"/api/public/locks/{made['id']}").json()["result"] == "not met"
    assert a.get("/api/auth/export").json()["locked_predictions"][-1]["result"] == "not met"
    # removing the one that failed still shows on the other
    assert a.delete(f"/api/locks/{made['id']}").status_code == 204
    assert anyone.get(f"/api/public/locks/{made['id']}").status_code == 404
    other = anyone.get(f"/api/public/locks/{dated.json()['id']}").json()
    assert other["author_locks"] == {"made": 2, "removed": 1, "judged": 0}
    with db.connect() as c:
        assert "thermal" not in str(c.all("SELECT body, note FROM locks WHERE removed = 1"))
    a.post("/api/auth/delete-account", json={"password": PASSWORD})
    assert anyone.get(f"/api/public/locks/{dated.json()['id']}").status_code == 404
    assert anyone.get(f"/l/{made['id']}").status_code == 200  # the page itself loads and says it is gone


def test_review_the_following_filter_reaches_older_posts():
    a, b = member("old@example.com", "Asha"), member("reader@example.com", "Bo")
    pid = post(a, "An older post from someone I follow")
    ref = next(p["ref"] for p in b.get("/api/square").json()["people"] if p["name"] == "Asha")
    b.post("/api/square/follows", json={"ref": ref})
    with db.connect() as c:
        c.execute("UPDATE posts SET created = created - 100000 WHERE id = ?", (pid,))
        for i in range(60):  # newer posts by someone else push it off the first page
            c.execute("INSERT INTO posts (id, user_id, kind, title, body, bet_id, created, hidden) VALUES (?, 'u_noise', 'help', ?, '', '', ?, 0)",
                      (f"noise{i}", f"Another post {i}", int(time.time())))
    assert pid not in [p["id"] for p in b.get("/api/square").json()["posts"]]
    assert [p["id"] for p in b.get("/api/square?kind=following").json()["posts"]] == [pid]

