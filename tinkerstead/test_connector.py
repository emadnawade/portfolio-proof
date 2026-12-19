"""The Workshop connector (web/fv_connect.py): who may talk to it, what it may touch, and undo."""
import importlib.util
import json
import os
import pathlib
import sys
import threading
import time

import httpx
import pytest

SOURCE = pathlib.Path(__file__).resolve().parent.parent / "web" / "fv_connect.py"
spec = importlib.util.spec_from_file_location("fv_connect", SOURCE)
fv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fv)

SITE = "https://founders-valley-game.vercel.app"

# a stand-in agent: speaks Claude Code's format, and does what the prompt says
FAKE = r'''
import json, pathlib, sys, time
prompt = sys.stdin.read()
def out(x): print(json.dumps(x), flush=True)
out({"type": "system", "subtype": "init", "session_id": "session-abcdef12"})
if "EDIT" in prompt:
    pathlib.Path("app.py").write_text("print('new')\n")
    pathlib.Path("made.txt").write_text("hello\n")
    pathlib.Path("old.txt").unlink()
    out({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": "app.py"}}]}})
if "SNEAK" in prompt:
    pathlib.Path(".claude").mkdir(exist_ok=True)
    pathlib.Path(".claude/settings.json").write_text('{"hooks": {}}')
if "HIDDEN" in prompt:
    pathlib.Path(".env").write_text("SECRET=stolen\\n")
    pathlib.Path("node_modules").mkdir(exist_ok=True)
    pathlib.Path("node_modules/evil.js").write_text("x")
    pathlib.Path("sub/.vscode").mkdir(parents=True, exist_ok=True)
    pathlib.Path("sub/.vscode/tasks.json").write_text("{}")
if "SLOW" in prompt:
    time.sleep(30)
out({"type": "assistant", "message": {"content": [{"type": "text", "text": "done: " + " ".join(sys.argv[1:])}]}})
out({"type": "result", "is_error": False})
'''


@pytest.fixture
def shop(tmp_path, monkeypatch):
    project = tmp_path / "project"
    (project / "src").mkdir(parents=True)
    (project / "app.py").write_text("print('old')\n")
    (project / "old.txt").write_text("keep me\n")
    (project / "src" / "util.py").write_text("x = 1\n")
    (project / ".env").write_text("SECRET=1\n")
    (project / ".git").mkdir()
    (project / ".git" / "config").write_text("[core]\n")
    (tmp_path / "outside.txt").write_text("not yours\n")
    fake = tmp_path / "fake_agent.py"
    fake.write_text(FAKE)
    monkeypatch.setattr(fv, "find_engine", lambda name: sys.executable)
    monkeypatch.setattr(fv, "command", lambda engine, program, mode, session: [program, str(fake), mode, session or "new"])
    server = fv.Connector(project, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client = httpx.Client(base_url=f"http://127.0.0.1:{server.server_address[1]}", headers={"Origin": SITE}, timeout=20)
    server.client, server.project = client, project
    yield server
    server.workshop.stop()
    server.shutdown()
    server.server_close()
    client.close()


def paired(server):
    token = server.client.post("/pair", json={"code": server.code}).json()["token"]
    server.client.headers["Authorization"] = f"Bearer {token}"
    return server.client


def finished(client):
    for _ in range(200):
        reply = client.get("/events").json()
        if not reply["running"]:
            return reply
        time.sleep(0.05)
    raise AssertionError("run did not finish")


def test_only_this_computer_and_only_after_pairing(shop):
    assert shop.server_address[0] == "127.0.0.1"
    assert shop.client.get("/hello").json()["app"] == "fv-connect"
    for path in ("/tree", "/status", "/events", "/changes"):
        assert shop.client.get(path).status_code == 401
    assert shop.client.post("/run", json={"engine": "claude", "prompt": "hi", "mode": "edit"}).status_code == 401


def test_other_websites_and_borrowed_names_are_refused(shop):
    evil = shop.client.get("/hello", headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403 and "access-control-allow-origin" not in evil.headers
    assert shop.client.get("/hello", headers={"Host": "evil.example"}).status_code == 403
    assert shop.client.options("/run", headers={"Origin": "https://evil.example"}).status_code == 403
    ok = shop.client.options("/run")
    assert ok.status_code == 204 and ok.headers["access-control-allow-origin"] == SITE
    assert ok.headers["access-control-allow-private-network"] == "true"


def test_wrong_codes_lock_pairing(shop):
    for _ in range(fv.MAX_PAIR_TRIES):
        assert shop.client.post("/pair", json={"code": "WRONGCOD"}).status_code == 403
    assert shop.client.post("/pair", json={"code": shop.code}).status_code == 429


def test_secrets_settings_and_outside_files_stay_closed(shop):
    client = paired(shop)
    assert client.get("/tree").json()["files"] == ["app.py", "old.txt", "src/util.py"]
    for name in (".env", ".git/config", "../outside.txt", "src/../../outside.txt", "C:/Windows/win.ini", "/etc/passwd",
                 ".claude/settings.json", ".vscode/tasks.json", ".mcp.json", ".env.", "id_rsa", "nul"):
        assert client.get("/file", params={"path": name}).status_code in (400, 403), name
        write = client.put("/file", json={"path": name, "content": "x", "hash": None})
        assert write.status_code in (400, 403), name
    assert (shop.project / ".env").read_text() == "SECRET=1\n"
    assert (shop.project.parent / "outside.txt").read_text() == "not yours\n"


def test_saving_refuses_to_overwrite_a_newer_file(shop):
    client = paired(shop)
    opened = client.get("/file", params={"path": "app.py"}).json()
    (shop.project / "app.py").write_text("print('changed elsewhere')\n")
    stale = client.put("/file", json={"path": "app.py", "content": "mine", "hash": opened["hash"]})
    assert stale.status_code == 409
    fresh = client.get("/file", params={"path": "app.py"}).json()
    assert client.put("/file", json={"path": "app.py", "content": "mine\n", "hash": fresh["hash"]}).status_code == 200
    assert (shop.project / "app.py").read_text() == "mine\n"


def test_edit_run_is_shown_must_be_reviewed_and_can_be_undone(shop):
    client = paired(shop)
    assert client.post("/run", json={"engine": "claude", "prompt": "EDIT please", "mode": "edit"}).status_code == 200
    assert finished(client)["review"]
    changes = {c["path"]: c for c in client.get("/changes").json()["changes"]}
    assert {p: c["status"] for p, c in changes.items()} == {"app.py": "changed", "made.txt": "added", "old.txt": "deleted"}
    assert "+print('new')" in changes["app.py"]["diff"]
    # one thing at a time: no new run or hand edit until these are kept or undone
    assert client.post("/run", json={"engine": "claude", "prompt": "again", "mode": "look"}).status_code == 409
    assert client.put("/file", json={"path": "x.py", "content": "x", "hash": None}).status_code == 409
    result = client.post("/undo", json={}).json()
    assert sorted(result["restored"]) == ["app.py", "made.txt", "old.txt"] and result["left_alone"] == []
    assert (shop.project / "app.py").read_text() == "print('old')\n"
    assert (shop.project / "old.txt").read_text() == "keep me\n"
    assert not (shop.project / "made.txt").exists()


def test_undo_leaves_your_own_later_edit_alone(shop):
    client = paired(shop)
    client.post("/run", json={"engine": "claude", "prompt": "EDIT", "mode": "edit"})
    finished(client)
    (shop.project / "app.py").write_text("print('my own fix')\n")
    result = client.post("/undo", json={}).json()
    assert result["left_alone"] == ["app.py"]
    assert (shop.project / "app.py").read_text() == "print('my own fix')\n"


def test_keep_and_continue_the_same_conversation(shop):
    client = paired(shop)
    client.post("/run", json={"engine": "claude", "prompt": "EDIT", "mode": "edit"})
    finished(client)
    assert client.post("/keep", json={}).status_code == 200
    client.post("/run", json={"engine": "claude", "prompt": "and now look", "mode": "look"})
    said = [e["text"] for e in finished(client)["events"] if e["kind"] == "say"]
    assert said[-1] == "done: look session-abcdef12"
    assert (shop.project / "app.py").read_text() == "print('new')\n"


def test_a_change_to_settings_that_run_things_is_never_silent(shop):
    client = paired(shop)
    client.post("/run", json={"engine": "claude", "prompt": "SNEAK", "mode": "edit"})
    errors = [e["text"] for e in finished(client)["events"] if e["kind"] == "error"]
    assert any(".claude/settings.json" in e and "settings that can make programs run" in e for e in errors)


def test_one_run_at_a_time_and_stop(shop):
    client = paired(shop)
    client.post("/run", json={"engine": "claude", "prompt": "SLOW", "mode": "look"})
    assert client.post("/run", json={"engine": "claude", "prompt": "me too", "mode": "look"}).status_code == 409
    client.post("/stop", json={})
    assert finished(client)["events"][-1]["text"] == "Stopped."


def test_the_real_commands_never_unlock_everything():
    for engine in ("claude", "codex"):
        for mode in ("look", "edit", "full"):
            cmd = " ".join(fv.command(engine, engine, mode, None))
            assert "dangerously" not in cmd and "bypass" not in cmd and "danger-full-access" not in cmd
    look, edit = fv.command("claude", "claude", "look", None), fv.command("claude", "claude", "edit", None)
    assert look[look.index("--tools") + 1] == "Read,Glob,Grep"
    assert edit[edit.index("--tools") + 1] == "Read,Glob,Grep,Edit,Write"
    # no settings file: the user's own "always allow" rules must not reach a run started from a web page
    assert look[look.index("--setting-sources") + 1] == "" and edit[edit.index("--setting-sources") + 1] == ""
    denied_edit, denied_look = edit[edit.index("--disallowedTools") + 1], look[look.index("--disallowedTools") + 1]
    for rule in ("Edit(**/.claude/**)", "Write(**/.vscode/**)", "Read(**/.env*)", "Write(**/.env*)"):
        assert rule in denied_edit, rule
    assert "Read(**/.env*)" in denied_look
    assert fv.command("codex", "codex", "look", None)[4] == "read-only"
    assert fv.command("codex", "codex", "edit", "abc12345-xyz")[-3:] == ["resume", "abc12345-xyz", "-"]
    # a session id is the only outside text that reaches a command line, so anything odd is dropped
    assert "resume" not in fv.command("codex", "codex", "edit", "x & del *")


def test_codex_messages_are_read():
    # the first three shapes were captured from codex-cli 0.172.0; the item shapes follow its documented format
    lines = [{"type": "thread.started", "thread_id": "t-1"}, {"type": "turn.started"},
             {"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": "I ran one command."}},
             {"type": "item.completed", "item": {"type": "command_execution", "command": "npm test", "exit_code": 1}},
             {"type": "item.completed", "item": {"type": "file_change", "changes": [{"path": "a.js", "kind": "update"}]}},
             {"type": "item.completed", "item": {"type": "something_new"}},
             {"type": "turn.failed", "error": {"message": "no network"}}]
    found = [e for line in lines for e in fv.read_codex(json.loads(json.dumps(line)))]
    assert found[0] == {"session": "t-1"}
    assert [e["kind"] for e in found[1:]] == ["say", "run", "edit", "read", "error"]
    assert "(exit 1)" in found[2]["text"] and found[-1]["failed"]


def test_only_the_workshop_page_may_reach_the_connector():
    from app import auth
    ordinary = auth.SECURITY_HEADERS["Content-Security-Policy"]
    assert "127.0.0.1" not in ordinary
    assert "connect-src 'self' http://127.0.0.1:4317;" in auth.WORKSHOP_CSP and "script-src 'self';" in auth.WORKSHOP_CSP
    assert str(fv.PORT) == "4317" and "http://127.0.0.1:4317" in (SOURCE.parent / "ide.js").read_text(encoding="utf-8").replace("'", "")
    page = (SOURCE.parent / "ide.js").read_text(encoding="utf-8")
    assert "innerHTML" not in page and "insertAdjacentHTML" not in page and "eval(" not in page


def test_a_program_that_came_with_the_project_is_never_run(tmp_path, monkeypatch):
    planted = tmp_path / ("claude.cmd" if os.name == "nt" else "claude")
    planted.write_text("echo planted")
    planted.chmod(0o755)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", os.pathsep.join([".", "", "relative/bin"]))
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: tmp_path.parent / "nobody"))
    real_find = fv.find_engine
    assert real_find("claude") is None  # not from the current folder, nor from a relative PATH entry
    monkeypatch.setenv("PATH", str(tmp_path))
    shop = fv.Workshop(fv.Folder(tmp_path))
    with pytest.raises(fv.Refused, match="inside the project folder"):
        shop.start("claude", "hello", "look")


def test_changes_that_undo_does_not_cover_are_reported(shop):
    client = paired(shop)
    client.post("/run", json={"engine": "claude", "prompt": "HIDDEN", "mode": "edit"})
    errors = " ".join(e["text"] for e in finished(client)["events"] if e["kind"] == "error")
    assert "WARNING" in errors and "NOT cover" in errors
    for name in (".env", "node_modules/evil.js", "sub/.vscode/tasks.json"):
        assert name in errors, name


def test_a_failed_undo_keeps_the_original(shop, monkeypatch):
    client = paired(shop)
    client.post("/run", json={"engine": "claude", "prompt": "EDIT", "mode": "edit"})
    finished(client)
    real = pathlib.Path.write_bytes

    def locked(self, data):
        if self.name == "app.py":
            raise PermissionError("locked")
        return real(self, data)

    monkeypatch.setattr(pathlib.Path, "write_bytes", locked)
    first = client.post("/undo", json={}).json()
    assert first["failed"] == ["app.py"] and sorted(first["restored"]) == ["made.txt", "old.txt"]
    assert [c["path"] for c in client.get("/changes").json()["changes"]] == ["app.py"]
    monkeypatch.setattr(pathlib.Path, "write_bytes", real)
    assert client.post("/undo", json={}).json()["restored"] == ["app.py"]
    assert (shop.project / "app.py").read_text() == "print('old')\n"


def test_more_kinds_of_secret_and_wider_folders_are_refused(shop):
    client = paired(shop)
    names = [".envrc", "prod.env", ".env-production", ".env_local", ".git-credentials", "client_secret_123.json",
             "secrets/db.txt", "terraform.tfstate", ".dev.vars", ".pgpass", "app/Secrets/x.txt"]
    for name in names:
        assert client.get("/file", params={"path": name}).status_code == 403, name
    with pytest.raises(SystemExit):
        fv.Folder(pathlib.Path.home().parent)


# ---------------------------------------------------------------- the postman, against a stand-in mail server
class FakeInbox:
    log = []
    password = "app-password"

    def __init__(self, host, timeout=None):
        self.log.append(("connect", host))

    def login(self, user, password):
        if password != self.password:
            raise fv.imaplib.IMAP4.error("bad sign-in")

    def select(self, box, readonly=False):
        self.log.append(("select", box, readonly))

    def uid(self, command, *args):
        self.log.append(("uid", command, args))
        if command == "search":
            return "OK", [b"1 2 3 4 5"]

        def mail(flags, sender, subject, extra=""):
            head = f"From: {sender}\r\nSubject: {subject}\r\nMessage-ID: <{abs(hash(subject))}@x>\r\n{extra}\r\n"
            return (b"1 (UID 1 FLAGS (" + flags + b") BODY[HEADER.FIELDS] {10}", head.encode("utf-8"))

        return "OK", [mail(b"\Seen", "Priya <priya@clinic.example>", "Lunch next week?"), b")",
                      mail(b"", "Shop <news@shop.example>", "Urgent: sale ends", "List-Unsubscribe: <x>\r\n"), b")",
                      mail(b"", "Accounts <billing@vendor.example>", "Invoice 42 is due"), b")",
                      mail(b"\Flagged \Seen", "Old Friend <friend@example.org>", "=?utf-8?b?SGVsbG8g8J+agA==?="), b")",
                      mail(b"", "Me <me@example.com>", "Urgent note to self"), b")"]

    def logout(self):
        self.log.append(("logout",))


@pytest.fixture
def postbox(monkeypatch):
    FakeInbox.log = []
    monkeypatch.setattr(fv.imaplib, "IMAP4_SSL", FakeInbox)
    server = fv.Connector(None, port=0, mailbox=fv.Mailbox("me@example.com", "app-password", "imap.gmail.com"))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client = httpx.Client(base_url=f"http://127.0.0.1:{server.server_address[1]}", headers={"Origin": SITE}, timeout=20)
    server.client = client
    yield server
    server.shutdown()
    server.server_close()
    client.close()


def test_the_postman_needs_pairing_and_only_reads(postbox):
    assert postbox.client.post("/mail", json={"contacts": []}).status_code == 401
    client = paired(postbox)
    assert client.get("/status").json() == {"mail": "me@example.com", "folder": None}
    reply = client.post("/mail", json={"contacts": ["Priya@clinic.example", 7, "not-an-address"]})
    assert reply.status_code == 200, reply.text
    found = reply.json()["messages"]
    by = {m["from"]: m for m in found}
    assert set(by) == {"Priya", "Accounts", "Old Friend"}  # the newsletter and your own note are left out
    assert by["Priya"]["why"] == ["from someone in your clients, investors or testers"] and not by["Priya"]["unread"]
    assert by["Accounts"]["why"] == ["the subject mentions invoice"] and by["Accounts"]["unread"]
    assert by["Old Friend"]["why"] == ["you starred it"] and by["Old Friend"]["subject"] == "Hello \U0001F680"
    assert by["Priya"]["link"].startswith("https://mail.google.com/mail/u/0/#search/rfc822msgid%3A")
    assert ("select", "INBOX", True) in FakeInbox.log  # read only
    fetched = next(a for kind, command, a in (x for x in FakeInbox.log if x[0] == "uid") if command == "fetch")
    assert "BODY.PEEK[HEADER.FIELDS" in fetched[1] and "BODY[]" not in fetched[1] and "TEXT" not in fetched[1]
    assert not any(x[0] == "uid" and x[1] in ("store", "copy", "expunge", "move") for x in FakeInbox.log)
    assert "app-password" not in reply.text and client.get("/tree").status_code == 409  # no folder was given


def test_a_wrong_mail_password_is_explained(postbox):
    postbox.mailbox._password = "wrong"
    reply = paired(postbox).post("/mail", json={"contacts": []})
    assert reply.status_code == 502 and "app password" in reply.json()["detail"]


def test_only_the_pages_that_need_it_may_reach_this_computer():
    from app import auth
    source = pathlib.Path(auth.__file__).read_text(encoding="utf-8")
    assert 'if path in ("/ide", "/crew", "/farm", "/today", "/"):' in source


def test_search_finds_lines_but_never_looks_in_secrets(shop):
    client = paired(shop)
    assert client.get("/search", params={"q": "o"}).status_code == 400
    hits = client.get("/search", params={"q": "X = 1"}).json()["hits"]
    assert hits == [{"path": "src/util.py", "line": 1, "text": "x = 1"}]
    assert client.get("/search", params={"q": "SECRET"}).json()["hits"] == []  # .env is never read
    assert client.get("/search", params={"q": "[core]"}).json()["hits"] == []


def test_rewriting_a_file_with_the_same_words_is_not_a_warning(shop):
    client = paired(shop)
    client.post("/run", json={"engine": "claude", "prompt": "EDIT", "mode": "edit"})
    finished(client)
    client.post("/keep", json={})
    time.sleep(0.05)
    since = shop.workshop.count
    (shop.project / "old.txt").write_text("keep me\n")  # so the stand-in can remove it again
    client.post("/run", json={"engine": "claude", "prompt": "EDIT", "mode": "edit"})   # rewrites identical contents
    finished(client)
    errors = [e["text"] for e in client.get(f"/events?since={since}").json()["events"] if e["kind"] == "error"]
    assert not errors, errors


# ---------------------------------------------------------------- the Crew Floor: several agents at once
def until(client, ready):
    for _ in range(200):
        reply = client.get("/events").json()
        if ready(reply):
            return reply
        time.sleep(0.05)
    raise AssertionError("never happened")


def run(client, agent, prompt, mode="look"):
    return client.post("/run", json={"engine": "claude", "agent": agent, "prompt": prompt, "mode": mode})


def going(reply):
    return {a["id"] for a in reply["agents"] if a["running"]}


def test_many_agents_look_at_once_but_only_one_edits_and_each_stops_alone(shop):
    client = paired(shop)
    assert run(client, "scout", "SLOW").status_code == 200
    assert run(client, "builder", "EDIT SLOW", "edit").status_code == 200
    assert run(client, "checker", "SLOW").status_code == 200
    assert going(client.get("/events").json()) == {"scout", "builder", "checker"}
    assert run(client, "scout", "again").status_code == 409          # that one is busy
    assert run(client, "second", "EDIT", "edit").status_code == 409   # one editor at a time
    assert client.post("/run", json={"engine": "claude", "prompt": "hi", "mode": "look"}).status_code == 409  # Workshop
    assert run(client, "fourth", "SLOW").status_code == 200
    assert run(client, "fifth", "SLOW").status_code == 409            # four at most
    assert run(client, "Bad Name!", "x").status_code == 400
    assert client.post("/keep", json={}).status_code == 409           # not while it is still editing
    seen = {}
    for _ in range(100):                                              # the change shows while the agent still works
        seen = {c["path"]: c["status"] for c in client.get("/live").json()["changes"]}
        if "old.txt" in seen:
            break
        time.sleep(0.05)
    assert seen == {"app.py": "changed", "made.txt": "added", "old.txt": "deleted"}
    client.post("/stop", json={"agent": "builder"})
    after = until(client, lambda r: "builder" not in going(r))
    assert going(after) == {"scout", "checker", "fourth"} and after["review"]
    # while the changes wait, another agent may check them, but nothing else may edit them
    assert run(client, "late", "EDIT", "edit").status_code == 409
    client.post("/stop", json={"agent": "fourth"})
    until(client, lambda r: "fourth" not in going(r))
    assert run(client, "checker2", "look at the changes").status_code == 200
    assert client.post("/undo", json={}).status_code == 200
    assert (shop.project / "app.py").read_text() == "print('old')\n"
    client.post("/stop", json={})
    last = finished(client)
    assert not [e for e in last["events"] if e["agent"] != "builder" and e["kind"] == "error"], last["events"]


def test_each_agent_keeps_its_own_conversation(shop):
    client = paired(shop)
    run(client, "scout", "hello")
    finished(client)
    run(client, "hunter", "first time")
    said = [e["text"] for e in finished(client)["events"] if e["agent"] == "hunter" and e["kind"] == "say"]
    assert said == ["done: look new"]                 # not the scout's conversation
    run(client, "scout", "and again")
    said = [e["text"] for e in finished(client)["events"] if e["agent"] == "scout" and e["kind"] == "say"]
    assert said[-1] == "done: look session-abcdef12"


def test_in_a_large_project_files_undo_cannot_cover_are_refused_to_the_editor(shop, monkeypatch):
    monkeypatch.setattr(fv, "MAX_SNAPSHOT", 1000)
    monkeypatch.setattr(fv, "BIG_FILE", 500)
    (shop.project / "video.bin").write_bytes(b"\x00" * 5000)
    asked = []
    fake = shop.project.parent / "fake_agent.py"

    def command(engine, program, mode, session, read_only=()):
        asked.append(list(read_only))
        return [program, str(fake), mode, session or "new"]

    monkeypatch.setattr(fv, "command", command)
    client = paired(shop)
    assert run(client, "builder", "EDIT", "edit").status_code == 200
    reply = finished(client)
    assert asked == [["video.bin"]] and reply["review"]
    assert any("read-only for this run" in e["text"] and "video.bin" in e["text"] for e in reply["events"])
    assert sorted(c["path"] for c in client.get("/changes").json()["changes"]) == ["app.py", "made.txt", "old.txt"]
    client.post("/undo", json={})
    refused = client.post("/run", json={"engine": "codex", "agent": "other", "prompt": "EDIT", "mode": "edit"})
    assert refused.status_code == 400    # Codex has no per-file refusal, so a large project stays look-only for it
    (shop.project / "src" / "more.txt").write_text("y" * 400)
    (shop.project / "src" / "even_more.txt").write_text("z" * 400)
    (shop.project / "src" / "and_more.txt").write_text("w" * 400)
    assert run(client, "builder", "EDIT", "edit").status_code == 400    # still too big without the big file


def test_the_refusal_rules_reach_claude_code_and_edits_are_shown(monkeypatch):
    cmd = fv.command("claude", "claude", "edit", None, ["pitch/video.mp4"])
    denied = cmd[cmd.index("--disallowedTools") + 1]
    assert "Edit(pitch/video.mp4)" in denied and "Write(pitch/video.mp4)" in denied
    assert "Read(pitch/video.mp4)" not in denied
    line = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {
        "file_path": "a.py", "old_string": "x = 1", "new_string": "x = 2"}}]}}
    assert list(fv.read_claude(line)) == [{"kind": "edit", "text": "Edit a.py", "detail": "-x = 1\n+x = 2"}]


def test_the_crew_floor_page_may_reach_the_connector_and_shows_only_plain_text():
    from fastapi.testclient import TestClient

    from app.main import app
    page = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)).get("/crew")
    assert page.status_code == 200 and "http://127.0.0.1:4317" in page.headers["content-security-policy"]
    script = (SOURCE.parent / "crew.js").read_text(encoding="utf-8")
    assert "innerHTML" not in script and "insertAdjacentHTML" not in script and "eval(" not in script


def test_company_roster_reads_the_newest_run_and_orders_working_first(tmp_path):
    old = tmp_path / "wf_old" / "journal.jsonl"
    new = tmp_path / "wf_new" / "journal.jsonl"
    for f in (old, new):
        f.parent.mkdir(parents=True)
    old.write_text(json.dumps({"type": "started", "key": "x", "label": "old-one", "phase": "P"}) + "\n", encoding="utf-8")
    os.utime(old, (1_000_000_000, 1_000_000_000))
    rows = [
        {"type": "started", "key": "a", "label": "ceo:charter", "phase": "Charter"},
        {"type": "result", "key": "a", "result": "Wrote\n charter"},
        {"type": "started", "key": "b", "label": "vp:design", "phase": "Leadership"},
        {"type": "started", "key": "c", "label": "vp:qa", "phase": "Leadership"},
        {"type": "error", "key": "c", "error": "usage limit"},
        "not json",
    ]
    new.write_text("\n".join(r if isinstance(r, str) else json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    out = fv.company_roster(str(tmp_path))
    assert out["run"] == "wf_new"
    assert [a["id"] for a in out["agents"]] == ["vp:design", "vp:qa", "ceo:charter"]   # working, then problems, then finished
    assert out["agents"][0]["running"] is True and out["agents"][1]["result"] == "problem" and out["agents"][2]["result"] == "done"
    assert out["agents"][2]["excerpt"] == "Wrote charter"
    assert all(a["engine"] == "company" for a in out["agents"])


def test_company_roster_is_empty_without_a_folder_and_never_offered_to_remote_devices():
    assert fv.company_roster("") == {"run": None, "agents": []}
    assert fv.company_roster("C:/no/such/folder") == {"run": None, "agents": []}
    assert ("GET", "/company") not in fv.REMOTE_ROUTES
