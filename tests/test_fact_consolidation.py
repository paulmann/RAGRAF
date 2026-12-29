"""Консолидация фактов: приём готовых выводов в pending (fact-consolidation)."""
from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
import tempfile
from types import SimpleNamespace

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from ragraf.facts import FactError, FactStore  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def main() -> int:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    store = FactStore(SimpleNamespace(conn=conn, cfg=None))
    base1 = store.store(subject="server", predicate="runs", value="nginx",
                        source_kind="stated", source_ref="doc.md", author="a")
    base2 = store.store(subject="server", predicate="port", value="8080",
                        source_kind="stated", source_ref="doc.md", author="a")

    print("\n=== 1. dry_run: только предложение, без записи ===")
    cand = [{"subject": "server", "predicate": "stack", "value": "nginx:8080",
             "because_of": [base1["fact_id"], base2["fact_id"]]}]
    res = store.consolidate(candidates=cand, dry_run=True)
    check(res["dry_run"] is True and res["proposed"] == 1 and res["rejected"] == 0,
          "dry_run: один proposed, ноль rejected", str(res))
    check(res["candidates"][0]["status"] == "proposed"
          and res["candidates"][0]["derived_depth"] == 1,
          "кандидат proposed, derived_depth 1", str(res["candidates"][0]))
    check(res["created"] == [], "dry_run ничего не создал")
    check(store.recall(include_pending=True)["total"] == 2,
          "в хранилище по-прежнему два факта")

    print("\n=== 2. запись: только pending, derived, потому что ссылки ===")
    res2 = store.consolidate(candidates=json.dumps(cand), dry_run=False)
    fid = res2["created"][0]
    check(res2["candidates"][0]["status"] == "created"
          and res2["candidates"][0]["review_state"] == "pending",
          "вывод записан в pending", str(res2["candidates"][0]))
    row = conn.execute("SELECT * FROM fact WHERE fact_id = ?", (fid,)).fetchone()
    check(str(row["review_state"]) == "pending" and str(row["source_kind"]) == "derived"
          and float(row["confidence"]) <= 0.7,
          "строка: pending, derived, confidence <= 0.7", dict(row))
    hidden = store.recall()
    check(hidden["total"] == 2 and hidden.get("pending_hidden") == 1,
          "обычный recall скрывает pending и считает его", str(hidden.get("pending_hidden")))
    shown = store.recall(include_pending=True)
    check(any(f["fact_id"] == fid for f in shown["facts"]),
          "include_pending показывает вывод")
    basis_rows = [str(r["base_fact_id"]) for r in conn.execute(
        "SELECT base_fact_id FROM fact_basis WHERE derived_fact_id = ? ORDER BY base_fact_id",
        (fid,)).fetchall()]
    check(set(basis_rows) == {base1["fact_id"], base2["fact_id"]},
          "fact_basis хранит все because_of", str(basis_rows))
    cons = conn.execute("SELECT derived_depth FROM fact_consolidation WHERE derived_fact_id = ?",
                        (fid,)).fetchone()
    check(cons is not None and int(cons["derived_depth"]) == 1,
          "fact_consolidation: derived_depth 1")
    check(res2["step"] == "pending", "step назван pending")

    print("\n=== 3. Отказы: because_of, самоподтверждение, лимит, уверенность ===")
    def rejected_for(cands, **kw):
        out = store.consolidate(candidates=cands, dry_run=True, **kw)
        return out["candidates"][0]["code"] if out["rejected"] else "OK"

    check(rejected_for([{"subject": "x", "predicate": "p", "value": "v"}])
          == "because_of_required", "вывод без ссылок запрещён")
    check(rejected_for([{"subject": "x", "predicate": "p", "value": "v",
                         "because_of": ["no-such-id"]}]) == "basis_not_found",
          "несуществующее основание — basis_not_found")
    check(rejected_for([{"subject": "server", "predicate": "runs", "value": "nginx",
                         "because_of": [base1["fact_id"]]}]) == "self_confirmation",
          "ключ вывода совпал с основанием — self_confirmation")
    check(rejected_for([{"id": "me", "subject": "x", "predicate": "p", "value": "v",
                         "because_of": ["me"]}]) == "self_confirmation",
          "ссылка на себя по id — self_confirmation")
    check(rejected_for([{"subject": "x", "predicate": "p", "value": "v",
                         "because_of": [base1["fact_id"], base1["fact_id"]]}])
          == "duplicate_basis", "повтор в because_of — duplicate_basis")
    check(rejected_for([{"subject": "x", "predicate": "p", "value": "v",
                         "because_of": [base1["fact_id"]], "confidence": 0.9}])
          == "confidence_too_high", "derived confidence > 0.7 — отказ")
    too_many = [{"subject": f"x{i}", "predicate": "p", "value": "v",
                 "because_of": [base1["fact_id"]]} for i in range(4)]
    try:
        store.consolidate(candidates=too_many, dry_run=True)
        check(False, "4 вывода при лимите 3 — отказ")
    except FactError as exc:
        check(exc.code == "too_many_candidates", "4 вывода — too_many_candidates", exc.code)
    try:
        store.consolidate(candidates=cand, dry_run=True, max_outputs=4)
        check(False, "max_outputs=4 — отказ")
    except FactError as exc:
        check(exc.code == "bad_limit", "max_outputs вне 1..3 — bad_limit", exc.code)
    dup = [{"subject": "x", "predicate": "p", "value": "v",
            "because_of": [base1["fact_id"]]},
           {"subject": "x", "predicate": "p", "value": "v2",
            "because_of": [base1["fact_id"]]}]
    out_dup = store.consolidate(candidates=dup, dry_run=True)
    check(out_dup["candidates"][0]["status"] == "proposed"
          and out_dup["candidates"][1]["code"] == "duplicate_candidate",
          "два кандидата на один ключ — duplicate_candidate", str(out_dup["candidates"]))
    check(rejected_for([{"subject": "server", "predicate": "runs", "value": "другое",
                         "because_of": [base2["fact_id"]]}]) == "fact_exists",
          "активный ключ уже занят — fact_exists")

    print("\n=== 4. derived_depth > 1 требует подтверждения ===")
    deep = [{"subject": "server", "predicate": "summary", "value": "s",
             "because_of": [base1["fact_id"]], "derived_depth": 2}]
    check(rejected_for(deep) == "derived_depth_confirmation_required",
          "derived_depth 2 без подтверждения — отказ")
    out_conf = store.consolidate(candidates=deep, dry_run=True, confirm_derived_depth=True)
    check(out_conf["candidates"][0]["status"] == "proposed"
          and out_conf["candidates"][0]["derived_depth"] == 2,
          "с confirm_derived_depth=true глубина 2 принята", str(out_conf["candidates"][0]))
    # основание само derived → вычисленная глубина 2
    derived_base = store.store(subject="server", predicate="said", value="x",
                               source_kind="derived", confidence=0.5, review_state="pending")
    check(rejected_for([{"subject": "server", "predicate": "p2", "value": "y",
                         "because_of": [derived_base["fact_id"]]}]) == "basis_not_active",
          "pending-основание не принимается")
    store.approve(fact_id=derived_base["fact_id"])
    check(rejected_for([{"subject": "server", "predicate": "p2", "value": "y",
                         "because_of": [derived_base["fact_id"]]}])
          == "derived_depth_confirmation_required",
          "основание derived: вычисленная глубина 2 требует подтверждения")

    print("\n=== 5. Вывод отзывается вместе с основанием ===")
    out3 = store.consolidate(candidates=[{
        "subject": "app", "predicate": "depends", "value": "on nginx:8080",
        "because_of": [base1["fact_id"], base2["fact_id"]]}], dry_run=False)
    derived_id = out3["created"][0]
    store.approve(fact_id=derived_id)
    check(any(f["fact_id"] == derived_id for f in store.recall()["facts"]),
          "подтверждённый вывод виден в recall")
    # revocation-residue-facts: два основания — отзыв одного (forget) не
    # отзывает вывод, пока живо другое (over-redaction закрыта).
    forgot = store.forget(fact_id=base1["fact_id"], reason="основание устарело")
    check(derived_id not in (forgot.get("revoked_dependents") or []),
          "forget одного из двух оснований не отозвал вывод",
          str(forgot.get("revoked_dependents")))
    kept = {item.get("fact_id"): item for item in forgot.get("kept_dependents") or []}
    check(kept.get(derived_id, {}).get("remaining_bases") == [base2["fact_id"]],
          "kept_dependents называет вывод и оставшееся живое основание", str(kept))
    drow = conn.execute("SELECT review_state FROM fact WHERE fact_id = ?", (derived_id,)).fetchone()
    check(str(drow["review_state"]) == "active", "вывод остался active при живом основании")
    check(any(f["fact_id"] == derived_id for f in store.recall()["facts"]),
          "вывод с живым основанием виден в recall")
    left = [str(r["base_fact_id"]) for r in conn.execute(
        "SELECT base_fact_id FROM fact_basis WHERE derived_fact_id = ?", (derived_id,)).fetchall()]
    check(left == [base2["fact_id"]],
          "строка fact_basis на отозванное основание удалена", str(left))
    # последнее основание отозвано (reject) — вот теперь вывод скрывается
    rej = store.reject(fact_id=base2["fact_id"], reason="неверно")
    check(derived_id in (rej.get("revoked_dependents") or []),
          "reject последнего основания отозвал вывод",
          str(rej.get("revoked_dependents")))
    drow = conn.execute("SELECT review_state FROM fact WHERE fact_id = ?", (derived_id,)).fetchone()
    check(str(drow["review_state"]) == "rejected", "вывод без живых оснований стал rejected")
    check(all(f["fact_id"] != derived_id for f in store.recall()["facts"]),
          "отозванный вывод скрыт из recall")
    base_single = store.store(subject="app2", predicate="mode", value="fast",
                              source_kind="stated", source_ref="doc.md", author="a")
    out4 = store.consolidate(candidates=[{
        "subject": "app2", "predicate": "depends", "value": "on 8080",
        "because_of": [base_single["fact_id"]]}], dry_run=False)
    derived2 = out4["created"][0]
    rej2 = store.reject(fact_id=base_single["fact_id"], reason="неверно")
    check(derived2 in (rej2.get("revoked_dependents") or []),
          "reject единственного основания отозвал вывод",
          str(rej2.get("revoked_dependents")))
    base3 = store.store(subject="host", predicate="ip", value="1.2.3.4",
                        source_kind="stated", source_ref="doc.md", author="a")
    out5 = store.consolidate(candidates=[{
        "subject": "host", "predicate": "online", "value": "yes",
        "because_of": [base3["fact_id"]]}], dry_run=False)
    derived3 = out5["created"][0]
    erased = store.erase(fact_id=base3["fact_id"], reason="удалить", confirm=True,
                         backup_dir=pathlib.Path(tempfile.mkdtemp(prefix="ragraf_fact_consolidation_")))
    check(derived3 in (erased.get("revoked_dependents") or []),
          "erase основания отозвал вывод", str(erased.get("revoked_dependents")))
    remains = conn.execute("SELECT COUNT(*) FROM fact_basis WHERE derived_fact_id = ?",
                           (derived3,)).fetchone()[0]
    check(int(remains) == 0, "строки fact_basis отозванного вывода удалены при erase",
          str(remains))

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
