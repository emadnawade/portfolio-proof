"""The lab's graders must accept a known-good answer and reject a known-bad one, so a pass or miss means something."""
import json
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "lab"))
import cascade  # noqa: E402
from tasks import TASKS, run_py  # noqa: E402


def test_there_are_24_tasks_in_six_kinds_of_four():
    kinds = {}
    for t in TASKS:
        kinds[t["kind"]] = kinds.get(t["kind"], 0) + 1
    assert len(TASKS) == 24 and sorted(kinds.values()) == [4] * 6


def test_every_grader_accepts_good_and_rejects_bad():
    for t in TASKS:
        assert t["hidden"](t["good"]) and t["visible"](t["good"]), t["id"] + " good"
        assert not t["hidden"](t["bad"]), t["id"] + " bad"
        assert not t["hidden"](""), t["id"] + " empty"


def test_the_visible_check_is_weaker_than_the_hidden_one_where_intended():
    weak = [t["id"] for t in TASKS if t["visible"](t["bad"]) and not t["hidden"](t["bad"])]
    assert {"D3", "F1", "F2", "F3", "F4"} <= set(weak), weak   # the visible check cannot see these mistakes


def test_model_written_code_cannot_import_or_touch_files():
    assert not run_py("import os\ndef f(): return 1", "assert f() == 1")
    assert not run_py("def f():\n    return open('x').read()", "f()")
    assert not run_py("def f():\n    while True: pass", "f()")   # times out
    assert run_py("def f(): return 1", "assert f() == 1")


def test_cascade_logic_on_a_small_table():
    L = cascade.LADDER
    small, mid, big = L[0][0], L[1][0], L[-1][0]
    g = {}
    for tid in ("T1", "T2"):
        for m, a in L:
            g[(m, tid)] = (False, False, a * 100, 1)
    g[(small, "T1")] = (True, True, 300, 1)          # accepted and right
    g[(mid, "T2")] = (True, False, 300, 1)           # accepted and wrong
    g[(big, "T2")] = (True, True, 5500, 1)
    assert cascade.cascade(g, "T1", [small, mid], big) == (True, 300, False)
    h, cost, wrong = cascade.cascade(g, "T2", [small, mid], big)
    assert (h, wrong) == (False, True) and cost == 300 + 300
    # nothing accepted -> the big model is asked after paying for the failed small ones
    g[(mid, "T2")] = (False, False, 300, 1)
    assert cascade.cascade(g, "T2", [small, mid], big) == (True, 300 + 300 + 5500, False)
