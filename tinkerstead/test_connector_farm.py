"""What the connector tells the Agent Farm (1.5): what a command printed, which tool servers there are, and
whether you kept or undid a run. Names only, never your settings."""
import json
import sys
import threading

import pytest

from test_connector import finished, fv, paired
from test_connector_full import serve

FAKE = r'''
import json, pathlib, sys
def out(x): print(json.dumps(x), flush=True)
asked = sys.stdin.readline()
out({"type": "system", "subtype": "init", "session_id": "session-farm0001",
     "mcp_servers": [{"name": "wapsi", "status": "connected"}, {"name": "broken", "status": "failed"}, "junk", {}]})
out({"type": "assistant", "message": {"content": [
    {"type": "tool_use", "id": "c1", "name": "Bash", "input": {"command": "npm test"}},
    {"type": "tool_use", "id": "r1", "name": "Read", "input": {"file_path": "app.py"}}]}})
out({"type": "user", "message": {"content": [
    {"type": "tool_result", "tool_use_id": "c1", "content": [{"type": "text", "text": "12 passed\n" + "y" * 9000}]},
    {"type": "tool_result", "tool_use_id": "r1", "content": "FILE CONTENTS"}]}})
if "EDIT" in asked:
    pathlib.Path("app.py").write_text("print('new')\n")
out({"type": "result", "is_error": False, "num_turns": 2})
'''


@pytest.fixture
def farm(tmp_path, monkeypatch):
    server = serve(tmp_path, monkeypatch, False)
    fake = tmp_path / "fake_farm.py"
    fake.write_text(FAKE, encoding="utf-8")
    monkeypatch.setattr(fv, "command", lambda *a, **k: [sys.executable, str(fake)])
    home = tmp_path / "home"
    home.mkdir()
    (home / ".claude.json").write_text(json.dumps({"mcpServers": {
        "wapsi": {"command": "node", "env": {"TOKEN": "do-not-show"}}}, "oauthAccount": {"email": "a@b.c"}}))
    monkeypatch.setattr(fv.pathlib.Path, "home", classmethod(lambda cls: home))
    yield server
    server.workshop.stop()
    server.shutdown()
    server.server_close()


def run(client, prompt, mode="look"):
    assert client.post("/run", json={"engine": "claude", "agent": "scout", "prompt": prompt, "mode": mode}).status_code == 200
    return finished(client)


def test_what_a_command_printed_is_shown_cut_to_size_and_file_reads_are_not(farm):
    client = paired(farm)
    events = run(client, "look")["events"]
    printed = [e for e in events if e["kind"] == "output"]
    assert len(printed) == 1 and printed[0]["text"].startswith("12 passed") and printed[0]["agent"] == "scout"
    assert len(printed[0]["detail"]) <= fv.MAX_DETAIL + 20 and printed[0]["detail"].endswith("(cut)")
    assert "FILE CONTENTS" not in json.dumps(events)


def test_tool_servers_are_listed_by_name_only_and_your_added_ones_only_with_full_access(farm):
    client = paired(farm)
    assert client.get("/tools").json() == {"added": [], "seen": []}
    run(client, "look")
    reply = client.get("/tools")
    assert reply.json() == {"added": [], "seen": [{"name": "broken", "status": "failed"}, {"name": "wapsi", "status": "connected"}]}
    farm.workshop.full = True
    reply = client.get("/tools")
    assert reply.json()["added"] == ["wapsi"] and "do-not-show" not in reply.text and "a@b.c" not in reply.text
    assert client.get("/tools", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_keeping_and_undoing_are_recorded_against_the_agent_that_edited(farm):
    client = paired(farm)
    assert run(client, "EDIT", "edit")["review"]
    client.post("/undo", json={})
    assert (farm.project / "app.py").read_text() == "print('old')\n"
    run(client, "EDIT", "edit")
    client.post("/keep", json={})
    client.post("/keep", json={})   # nothing left to keep: nothing more is recorded
    said = [(e["kind"], e["agent"]) for e in client.get("/events").json()["events"] if e["kind"] in ("kept", "undone")]
    assert said == [("undone", "scout"), ("kept", "scout")]


def test_codex_command_output_is_read_too():
    found = list(fv.read_codex({"type": "item.completed", "item": {"type": "command_execution", "command": "dir", "exit_code": 0,
                                                                    "aggregated_output": "a.txt\n"}}))
    assert [f["kind"] for f in found] == ["run", "output"] and found[1]["detail"] == "a.txt"
