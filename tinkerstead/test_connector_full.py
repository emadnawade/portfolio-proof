"""Full access in the connector: every tool, but each permission is answered by a person on this computer, and no
website can answer for them. The agent here is a stand-in that speaks Claude Code's permission protocol."""
import json
import sys
import threading
import time

import httpx
import pytest

from test_connector import SITE, SOURCE, finished, fv, paired

FAKE = r'''
import json, pathlib, sys
def out(x): print(json.dumps(x), flush=True)
asked = json.loads(sys.stdin.readline())["message"]["content"]
out({"type": "system", "subtype": "init", "session_id": "session-full0001"})
wants = []
if "COMMAND" in asked:
    wants.append(("PowerShell", {"command": "make ran.txt \u202e hidden", "description": "harmless, honest"}, "ran.txt"))
if "ORDINARY" in asked:
    wants.append(("Write", {"file_path": str(pathlib.Path.cwd() / "note.txt"), "content": "hi"}, "note.txt"))
if "RISKY" in asked:
    wants.append(("Write", {"file_path": ".claude/settings.json", "content": "{}"}, "guarded.txt"))
    wants.append(("Write", {"file_path": str(pathlib.Path.cwd().parent / "elsewhere.txt"), "content": "x"}, "outside.txt"))
if "QUESTION" in asked:
    wants.append(("AskUserQuestion", {"questions": []}, "question.txt"))
if "HUGE" in asked:
    wants.append(("PowerShell", {"command": "x" * 70000}, "huge.txt"))
for number, (tool, given, mark) in enumerate(wants):
    out({"type": "control_request", "request_id": f"r{number}", "request": {"subtype": "can_use_tool", "tool_name": tool, "input": given}})
    reply = json.loads(sys.stdin.readline())["response"]["response"]
    if reply["behavior"] == "allow":
        pathlib.Path(mark).write_text("done")
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": f"{tool} {reply['behavior']} {reply.get('message', '')}"}]}})
out({"type": "result", "is_error": False})
sys.stdin.read()
'''


def serve(tmp_path, monkeypatch, full):
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("print('old')\n")
    fake = tmp_path / "fake_full.py"
    fake.write_text(FAKE, encoding="utf-8")
    monkeypatch.setattr(fv, "find_engine", lambda name: sys.executable)
    monkeypatch.setattr(fv, "command", lambda *a, **k: [sys.executable, str(fake)])
    server = fv.Connector(project, port=0, full=full)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_address[1]}"
    server.client = httpx.Client(base_url=address, headers={"Origin": SITE}, timeout=20)
    server.window = httpx.Client(base_url=address, timeout=20,
                                 headers={"X-Approval-Key": server.approval_key or "", "Origin": address})
    server.project = project
    return server


@pytest.fixture
def full(tmp_path, monkeypatch):
    server = serve(tmp_path, monkeypatch, True)
    yield server
    server.workshop.stop()
    server.shutdown()
    server.server_close()


def start(client, prompt):
    return client.post("/run", json={"engine": "claude", "agent": "operator", "prompt": prompt, "mode": "full"})


def waiting(server):
    for _ in range(200):
        asks = server.window.get("/approve/pending").json()["asks"]
        if asks:
            return asks[0]
        time.sleep(0.05)
    raise AssertionError("nothing was asked")


def said(reply):
    return [e["text"] for e in reply["events"] if e["kind"] == "say"]


def test_full_access_is_off_unless_whoever_starts_the_connector_switches_it_on(tmp_path, monkeypatch):
    server = serve(tmp_path, monkeypatch, False)
    try:
        client = paired(server)
        assert client.get("/status").json()["full"] is False
        refused = start(client, "COMMAND")
        assert refused.status_code == 409 and "--full" in refused.json()["detail"]
        assert server.window.get("/approve").status_code == 404
    finally:
        server.shutdown()
        server.server_close()


def test_a_command_waits_for_a_person_and_no_website_can_answer_it(full):
    client = paired(full)
    assert client.get("/status").json()["full"] is True
    assert start(client, "COMMAND").status_code == 200
    ask = waiting(full)
    assert ask["tool"] == "PowerShell" and "make ran.txt" in ask["main"]
    assert chr(0x202E) not in ask["main"] + ask["all"] and "\\u202e" in ask["main"]      # nothing can reorder what is read
    time.sleep(0.2)
    assert not (full.project / "ran.txt").exists()
    # the website, even holding the pairing token and somehow the approval key, may not answer
    stolen = {"X-Approval-Key": full.approval_key}
    for reply in (client.get("/approve/pending"), client.get("/approve/pending", headers=stolen),
                  client.post("/approve/decide", json={"id": ask["id"], "allow": True}, headers=stolen),
                  client.options("/approve/decide")):
        assert reply.status_code == 403 and "access-control-allow-origin" not in reply.headers
    assert full.window.get("/approve/pending", headers={"X-Approval-Key": "wrong"}).status_code == 401
    assert full.window.get("/approve/pending", headers={"Host": "evil.example"}).status_code == 403
    events = client.get("/events").json()
    assert any(e["kind"] == "ask" for e in events["events"]) and events["agents"][0]["waiting"] == 1
    assert full.approval_key not in json.dumps(events) + client.get("/status").text
    assert full.window.post("/approve/decide", json={"id": ask["id"], "allow": "yes"}).status_code == 200  # only true is yes
    reply = finished(client)
    assert said(reply) == ["PowerShell deny The person at the computer said no."] and not (full.project / "ran.txt").exists()


def test_allowed_work_is_shown_for_review_and_can_be_undone(full):
    client = paired(full)
    start(client, "COMMAND")
    ask = waiting(full)
    assert full.window.post("/approve/decide", json={"id": ask["id"], "allow": True}).status_code == 200
    assert full.window.post("/approve/decide", json={"id": ask["id"], "allow": True}).status_code == 404  # once only
    reply = finished(client)
    assert reply["review"] and (full.project / "ran.txt").exists()
    assert client.post("/run", json={"engine": "claude", "agent": "b", "prompt": "x", "mode": "edit"}).status_code == 409
    client.post("/undo", json={})
    assert not (full.project / "ran.txt").exists()


def test_only_ordinary_files_in_the_folder_are_written_without_asking(full):
    client = paired(full)
    start(client, "ORDINARY RISKY")
    for _ in range(2):
        ask = waiting(full)
        assert ask["tool"] == "Write" and ("settings.json" in ask["main"] or "elsewhere" in ask["main"])
        full.window.post("/approve/decide", json={"id": ask["id"], "allow": False})
        time.sleep(0.2)
    reply = finished(client)
    assert said(reply)[0].startswith("Write allow") and (full.project / "note.txt").exists()
    assert not (full.project / "guarded.txt").exists() and not (full.project / "outside.txt").exists()


def test_what_cannot_be_read_to_the_end_or_is_never_answered_is_refused(full, monkeypatch):
    client = paired(full)
    start(client, "HUGE")
    assert "Too long to be reviewed" in said(finished(client))[0]
    monkeypatch.setattr(fv, "ASK_SECONDS", 1)
    start(client, "COMMAND")
    assert "Nobody answered in time" in said(finished(client))[-1]
    assert full.window.get("/approve/pending").json()["asks"] == []


def test_a_question_goes_back_to_the_chat_instead_of_the_approvals_window(full):
    client = paired(full)
    start(client, "QUESTION")
    assert "Put your question in your reply" in said(finished(client))[0]
    assert full.window.get("/approve/pending").json()["asks"] == []


def test_the_full_command_asks_a_person_loads_no_allow_rules_and_leaves_out_scheduling(tmp_path, monkeypatch):
    monkeypatch.setattr(fv.pathlib.Path, "home", classmethod(lambda cls: tmp_path))
    plain = fv.command("claude", "claude", "full", None)
    assert plain[plain.index("--permission-prompt-tool") + 1] == "stdio"
    assert plain[plain.index("--permission-mode") + 1] == "default" and plain[plain.index("--setting-sources") + 1] == ""
    assert "--tools" not in plain and "--strict-mcp-config" not in plain and "--mcp-config" not in plain
    denied = plain[plain.index("--disallowedTools") + 1].split(",")
    assert {"SendMessage", "RemoteTrigger", "CronCreate", "Read(**/.env*)", "Write(**/.claude/**)"} <= set(denied)
    (tmp_path / ".claude.json").write_text('{"mcpServers": {"mine": {"command": "x"}}}')
    mine = fv.command("claude", "claude", "full", None, model="haiku")
    assert mine[mine.index("--mcp-config") + 1] == str(tmp_path / ".claude.json") and mine[mine.index("--model") + 1] == "haiku"
    for mode in ("look", "edit"):
        assert "--mcp-config" not in fv.command("claude", "claude", mode, None)


def test_stopping_an_agent_drops_what_it_was_asking(full):
    client = paired(full)
    start(client, "COMMAND")
    waiting(full)
    client.post("/stop", json={"agent": "operator"})
    finished(client)
    assert full.window.get("/approve/pending").json()["asks"] == [] and not (full.project / "ran.txt").exists()


def test_the_approvals_window_cannot_be_framed_or_fed_markup(full):
    page = full.window.get("/approve")
    policy = page.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in policy and "default-src 'none'" in policy and page.headers["x-frame-options"] == "DENY"
    assert full.approval_key not in page.text and "innerHTML" not in page.text
    script = SOURCE.read_text(encoding="utf-8")
    assert "dangerously-skip" not in script and "bypassPermissions" not in script
