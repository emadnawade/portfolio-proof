"""Medyra board: parsing a Workflow journal into cards, phases and game stats. Read-only, local only."""

import json
import os

from fastapi.testclient import TestClient

from app import medyra_board as mb
from app.main import app

client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))


def _write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def test_read_run_counts_states_phases_and_xp(tmp_path):
    j = tmp_path / "wf_a" / "journal.jsonl"
    _write(j, [
        {"type": "launched"},
        {"type": "started", "key": "k1", "agentId": "a1", "label": "ceo:charter", "phase": "Charter"},
        {"type": "result", "key": "k1", "agentId": "a1", "result": "Wrote charter.md\n\nKey decisions: many"},
        {"type": "started", "key": "k2", "agentId": "a2", "label": "vp:design", "phase": "Leadership"},
        {"type": "started", "key": "k3", "agentId": "a3", "label": "vp:qa", "phase": "Leadership"},
        {"type": "result", "key": "k2", "agentId": "a2", "result": "ok"},
        {"type": "error", "key": "k3", "agentId": "a3", "error": "usage limit"},
    ])
    d = mb.read_run(j)
    assert d["run"] == "wf_a"
    assert d["stats"]["total"] == 3
    assert d["stats"]["done"] == 2
    assert d["stats"]["error"] == 1
    assert d["stats"]["running"] == 0
    # Charter phase is fully done (1/1) so it clears; Leadership has an error so it clears too (all resolved)
    phases = {p["name"]: p for p in d["phases"]}
    assert phases["Charter"]["cleared"] is True
    assert phases["Leadership"]["done"] == 1 and phases["Leadership"]["error"] == 1
    # 2 done agents x 10 + 2 cleared phases x 25 = 70 XP -> level 2
    assert d["stats"]["xp"] == 70
    assert d["stats"]["level"] == 2
    cards = {c["label"]: c for c in d["agents"]}
    assert cards["ceo:charter"]["status"] == "done"
    assert "\n" not in cards["ceo:charter"]["excerpt"]
    assert cards["vp:qa"]["status"] == "error"


def test_running_agent_and_excerpt_limit(tmp_path):
    j = tmp_path / "wf_b" / "journal.jsonl"
    _write(j, [
        {"type": "started", "key": "k1", "label": "long", "phase": "P"},
        {"type": "result", "key": "k1", "result": "x" * 1000},
        {"type": "started", "key": "k2", "label": "still going", "phase": "P"},
    ])
    d = mb.read_run(j)
    assert d["stats"]["running"] == 1
    assert len(d["agents"][0]["excerpt"]) <= mb.EXCERPT
    assert d["phases"][0]["cleared"] is False


def test_bad_lines_are_skipped_not_fatal(tmp_path):
    j = tmp_path / "wf_c" / "journal.jsonl"
    j.parent.mkdir(parents=True)
    j.write_text('not json\n{"type":"started","key":"k1","label":"ok","phase":"P"}\n\n', encoding="utf-8")
    d = mb.read_run(j)
    assert d["skipped_lines"] == 1
    assert d["stats"]["total"] == 1


def test_latest_journal_picks_newest(tmp_path):
    old = tmp_path / "wf_old" / "journal.jsonl"
    new = tmp_path / "wf_new" / "journal.jsonl"
    _write(old, [])
    _write(new, [])
    os.utime(old, (1_000_000_000, 1_000_000_000))
    assert mb.latest_journal(tmp_path) == new


def test_route_is_404_unless_feed_dir_is_set(monkeypatch):
    monkeypatch.delenv("FV_MEDYRA_FEED_DIR", raising=False)
    assert client.get("/api/medyra/board").status_code == 404
    monkeypatch.setenv("FV_MEDYRA_FEED_DIR", "C:/definitely/not/here/xyz")
    assert client.get("/api/medyra/board").status_code == 404


def test_route_serves_the_newest_run(tmp_path, monkeypatch):
    _write(tmp_path / "wf_z" / "journal.jsonl", [
        {"type": "started", "key": "k1", "label": "a", "phase": "P"},
        {"type": "result", "key": "k1", "result": "done"},
    ])
    monkeypatch.setenv("FV_MEDYRA_FEED_DIR", str(tmp_path))
    r = client.get("/api/medyra/board")
    assert r.status_code == 200
    body = r.json()
    assert body["run"] == "wf_z"
    assert body["local"] is True
    assert body["stats"]["done"] == 1


def test_empty_feed_dir_returns_empty_board(tmp_path, monkeypatch):
    monkeypatch.setenv("FV_MEDYRA_FEED_DIR", str(tmp_path))
    body = client.get("/api/medyra/board").json()
    assert body["run"] is None and body["agents"] == []


def test_page_is_served_and_is_noindex():
    r = client.get("/medyra")
    assert r.status_code in (200, 303)
    if r.status_code == 200:
        assert "noindex" in r.text
