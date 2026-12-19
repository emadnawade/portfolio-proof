"""The Proving Ground (/valley) draws one test as a place. It must never disagree with the rule that decides the test."""
import json
import random
import shutil
import subprocess

import pytest

from app import db, verdict, visit
from app.config import ROOT
from app.schemas import Bet, TesterSession
from tests.test_launch import client, hosted_like  # noqa: F401  (hosted_like is a fixture)

SEATS = """
const V = require(%s);
const bets = JSON.parse(require('fs').readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(bets.map(b => { const l = V.layout(b);
  return {counted: l.counted, yes: l.yes, state: V.stateOf(l), outside: l.outside.length}; })));
"""


def _random_bet(rng: random.Random) -> Bet:
    of = rng.randint(1, 8)
    ask = rng.choice(["", "book a call next week"])
    sessions = [TesterSession(
        tester_label="x", verbatim="y", comprehension="", source="real", task_completed=rng.random() < .5,
        via=rng.choice(["link", "link", "link", "typed", "simulated"]),
        relationship=rng.choice(["stranger", "stranger", "acquaintance", "friend"]),
        accepted=rng.random() < .5, member=rng.random() < .1, screened_out=rng.random() < .15,
        void_reason="junk" if rng.random() < .1 else "",
    ) for _ in range(rng.randint(0, 14))]
    return Bet(artifact_type="other", artifact_name="p", product_context="c", audience="a", hypothesis="h", win_condition="w",
               prediction_confidence=50, ask=ask, pass_need=rng.randint(1, of), pass_of=of, sessions=sessions)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_valley_seats_the_same_people_as_the_verdict_rule():
    rng = random.Random(7)
    bets = [_random_bet(rng) for _ in range(600)]
    script = SEATS % json.dumps(str(ROOT / "web" / "valley-core.js"))
    run = subprocess.run(["node", "-e", script], input=json.dumps([b.model_dump(mode="json") for b in bets]),
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stderr
    for bet, drawn in zip(bets, json.loads(run.stdout)):
        t = verdict.tally(bet)
        assert (drawn["counted"], drawn["yes"]) == (t["counted"], t["yes"]), bet.model_dump_json()
        if not t["voided"]:  # with set-aside answers only the server may call it (it can say "disputed")
            assert drawn["state"] == t["state"], bet.model_dump_json()
        assert drawn["outside"] + drawn["counted"] == len(verdict.link_answers(bet))


def test_a_signed_out_person_gets_the_page_but_not_one_fact_about_anybody():
    c = client()
    page = c.get("/valley")
    assert page.status_code == 200 and "/static/valley.js" in page.text
    assert "script-src 'self'" in page.headers["content-security-policy"]
    assert c.get("/api/bets").status_code == 401
    assert not db.counted(7), "fetching the page counts nothing: a link preview is not a visitor"


def test_the_two_example_steps_can_be_counted():
    c = client()
    for what in ("valley_example", "valley_played"):
        assert what in visit.SEEN
        assert c.post("/api/public/seen", json={"what": what}).status_code == 204
    assert db.counted(7).get("valley_example") == 1 and db.counted(7).get("valley_played") == 1
