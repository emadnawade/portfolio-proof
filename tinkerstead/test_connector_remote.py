"""Remote devices (a phone or a headset through a tunnel): what they may do, what they never may, and the locks."""
import sys
import threading
import time

import httpx
import pytest

from tests.test_connector import FAKE, SITE, fv

HOST = "quiet-river-1234.trycloudflare.com"


@pytest.fixture
def remote(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("print('old')\n")
    fake = tmp_path / "fake_agent.py"
    fake.write_text(FAKE)
    monkeypatch.setattr(fv, "find_engine", lambda name: sys.executable)
    monkeypatch.setattr(fv, "command", lambda engine, program, mode, session, *a, **k: [program, str(fake), mode, session or "new"])
    monkeypatch.setattr("builtins.print", lambda *a, **k: None)
    server = fv.Connector(project, port=0, remote=True, full=True)
    server.remote_hosts.add(HOST)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    server.local = httpx.Client(base_url=base, headers={"Origin": SITE}, timeout=20)
    server.far = httpx.Client(base_url=base, headers={"Origin": SITE, "Host": HOST}, timeout=20)
    yield server
    server.workshop.stop()
    server.shutdown()
    server.server_close()
    server.local.close()
    server.far.close()


def far_token(server):
    r = server.far.post("/pair", json={"code": server.remote_secret})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def test_the_eight_letter_code_does_not_work_from_afar_only_the_long_secret_does(remote):
    assert remote.far.post("/pair", json={"code": remote.code}).status_code == 403
    assert len(remote.remote_secret) >= 30 and remote.remote_secret != remote.code
    assert remote.far.post("/pair", json={"code": remote.remote_secret}).status_code == 200


def test_a_remote_device_can_watch_and_start_a_look_or_edit_run(remote):
    head = far_token(remote)
    st = remote.far.get("/status", headers=head).json()
    assert st["remote"]["from_here"] is True and st["remote"]["link"] is None   # the link with its secret is never sent back out
    assert remote.far.post("/run", headers=head, json={"engine": "claude", "mode": "look", "prompt": "hello"}).status_code == 200
    for _ in range(100):
        ev = remote.far.get("/events?since=0", headers=head).json()
        if not ev["running"]:
            break
        time.sleep(0.1)
    assert any(e["kind"] == "you" for e in ev["events"])


@pytest.mark.parametrize("method,path,body", [
    ("get", "/file?path=app.py", None), ("get", "/tree", None), ("get", "/search?q=print", None), ("get", "/tools", None),
    ("put", "/file", {"path": "app.py", "content": "x", "hash": "h"}), ("post", "/mail", {"contacts": []}),
    ("get", "/preview/anything/", None), ("get", "/approve", None), ("post", "/approve/decide", {"id": "1", "allow": True})])
def test_a_remote_device_cannot_read_write_search_mail_preview_or_approve(remote, method, path, body):
    head = far_token(remote)
    r = getattr(remote.far, method)(path, headers=head, **({"json": body} if body is not None else {}))
    assert r.status_code in (403, 404), (path, r.status_code)


def test_a_remote_device_cannot_use_full_access_even_when_the_connector_has_it(remote):
    head = far_token(remote)
    r = remote.far.post("/run", headers=head, json={"engine": "claude", "mode": "full", "prompt": "run something"})
    assert r.status_code == 403
    # the same request from this computer is allowed
    local = remote.local.post("/pair", json={"code": remote.code}).json()["token"]
    ok = remote.local.post("/run", headers={"Authorization": "Bearer " + local}, json={"engine": "claude", "mode": "full", "prompt": "hi"})
    assert ok.status_code == 200


def test_tokens_do_not_cross_between_this_computer_and_remote(remote):
    far = far_token(remote)
    near = {"Authorization": "Bearer " + remote.local.post("/pair", json={"code": remote.code}).json()["token"]}
    assert remote.local.get("/status", headers=far).status_code == 401    # a remote token means nothing at this computer's own door
    assert remote.far.get("/status", headers=near).status_code == 401     # and the local one means nothing through the tunnel
    assert "link" in remote.local.get("/status", headers=near).json()["remote"]


def test_wrong_secrets_lock_remote_pairing_for_a_while_and_an_unknown_name_gets_nothing(remote):
    for _ in range(fv.MAX_REMOTE_TRIES):
        assert remote.far.post("/pair", json={"code": "wrong"}).status_code == 403
    assert remote.far.post("/pair", json={"code": remote.remote_secret}).status_code == 429   # locked, even with the right key
    remote.remote_locked = 0
    assert remote.far.post("/pair", json={"code": remote.remote_secret}).status_code == 200
    stranger = httpx.Client(base_url=str(remote.far.base_url), headers={"Origin": SITE, "Host": "evil.example.com"})
    assert stranger.post("/pair", json={"code": remote.remote_secret}).status_code == 403
    stranger.close()


def test_a_remote_token_runs_out(remote):
    head = far_token(remote)
    remote.remote_until = time.time() - 1
    assert remote.far.get("/status", headers=head).status_code == 401


def test_remote_is_off_unless_asked_for(tmp_path):
    server = fv.Connector(tmp_path, port=0)
    try:
        assert server.remote_secret is None and server.remote_link() is None
        with pytest.raises(fv.Refused):
            server.pair_remote("anything")
    finally:
        server.server_close()


def test_the_link_keeps_its_secret_after_the_hash_so_no_server_sees_it(remote):
    link = remote.remote_link()
    assert link.startswith(f"https://{HOST}/office#remote={HOST}&key=") and remote.remote_secret in link.split("#", 1)[1]
    assert remote.remote_secret not in link.split("#", 1)[0]


# ---- the connector serves the Office page itself, so one tunnel link opens everything ------------------------------

def test_the_connector_serves_the_office_page_and_only_its_own_files(remote):
    for path, kind in (("/office", "text/html"), ("/static/office.js", "javascript"), ("/static/office3d.js", "javascript"), ("/static/theme.js", "javascript"), ("/static/logo.svg", "svg")):
        for client in (remote.local, remote.far):
            r = client.get(path)
            assert r.status_code == 200 and kind in r.headers["content-type"], (path, r.status_code)
    page = remote.far.get("/office")
    assert "script-src 'self'" in page.headers["content-security-policy"] and "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert "camera=(self)" in page.headers["permissions-policy"]
    # nothing else, and no way out of the allow-list
    for path in ("/static/fv_connect.py", "/static/../fv_connect.py", "/static/%2e%2e/fv_connect.py", "/static/island.js", "/office/", "/web/office.html"):
        assert remote.far.get(path).status_code in (401, 403, 404), path


def test_the_office_page_served_from_the_tunnel_may_call_its_own_connector(remote):
    # a page served from the tunnel host sends that host as its Origin; another website's origin is still refused
    r = remote.far.post("/pair", json={"code": remote.remote_secret}, headers={"Origin": f"https://{HOST}"})
    assert r.status_code == 200
    r = remote.far.post("/pair", json={"code": remote.remote_secret}, headers={"Origin": "https://evil.example.com"})
    assert r.status_code == 403
    r = remote.local.post("/pair", json={"code": remote.code}, headers={"Origin": f"http://127.0.0.1:{remote.server_address[1]}"})
    assert r.status_code == 200


def test_remote_access_can_be_switched_on_and_off_only_from_this_computer(remote, monkeypatch):
    head_far = far_token(remote)
    for route in ("/remote/on", "/remote/off"):
        assert remote.far.post(route, headers=head_far, json={}).status_code in (403, 404)       # never from afar
    token = remote.local.post("/pair", json={"code": remote.code}).json()["token"]
    head = {"Authorization": "Bearer " + token}
    monkeypatch.setattr(fv, "find_engine", lambda name: sys.executable)
    monkeypatch.setattr(fv, "find_cloudflared", lambda: None)
    r = remote.local.post("/remote/on", headers=head, json={})
    assert r.status_code == 409 and "cloudflared" in r.json()["detail"]                         # says what is missing, starts nothing
    remote.remote_secret = "x" * 32
    assert remote.local.post("/remote/off", headers=head, json={}).status_code == 200
    assert remote.remote_secret is None and not remote.remote_hosts and remote.remote_token is None
    # the old remote token no longer works
    assert remote.far.get("/status", headers=head_far).status_code in (401, 403, 404)


def test_the_remote_link_opens_the_office_from_the_tunnel_itself(remote):
    link = remote.remote_link()
    assert link.startswith(f"https://{HOST}/office#remote={HOST}&key=")


# ---- agents' energy (tokens and the account's limits) and 3D models --------------------------------------------------

def test_claude_usage_and_limits_are_read_exactly_as_reported_and_never_guessed():
    limits = fv.limits_from({"status": "allowed", "unifiedWindows": {"five_hour": {"utilization": 0.56, "resetsAt": 1796902200, "status": "allowed"},
                                                                      "seven_day": {"utilization": 0.49, "resetsAt": 1797303600, "status": "allowed"}}})
    assert limits["five_hour"]["used"] == 0.56 and limits["seven_day"]["resets"] == 1797303600
    assert fv.limits_from({"unifiedWindows": {"five_hour": {"utilization": 7}}})["five_hour"]["used"] == 1.0   # clamped, not trusted
    assert fv.limits_from({"unifiedWindows": {"five_hour": {"resetsAt": 5}}})["five_hour"]["used"] is None      # not reported stays not reported
    assert fv.limits_from("nonsense") is None and fv.limits_from({}) is None
    out = list(fv.read_claude({"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {"five_hour": {"utilization": 0.1, "resetsAt": 9}}}}))
    assert out == [{"limits": {"five_hour": {"used": 0.1, "resets": 9, "status": ""}}}]
    msg = {"type": "assistant", "message": {"id": "m1", "model": "claude-x", "content": [{"type": "text", "text": "hi"}],
                                             "usage": {"input_tokens": 2, "output_tokens": 4, "cache_read_input_tokens": 10, "cache_creation_input_tokens": 100}}}
    events = list(fv.read_claude(msg))
    assert events[0] == {"usage": {"id": "m1", "model": "claude-x", "in": 2, "out": 4, "cache_read": 10, "cache_write": 100}}


def test_a_run_adds_each_message_once_and_remembers_the_context_window():
    run = fv.Run("main", "claude", "look", None, None, 0, False)
    use = {"id": "m1", "model": "claude-x", "in": 2, "out": 4, "cache_read": 10, "cache_write": 100}
    run.add_usage(use); run.add_usage(use)                       # the same message arrives once per block
    run.add_usage({**use, "id": "m2", "out": 6, "cache_read": 112, "cache_write": 0})
    view = run.usage_view()
    assert (view["in"], view["out"], view["context"]) == (4, 10, 114)
    run.add_usage({"final": True, "cost": 0.5, "window": 1_000_000, "model": "claude-x"})
    assert run.usage_view()["window"] == 1_000_000 and run.usage_view()["cost"] == 0.5
    assert fv.KNOWN_WINDOWS["claude-x"] == 1_000_000


def test_3d_models_are_listed_and_served_to_a_remote_device_but_nothing_else_is(remote):
    project = remote.workshop.folder.root
    (project / "models").mkdir()
    (project / "models" / "bot.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    (project / "notes.txt").write_text("secret plans")
    (project / "huge.glb").write_bytes(b"\0" * (fv.MAX_MODEL + 1))
    head = far_token(remote)
    listing = remote.far.get("/models", headers=head).json()["models"]
    assert [m["path"] for m in listing] == ["models/bot.obj"]         # no text files, nothing over the size limit
    got = remote.far.get("/model?path=models/bot.obj", headers=head)
    assert got.status_code == 200 and got.content.startswith(b"v 0 0 0")
    for bad in ("notes.txt", "app.py", "../outside.glb", "huge.glb", "models/missing.glb", "C:/Windows/win.ini"):
        assert remote.far.get("/model", params={"path": bad}, headers=head).status_code in (400, 403, 404, 413), bad
    assert remote.far.get("/model?path=models/bot.obj").status_code == 401   # no token, no model


def test_energy_is_in_the_status_and_events_the_page_reads(remote):
    head = far_token(remote)
    remote.workshop.limits = {"five_hour": {"used": 0.4, "resets": 1, "status": "allowed"}, "at": 1}
    assert remote.far.get("/status", headers=head).json()["limits"]["five_hour"]["used"] == 0.4
    ev = remote.far.get("/events?since=0", headers=head).json()
    assert ev["limits"]["five_hour"]["used"] == 0.4 and "agents" in ev

def test_the_finger_tracker_files_are_served_small_and_in_pieces(remote):
    import gzip
    from pathlib import Path
    import httpx

    def get(path, **kw):   # this Windows PC now and then cuts a loopback connection mid-download; the same call is simply asked again
        for attempt in range(4):
            try:
                return remote.far.get(path, **kw)
            except httpx.ReadError:
                if attempt == 3:
                    raise
    web = Path(__file__).resolve().parent.parent / "web" / "hands"
    # the model comes in pieces, so one stalled piece costs a piece, not the whole file
    r = get("/static/hands/hand_landmarker.task", headers={"Range": "bytes=0-1023"})
    assert r.status_code == 206 and len(r.content) == 1024
    total = (web / "hand_landmarker.task").stat().st_size
    assert r.headers["content-range"] == f"bytes 0-1023/{total}"
    last = get("/static/hands/hand_landmarker.task", headers={"Range": f"bytes={total - 10}-{total + 99999}"})
    assert last.status_code == 206 and len(last.content) == 10
    assert get("/static/hands/hand_landmarker.task", headers={"Range": f"bytes={total + 5}-"}).status_code == 416
    # the code is sent zipped when the browser accepts it (11 MB becomes about a third)
    w = get("/static/hands/vision_wasm_internal.wasm", headers={"Accept-Encoding": "gzip"})
    assert w.status_code == 200 and w.headers["content-type"] == "application/wasm" and w.headers.get("content-encoding") == "gzip"
    assert len(w.content) == (web / "vision_wasm_internal.wasm").stat().st_size
    assert get("/static/hands.js").status_code == 200 and get("/static/hands/vision_bundle.js").status_code == 200
    # the page may run the tracker's wasm, and nothing else new
    csp = get("/office").headers["content-security-policy"]
    assert "'wasm-unsafe-eval'" in csp and "script-src 'self' 'wasm-unsafe-eval'" in csp and "unsafe-eval'" not in csp.replace("'wasm-unsafe-eval'", "")
    # only the listed files, never a guess at others in that folder
    for name in ("../fv_connect.py", "hand_landmarker.task.bak", "secret.txt", ""):
        assert get("/static/hands/" + name).status_code in (401, 403, 404), name
