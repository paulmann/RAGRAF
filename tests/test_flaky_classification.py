# -*- coding: utf-8 -*-
"""Флип кейса: сначала блок, потом классификация флаки/регрессия.

Проверяется поведение, а не наличие полей:

  1. classify_flip: <3 повторов — needs_reruns (блок); все fail — regression
     (fix); 0–1 fail из >=3 — flaky (block False, debt True,
     quarantine_allowed True, нужен владелец); 2+ не все — mixed (блок);
     unknown среди повторов — mixed;
  2. pair без reruns — прежний worse и блок, classification needs_reruns;
  3. pair с reruns: детерминированный провал — worse/block/regression;
     1 из 3 (и 0 из 3) — verdict flaky, block False, карантин как долг;
     2 из 3 — worse/block/mixed;
  4. владелец: без владельца action=assign_owner, с владельцем
     action=track_with_owner и имя названо;
  5. без регрессий classifications пуст, blocked False; same_state — not_sure.
"""

from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import quality_cases as qc  # noqa: E402

PASS = 0
FAIL = 0
OK = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL, OK
    if cond:
        PASS += 1
        OK += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


OLDER = {"id": 1, "rev": "rev-a", "suite": {"digest": "d1", "cases": {
    "declared": 2, "cases": [
        {"id": "A", "kind": "index", "status": "ok", "address": "x:1"},
        {"id": "B", "kind": "index", "status": "fail", "address": "x:2"}]}}}
NEWER = {"id": 2, "rev": "rev-b", "suite": {"digest": "d2", "cases": {
    "declared": 2, "cases": [
        {"id": "A", "kind": "index", "status": "fail", "address": "x:1"},
        {"id": "B", "kind": "index", "status": "ok", "address": "x:2"}]}}}


def pair_with(reruns=None):
    return qc.pair(OLDER["suite"]["cases"], NEWER["suite"]["cases"],
                   from_run=OLDER, to_run=NEWER, reruns=reruns)


def test_classify_flip() -> None:
    empty = qc.classify_flip([])
    check(empty["status"] == "needs_reruns" and empty["block"] is True,
          "classify: нет повторов — needs_reruns и блок", str(empty))
    check(empty["quarantine_allowed"] is False and empty["debt"] is False,
          "classify: карантин недоступен до классификации")
    two = qc.classify_flip(["fail", "fail"])
    check(two["status"] == "needs_reruns" and two["runs"] == 2,
          "classify: 2 повтора меньше минимума 3 — needs_reruns", str(two))
    reg = qc.classify_flip(["fail", "fail", "fail"], owner="agent:core")
    check(reg["status"] == "regression" and reg["action"] == "fix"
          and reg["block"] is True and reg["quarantine_allowed"] is False,
          "classify: детерминированный провал 3/3 — regression/fix/block", str(reg))
    check(reg["owner"] == "agent:core" and reg["debt"] is False,
          "classify: владелец назван, регрессия — не долг-флаки", str(reg))
    five = qc.classify_flip(["fail", "fail", "fail", "fail", "fail"])
    check(five["status"] == "regression" and five["failed"] == 5,
          "classify: 5/5 — regression", str(five))
    flaky = qc.classify_flip(["ok", "fail", "ok"])
    check(flaky["status"] == "flaky" and flaky["block"] is False
          and flaky["debt"] is True and flaky["quarantine_allowed"] is True,
          "classify: 1 провал из 3 — flaky, не блок, карантин как долг", str(flaky))
    check(flaky["action"] == "assign_owner" and flaky["owner_missing"] is True,
          "classify: флаки без владельца — assign_owner, не игнор", str(flaky))
    owned = qc.classify_flip(["ok", "fail", "ok", "ok"], owner="agent:core")
    check(owned["status"] == "flaky" and owned["action"] == "track_with_owner"
          and owned["owner"] == "agent:core" and owned["owner_missing"] is False,
          "classify: с владельцем — track_with_owner", str(owned))
    zero = qc.classify_flip(["ok", "ok", "ok"])
    check(zero["status"] == "flaky" and zero["failed"] == 0,
          "classify: 0 провалов из 3 — переворот не воспроизвёлся, flaky", str(zero))
    mixed = qc.classify_flip(["fail", "fail", "ok"])
    check(mixed["status"] == "mixed" and mixed["block"] is True
          and mixed["quarantine_allowed"] is False,
          "classify: 2 провала из 3 — mixed и блок (приманка)", str(mixed))
    unknown = qc.classify_flip(["fail", "ok", "unknown"])
    check(unknown["status"] == "mixed" and unknown["block"] is True,
          "classify: unknown среди повторов — mixed, не flaky", str(unknown))


def test_pair_without_reruns() -> None:
    paired = pair_with(None)
    check(paired["verdict"] == "worse" and paired["blocked"] is True,
          "pair без reruns: прежний worse и блок", str(paired["verdict"]))
    cls = paired["classifications"]["A"]
    check(cls["status"] == "needs_reruns" and cls["block"] is True,
          "pair без reruns: classification needs_reruns", str(cls))
    check(paired["quarantine_allowed"] == [],
          "pair без reruns: карантин не разрешён", str(paired["quarantine_allowed"]))
    rows = {row["id"]: row for row in paired["cases"]}
    check(rows["A"].get("classification", {}).get("status") == "needs_reruns"
          and "classification" not in rows["B"],
          "pair: classification только у перевёрнутого кейса", str(rows["A"]))


def test_pair_with_reruns() -> None:
    reg = pair_with({"A": ["fail", "fail", "fail"]})
    check(reg["verdict"] == "worse" and reg["blocked"] is True
          and reg["classifications"]["A"]["status"] == "regression",
          "pair: 3×fail — regression, worse и блок", str(reg["classifications"]))
    flaky = pair_with({"A": ["fail", "ok", "ok"]})
    check(flaky["verdict"] == "flaky" and flaky["blocked"] is False,
          "pair: 1 из 3 — verdict flaky, blocked=False", str(flaky["verdict"]))
    check(flaky["classifications"]["A"]["status"] == "flaky"
          and flaky["classifications"]["A"]["debt"] is True
          and flaky["classifications"]["A"]["action"] == "assign_owner",
          "pair: flaky — долг и assign_owner", str(flaky["classifications"]["A"]))
    check(flaky["quarantine_allowed"] == ["A"],
          "pair: карантин разрешён только после классификации flaky",
          str(flaky["quarantine_allowed"]))
    owned = pair_with({"A": {"statuses": ["fail", "ok", "ok"], "owner": "agent:core"}})
    check(owned["verdict"] == "flaky"
          and owned["classifications"]["A"]["action"] == "track_with_owner"
          and owned["classifications"]["A"]["owner"] == "agent:core",
          "pair: флаки с владельцем — track_with_owner", str(owned["classifications"]["A"]))
    zero = pair_with({"A": ["ok", "ok", "ok"]})
    check(zero["verdict"] == "flaky" and zero["blocked"] is False,
          "pair: 0 из 3 — flaky (переворот не воспроизвёлся)", str(zero["verdict"]))
    two = pair_with({"A": ["fail", "fail", "ok"]})
    check(two["verdict"] == "worse" and two["blocked"] is True
          and two["classifications"]["A"]["status"] == "mixed",
          "pair: 2 из 3 — worse/mixed/блок", str(two["classifications"]["A"]))
    short = pair_with({"A": ["fail", "ok"]})
    check(short["verdict"] == "worse" and short["blocked"] is True
          and short["classifications"]["A"]["status"] == "needs_reruns",
          "pair: 2 повтора мало — needs_reruns и блок", str(short["classifications"]["A"]))
    ignored = pair_with({"B": ["fail", "fail", "fail"]})
    check(ignored["verdict"] == "worse" and list(ignored["classifications"]) == ["A"],
          "pair: reruns для не-регресс-кейса игнорируются", str(ignored["classifications"]))


def test_no_regression_and_same_state() -> None:
    older = {"id": 1, "rev": "rev-a", "suite": {"digest": "d1", "cases": {
        "cases": [{"id": "A", "kind": "index", "status": "fail", "address": "x:1"}]}}}
    newer = {"id": 2, "rev": "rev-b", "suite": {"digest": "d2", "cases": {
        "cases": [{"id": "A", "kind": "index", "status": "ok", "address": "x:1"}]}}}
    better = qc.pair(older["suite"]["cases"], newer["suite"]["cases"],
                     from_run=older, to_run=newer, reruns={"A": ["fail", "fail", "fail"]})
    check(better["verdict"] == "better" and better["blocked"] is False
          and better["classifications"] == {},
          "pair без регрессий: better, classifications пуст, blocked=False", str(better["verdict"]))
    same = qc.pair(OLDER["suite"]["cases"], OLDER["suite"]["cases"],
                   from_run=OLDER, to_run=dict(OLDER, id=3),
                   reruns={"A": ["fail", "fail", "fail"]})
    check(same["verdict"] == "not_sure" and same["same_state"] is True
          and same["blocked"] is False,
          "pair на одном состоянии: not_sure, reruns не делают его хуже", str(same["verdict"]))


if __name__ == "__main__":
    print(__doc__.splitlines()[0])
    test_classify_flip()
    test_pair_without_reruns()
    test_pair_with_reruns()
    test_no_regression_and_same_state()
    print(f"проверок: {PASS}, успешно: {OK}, провалов: {FAIL}")
    sys.exit(1 if FAIL else 0)
