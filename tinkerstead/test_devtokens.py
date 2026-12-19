"""Developer tokens and the MCP server: only the right person, only while allowed, only what was promised."""
import json
import time

from app import db, mcp_http
from tests.test_launch import PASSWORD, client, hosted_like, linked  # noqa: F401  (hosted_like is a fixture)


def make(c, scope="write", name="laptop"):
    r = c.post("/api/tokens", json={"name": name, "scope": scope, "days": 30, "password": PASSWORD})
    assert r.status_code == 201, r.text
    return r.json()["token"]


def rpc(token, method, params=None, msg_id=1, headers=None):
    body = {"jsonrpc": "2.0", "method": method, **({"params": params} if params is not None else {})}
    if msg_id is not None:
        body["id"] = msg_id
    h = {"Authorization": f"Bearer {token}", **(headers or {})}
    return client().post("/api/mcp", json=body, headers=h)


def call(token, name, args=None):
    r = rpc(token, "tools/call", {"name": name, "arguments": args or {}})
    assert r.status_code == 200, r.text
    result = r.json()["result"]
    return result["isError"], result["content"][0]["text"]


def test_a_token_needs_the_password_is_shown_once_and_can_be_revoked():
    a, b = client("a@example.com"), client("b@example.com")
    assert a.post("/api/tokens", json={"name": "x", "scope": "read", "days": 30, "password": "wrong-password-here"}).status_code == 403
    assert a.post("/api/tokens", json={"name": "x", "scope": "admin", "days": 30, "password": PASSWORD}).status_code == 422
    token = make(a)
    assert token.startswith("fvt_")
    listed = a.get("/api/tokens").json()["tokens"]
    assert token not in json.dumps(listed) and listed[0]["scope"] == "write"
    with db.connect() as c:
        assert c.one("SELECT token_hash FROM api_tokens")[0] != token
    assert rpc(token, "ping").status_code == 200
    assert b.delete(f"/api/tokens/{listed[0]['id']}").status_code == 404  # not theirs
    assert a.delete(f"/api/tokens/{listed[0]['id']}").status_code == 200
    r = rpc(token, "ping")
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"


def test_no_token_expired_suspended_or_cross_site_gets_nothing():
    a = client("a@example.com")
    token = make(a)
    assert client().post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 401
    assert rpc("fvt_made-up", "ping").status_code == 401
    assert rpc(token, "ping", headers={"Origin": "https://elsewhere.example"}).status_code == 403
    assert client().get("/api/mcp").status_code == 405
    with db.connect() as c:
        c.execute("UPDATE api_tokens SET expires = ?", (int(time.time()) - 1,))
    assert rpc(token, "ping").status_code == 401
    fresh = make(a, name="second")
    with db.connect() as c:
        uid = c.one("SELECT id FROM users")[0]
        c.execute("INSERT INTO suspended (user_id, created) VALUES (?, 1)", (uid,))
    assert rpc(fresh, "ping").status_code == 401


def test_read_tokens_cannot_write_and_no_one_reaches_another_account():
    a, b = client("a@example.com"), client("b@example.com")
    a.post("/api/ws/tasks", json={"title": "A's secret task"})
    b.post("/api/ws/tasks", json={"title": "B's own task"})
    reader, writer = make(a, "read"), make(b)
    failed, text = call(reader, "add_task", {"title": "nope"})
    assert failed and "only read" in text
    failed, text = call(reader, "write_lantern", {"text": "nope"})
    assert failed and a.get("/api/lantern").json()["text"] == ""
    failed, text = call(writer, "list_tasks", {})
    assert not failed and "B's own task" in text and "A's secret" not in text
    r = rpc(writer, "tools/call", {"name": "list_tasks", "arguments": {}, "user_id": "u_whoever"})
    assert "A's secret" not in r.text
    failed, text = call(writer, "add_task", {"title": "Ship the fix", "due": "2027-01-05", "priority": "high"})
    assert not failed and any(t["title"] == "Ship the fix" for t in b.get("/api/ws/tasks").json())
    assert not any(t["title"] == "Ship the fix" for t in a.get("/api/ws/tasks").json())
    assert call(writer, "add_task", {"title": ""})[0] is True
    assert call(writer, "add_task", {"title": "x", "due": "soon"})[0] is True
    failed, text = call(writer, "write_lantern", {"text": "finish the pricing page"})
    assert not failed and b.get("/api/lantern").json() == {**b.get("/api/lantern").json(), "text": "finish the pricing page", "by": "agent"}
    assert "finish the pricing page" in call(writer, "read_lantern")[1]
    assert call(writer, "delete_everything")[0] is True


def test_nothing_about_clients_money_or_testers_ever_comes_back():
    a = client("a@example.com")
    a.post("/api/ws/clients", json={"name": "Zebra Client", "email": "zebra@example.com", "next_action": "zebra step"})
    a.put("/api/money/profile", json={"name": "Seller", "upi": "zebra@bank"})
    a.post("/api/money/invoices", json={"client_name": "Zebra Invoice", "items": [{"desc": "x", "rate": "5"}],
                                        "issued": "2026-01-01", "due": "2026-01-02"})
    bet_id, share = linked(a)
    client().post(f"/api/t/{share}", json={"relationship": "stranger", "did_it": True, "quote": "zebra words", "accepts": True,
                                           "contact": "zebra-tester@example.com", "consent": True})
    token = make(a)
    everything = "".join(call(token, t["name"])[1] for t in mcp_http.TOOLS if not t["inputSchema"]["required"])
    everything += rpc(token, "tools/list").text
    assert "zebra" not in everything.lower()
    tests = json.loads(call(token, "test_results")[1])["tests"]
    assert tests[0]["yes_needed"] >= 1 and "state" in tests[0]


def test_the_older_and_newer_handshakes():
    token = make(client("a@example.com"))
    start = rpc(token, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
    assert start.json()["result"]["protocolVersion"] == "2025-06-18" and start.json()["result"]["capabilities"] == {"tools": {}}
    assert rpc(token, "notifications/initialized", msg_id=None).status_code == 202
    names = [t["name"] for t in rpc(token, "tools/list").json()["result"]["tools"]]
    assert names == ["list_tasks", "add_task", "test_results", "read_lantern", "write_lantern"]
    assert rpc(token, "resources/list").json()["error"]["code"] == -32601

    meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}
    head = {"MCP-Protocol-Version": "2026-07-28"}
    found = rpc(token, "server/discover", {"_meta": meta}, headers={**head, "Mcp-Method": "server/discover"}).json()["result"]
    assert "2026-07-28" in found["supportedVersions"] and found["resultType"] == "complete"
    listed = rpc(token, "tools/list", {"_meta": meta}, headers={**head, "Mcp-Method": "tools/list"}).json()["result"]
    assert listed["cacheScope"] == "private" and listed["ttlMs"] > 0
    wrong = rpc(token, "tools/call", {"name": "list_tasks", "arguments": {}, "_meta": meta},
                headers={**head, "Mcp-Method": "tools/call", "Mcp-Name": "add_task"})
    assert wrong.status_code == 400 and wrong.json()["error"]["code"] == -32020
    bare = rpc(token, "tools/list", {}, headers={**head, "Mcp-Method": "tools/list"})
    assert bare.status_code == 400 and bare.json()["error"]["code"] == -32602
    unknown = rpc(token, "nothing/here", {"_meta": meta}, headers={**head, "Mcp-Method": "nothing/here"})
    assert unknown.status_code == 404
    old = rpc(token, "ping", headers={"MCP-Protocol-Version": "1999-01-01"})
    assert old.status_code == 400 and old.json()["error"]["code"] == -32022
    assert client().post("/api/mcp", content=b"not json", headers={"Authorization": f"Bearer {token}"}).status_code == 400


def test_limits_password_change_and_deletion(monkeypatch):
    monkeypatch.setattr(mcp_http, "PER_MINUTE", 2)
    fixed = float(int(time.time()) // 60 * 60 + 5)
    monkeypatch.setattr(time, "time", lambda: fixed)
    a = client("a@example.com")
    token = make(a)
    assert [rpc(token, "ping").status_code for _ in range(3)] == [200, 200, 429]
    exported = a.get("/api/auth/export").json()
    assert exported["developer_tokens"][0]["name"] == "laptop" and token not in json.dumps(exported)
    a.post("/api/auth/change-password", json={"password": PASSWORD, "new_password": PASSWORD + "-new"})
    assert rpc(token, "ping").status_code in (401, 429)
    with db.connect() as c:
        assert c.one("SELECT COUNT(*) FROM api_tokens")[0] == 0
    b = client("b@example.com")
    make(b)
    assert b.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 200
    with db.connect() as c:
        assert c.one("SELECT COUNT(*) FROM api_tokens")[0] == 0
    assert client().get("/developers").status_code == 200
