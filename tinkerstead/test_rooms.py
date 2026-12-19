"""Meeting rooms: who may do what, what the record says, and that guests only ever see the one room."""
import json
import pathlib

from app import db, rooms
from tests.test_launch import PASSWORD, client, hosted_like  # noqa: F401  (hosted_like is a fixture)

SAMPLE = json.loads((pathlib.Path(__file__).parent / "tally_case.json").read_text(encoding="utf-8"))


def made(kind="client", **more):
    host = client(f"host-{kind}-{len(more)}@example.com")
    ident = host.post("/api/rooms", json={"kind": kind, "title": "Review", "agenda": ["Welcome", " ", "Decide"], **more}).json()["id"]
    seat = host.post(f"/api/rooms/{ident}/enter", json={"name": "Asha"}).json()
    return host, ident, seat


def head(seat):
    return {"X-Room-Person": seat["pid"], "X-Room-Key": seat["key"]}


def join(ident, name):
    guest = client()
    r = guest.post(f"/api/public/room/{ident}/join", json={"name": name})
    assert r.status_code == 200, r.text
    return guest, r.json()


def act(c, ident, seat, kind, **more):
    return c.post(f"/api/public/room/{ident}/act", json={"type": kind, **more}, headers=head(seat))


def state(c, ident, seat, v=0):
    return c.get(f"/api/public/room/{ident}/state?v={v}", headers=head(seat)).json()


def test_a_guest_joins_with_a_name_and_sees_only_that_room():
    host, ident, seat = made()
    guest, mine = join(ident, "Asha")
    s = state(guest, ident, mine)
    assert s["you"] == {"pid": mine["pid"], "name": "Asha 2", "host": False}                # a second Asha is told apart
    assert [a["text"] for a in s["room"]["agenda"]] == ["Welcome", "Decide"] and len(s["people"]) == 2
    assert "key" not in json.dumps(s) and state(guest, ident, mine, s["version"])["room"] is None
    assert guest.get(f"/api/public/room/{ident}/state", headers={**head(mine), "X-Room-Key": "wrong"}).status_code == 403
    assert guest.get(f"/api/public/room/{ident}/state", headers=head(seat) | {"X-Room-Key": mine["key"]}).status_code == 403
    assert guest.get("/api/rooms").status_code == 401 and guest.get("/api/ws/tasks").status_code == 401
    assert guest.get("/api/public/room/nothing").status_code == 404
    other = client("someone@example.com")
    assert other.post(f"/api/rooms/{ident}/enter", json={"name": "X"}).status_code == 404 and other.delete(f"/api/rooms/{ident}").status_code == 404


def test_guests_cannot_do_the_hosts_part():
    host, ident, seat = made()
    guest, mine = join(ident, "Ben")
    for kind in ("agenda_add", "poll_open", "lock", "end", "show", "timer", "speaker"):
        assert act(guest, ident, mine, kind, text="x", options=["a", "b"]).status_code == 403, kind
    assert act(guest, ident, mine, "remove", value=seat["pid"]).status_code == 403
    assert act(guest, ident, mine, "motion_add", text="no motions in a client meeting").status_code == 400
    assert act(guest, ident, mine, "nonsense").status_code == 400
    assert act(host, ident, seat, "show", value="javascript:alert(1)").status_code == 400
    assert act(host, ident, seat, "show", value="http://plain.example.com").status_code == 400
    assert act(host, ident, seat, "show", value="https://preview.example.com/x").status_code == 200


def test_a_decision_is_sealed_only_when_everyone_present_agrees():
    host, ident, seat = made()
    guest, mine = join(ident, "Ben")
    assert act(host, ident, seat, "decision_add", text="Ship on Friday").status_code == 200
    d = state(host, ident, seat)["room"]["decisions"][0]
    assert d["agree"] == [seat["pid"]] and not d["sealed"]
    act(guest, ident, mine, "agree", id=d["id"])
    d = state(host, ident, seat)["room"]["decisions"][0]
    assert d["sealed"] and set(d["agree"]) == {seat["pid"], mine["pid"]}
    assert act(guest, ident, mine, "agree", id=d["id"]).status_code == 400                    # cannot be taken back quietly
    assert act(host, ident, seat, "decision_remove", id=d["id"]).status_code == 403


def test_a_board_motion_needs_a_seconder_counts_votes_and_checks_quorum():
    host, ident, seat = made("board", quorum=3)
    a, ben = join(ident, "Ben")
    b, cai = join(ident, "Cai")
    act(a, ident, ben, "motion_add", text="Approve the budget")
    m = state(host, ident, seat)["room"]["motions"][0]
    assert act(host, ident, seat, "motion_open", id=m["id"]).status_code == 400
    assert act(a, ident, ben, "second", id=m["id"]).status_code == 400                        # not their own
    assert act(b, ident, cai, "second", id=m["id"]).status_code == 200
    assert act(a, ident, ben, "motion_vote", id=m["id"], value="for").status_code == 400      # not open yet
    assert act(host, ident, seat, "motion_open", id=m["id"]).status_code == 200
    for who, c, value in ((seat, host, "for"), (ben, a, "against"), (ben, a, "for"), (cai, b, "abstain")):
        assert act(c, ident, who, "motion_vote", id=m["id"], value=value).status_code == 200
    act(host, ident, seat, "motion_close", id=m["id"])
    assert state(host, ident, seat)["room"]["motions"][0]["result"] == "carried"
    assert act(host, ident, seat, "motion_remove", id=m["id"]).status_code == 403             # a voted motion stays
    act(a, ident, ben, "motion_add", text="Second one")
    m2 = state(host, ident, seat)["room"]["motions"][1]
    act(host, ident, seat, "second", id=m2["id"])
    act(host, ident, seat, "motion_open", id=m2["id"])
    act(host, ident, seat, "motion_vote", id=m2["id"], value="for")
    act(host, ident, seat, "motion_close", id=m2["id"])
    assert state(host, ident, seat)["room"]["motions"][1]["result"].startswith("no quorum")


def test_ending_fixes_one_record_with_a_tally_for_everyone():
    host, ident, seat = made("team")
    guest, mine = join(ident, "Ben")
    act(host, ident, seat, "poll_open", text="Friday demo?", options=["Yes", "No", ""])
    poll = state(host, ident, seat)["room"]["polls"][0]
    assert poll["options"] == ["Yes", "No"]
    act(guest, ident, mine, "vote", id=poll["id"], number=0)
    assert act(guest, ident, mine, "vote", id=poll["id"], number=3).status_code == 400
    act(guest, ident, mine, "checkin", text="shipped login", value="tests", owner="the API")
    act(guest, ident, mine, "note_add", value="good", text="Calm week")
    act(guest, ident, mine, "action_add", text="Write notes", owner="Ben", due="2027-01-05")
    act(host, ident, seat, "chat", text="private chatter")
    assert act(host, ident, seat, "end").status_code == 200
    room = state(guest, ident, mine)["room"]
    for wanted in ("Team meeting: Review", "Attended: Asha, Ben", "Friday demo?: Yes 1, No 0", "stuck on: the API", "Calm week", "Write notes — Ben, by 2027-01-05", "not a signature"):
        assert wanted in room["summary"], wanted
    assert "private chatter" not in room["summary"] and room["tally"] == rooms.tally_of(room["summary"])
    assert act(guest, ident, mine, "chat", text="late").status_code == 403
    assert client().post(f"/api/public/room/{ident}/join", json={"name": "Late"}).status_code == 403
    assert host.get("/api/rooms").json()[0]["tally"] == room["tally"]


def test_the_tally_is_the_same_whatever_the_line_endings():
    assert rooms.tally_of(SAMPLE["text"]) == SAMPLE["tally"]
    assert rooms.tally_of(SAMPLE["text"].replace("\n", "\r\n") + "\n\n") == SAMPLE["tally"]
    assert rooms.tally_of(SAMPLE["text"] + "!") != SAMPLE["tally"]


def test_the_door_can_be_closed_people_removed_and_the_room_erased():
    host, ident, seat = made()
    guest, mine = join(ident, "Ben")
    act(host, ident, seat, "lock")
    assert client().post(f"/api/public/room/{ident}/join", json={"name": "Cai"}).status_code == 403
    assert act(host, ident, seat, "remove", value=mine["pid"]).status_code == 200
    assert guest.get(f"/api/public/room/{ident}/state", headers=head(mine)).status_code == 403
    assert host.delete(f"/api/rooms/{ident}").status_code == 204
    assert guest.get(f"/api/public/room/{ident}").status_code == 404
    with db.connect() as c:
        assert c.one("SELECT COUNT(*) FROM room_people WHERE room_id = ?", (ident,))[0] == 0


def test_walking_and_reactions_stay_inside_the_rules():
    host, ident, seat = made()
    url = f"/api/public/room/{ident}/move"
    assert host.post(url, json={"x": 100, "y": 200, "hand": True, "emote": "🎉"}, headers=head(seat)).status_code == 200
    assert host.post(url, json={"emote": "<b>"}, headers=head(seat)).status_code == 200
    assert host.post(url, json={"x": 9999}, headers=head(seat)).status_code == 422
    me = state(host, ident, seat)["people"][0]
    assert (me["x"], me["y"], me["hand"], me["emote"]) == (100, 200, True, "🎉")


def test_the_room_is_in_the_export_and_goes_with_the_account():
    host, ident, _ = made()
    assert "Review" in json.dumps(host.get("/api/auth/export").json()["meeting_rooms"])
    assert host.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    assert client().get(f"/api/public/room/{ident}").status_code == 404
    with db.connect() as c:
        assert c.one("SELECT COUNT(*) FROM room_people")[0] == 0 and c.one("SELECT COUNT(*) FROM rooms")[0] == 0


def test_a_room_comes_back_from_a_backup(tmp_path):
    from tools import backup

    host, ident, seat = made()
    act(host, ident, seat, "decision_add", text="Keep this")
    target = tmp_path / "out" / "backup.json"
    counts = backup.save(target)
    assert counts["rooms"] == 1 and counts["room_people"] == 1
    with db.connect() as c:
        for table in [*backup.TABLES, "sessions", "counters"]:
            c.execute(f"DELETE FROM {table}")
    assert backup.restore(target) == counts
    assert state(client(), ident, seat)["room"]["decisions"][0]["text"] == "Keep this"
