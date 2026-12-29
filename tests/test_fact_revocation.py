# -*- coding: utf-8 -*-
"""revocation-residue-facts: отзыв по живому основанию и остаток после стирания.

Две ошибки отзыва, измеряемые числами (песочница в памяти):

  1. over-redaction — вывод, подтверждённый ДВУМЯ основаниями, отвергался
     после отзыва одного, хотя другое основание живо. Теперь: вывод остаётся
     активным, назван в kept_dependents с оставшимся основанием, строка
     fact_basis на отозванное основание удалена; отзывается по последнему
     основанию.
  2. over-retention — после fact_erase факта его рёбра (fact_edge, включая
     ссылки версий :vN) оставались в таблице. Теперь удаляются, число в
     edges_removed; fact_basis, история и наблюдения стёртого — как прежде 0.
     История forget остаётся append-only (надгробие), рёбра reject/forget
     скрываются neighbors — границы названы в документе.

Песочница: sqlite в памяти. Живое состояние не трогается.
"""
from __future__ import annotations

import pathlib
import sqlite3
import sys
import tempfile
from types import SimpleNamespace

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from ragraf.facts import FactStore  # noqa: E402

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


def new_store() -> tuple[FactStore, sqlite3.Connection, SimpleNamespace]:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    control = SimpleNamespace(conn=conn, cfg=None)
    return FactStore(control), conn, control


def edges_touching(conn: sqlite3.Connection, fid: str) -> int:
    return int(conn.execute(
        "SELECT COUNT(*) FROM fact_edge WHERE src_fact_id = ? OR dst_fact_id = ?"
        " OR src_fact_id LIKE ? OR dst_fact_id LIKE ?",
        (fid, fid, fid + ":v%", fid + ":v%")).fetchone()[0])


def main() -> int:
    store, conn, control = new_store()

    def store_fact(subject: str, predicate: str, value: str, ref: str = "doc.md") -> str:
        return store.store(subject=subject, predicate=predicate, value=value,
                           source_kind="stated", source_ref=ref, author="a")["fact_id"]

    def derive(subject: str, predicate: str, value: str, bases: list[str]) -> str:
        res = store.consolidate(candidates=[{"subject": subject, "predicate": predicate,
                                             "value": value, "because_of": bases}],
                                dry_run=False)
        assert res["rejected"] == 0, res
        fid = res["created"][0]
        store.approve(fact_id=fid)
        return fid

    print("=== 1. over-redaction: два основания — одного отзыва мало ===")
    b1 = store_fact("server", "runs", "nginx", "doc1.md")
    b2 = store_fact("server", "port", "8080", "doc2.md")
    d2 = derive("server", "stack", "nginx:8080", [b1, b2])
    check(edges_touching(conn, b1) >= 1, "до отзыва рёбра основания есть",
          str(edges_touching(conn, b1)))
    forgot = store.forget(fact_id=b1, reason="источник 1 отозван")
    check(d2 not in (forgot.get("revoked_dependents") or []),
          "вывод с живым вторым основанием не отозван",
          str(forgot.get("revoked_dependents")))
    kept = {item.get("fact_id"): item for item in forgot.get("kept_dependents") or []}
    check(kept.get(d2, {}).get("remaining_bases") == [b2],
          "kept_dependents называет вывод и остаток оснований", str(kept))
    state = conn.execute("SELECT review_state FROM fact WHERE fact_id = ?", (d2,)).fetchone()[0]
    check(str(state) == "active", "вывод остался active", str(state))
    check(any(f["fact_id"] == d2 for f in store.recall()["facts"]),
          "вывод с живым основанием в recall")
    check(int(forgot.get("basis_removed") or 0) >= 1,
          "строка fact_basis на отозванное основание удалена", str(forgot.get("basis_removed")))
    rows = [str(r[0]) for r in conn.execute(
        "SELECT base_fact_id FROM fact_basis WHERE derived_fact_id = ?", (d2,)).fetchall()]
    check(rows == [b2], "у вывода осталось только живое основание", str(rows))
    check(str(conn.execute("SELECT review_state FROM fact WHERE fact_id = ?", (b2,)).fetchone()[0])
          == "active", "живое основание не тронуто")
    redaction_ok = (d2 not in (forgot.get("revoked_dependents") or [])
                    and str(state) == "active"
                    and any(f["fact_id"] == d2 for f in store.recall()["facts"]))

    print("\n=== 2. последнее основание отозвано — вывод скрыт ===")
    again = store.forget(fact_id=b2, reason="источник 2 отозван")
    check(d2 in (again.get("revoked_dependents") or []),
          "после отзыва последнего основания вывод отозван",
          str(again.get("revoked_dependents")))
    check(str(conn.execute("SELECT review_state FROM fact WHERE fact_id = ?", (d2,)).fetchone()[0])
          == "rejected", "вывод без живых оснований rejected")
    check(all(f["fact_id"] != d2 for f in store.recall()["facts"]),
          "отозванный вывод скрыт из recall")
    hist = conn.execute(
        "SELECT COUNT(*) FROM fact_history WHERE fact_id = ? AND action = 'rejected'",
        (d2,)).fetchall()[0][0]
    check(int(hist) == 1, "в истории вывода одна запись rejected", str(hist))
    repeat = store.reject(fact_id=d2, reason="повтор")
    check(d2 not in (repeat.get("revoked_dependents") or []),
          "повторный reject уже отвергнутого ничего не добавляет в revoked",
          str(repeat.get("revoked_dependents")))
    check(str(conn.execute("SELECT review_state FROM fact WHERE fact_id = ?", (d2,)).fetchone()[0])
          == "rejected", "повторный reject не меняет состояние")

    print("\n=== 3. over-retention: fact_erase стирает рёбра и производные ===")
    b3 = store_fact("db", "engine", "sqlite", "doc3.md")
    b4 = store_fact("db", "mode", "wal", "doc4.md")
    d3 = derive("db", "summary", "sqlite wal", [b3])
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO fact_edge(scope_id, src_fact_id, dst_fact_id, kind,"
            " provenance, created_at) VALUES('default', ?, ?, 'supports', 'probe', 0)",
            (b4, b3 + ":v1"))
    before_edges = edges_touching(conn, b3)
    check(before_edges >= 2, "до стирания у b3 рёбра и ссылка версии :v1 есть",
          str(before_edges))
    backup = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_fact_revocation_"))
    erased = store.erase(fact_id=b3, reason="источник отозван", confirm=True,
                         backup_dir=backup)
    check(edges_touching(conn, b3) == 0,
          "после стирания рёбер с b3 (включая :v1) не осталось",
          str(edges_touching(conn, b3)))
    check(int(erased.get("edges_removed") or 0) == before_edges,
          "edges_removed называет снятые рёбра", str(erased.get("edges_removed")))
    check(int(erased.get("basis_removed") or 0) >= 1,
          "basis_removed называет снятые строки fact_basis",
          str(erased.get("basis_removed")))
    check(int(conn.execute("SELECT COUNT(*) FROM fact_history WHERE fact_id = ?",
                           (b3,)).fetchone()[0]) == 0, "история стираемого удалена")
    check(int(conn.execute("SELECT COUNT(*) FROM fact_basis WHERE base_fact_id = ?",
                           (b3,)).fetchone()[0]) == 0, "fact_basis с base=b3 пуст")
    check(d3 in (erased.get("revoked_dependents") or []),
          "вывод с единственным стёртым основанием отозван",
          str(erased.get("revoked_dependents")))
    check(edges_touching(conn, b4) >= 1,
          "рёбра живого факта b4 не задеты", str(edges_touching(conn, b4)))
    check(str(conn.execute("SELECT review_state FROM fact WHERE fact_id = ?", (b4,)).fetchone()[0])
          == "active", "b4 по-прежнему активен")

    print("\n=== 4. стирание вывода при живом основании ===")
    b5 = store_fact("cache", "size", "128", "doc5.md")
    b6 = store_fact("cache", "kind", "lru", "doc6.md")
    d4 = derive("cache", "policy", "lru 128", [b5, b6])
    before_b5 = edges_touching(conn, b5)
    erased_d = store.erase(fact_id=d4, reason="устарел вывод", confirm=True,
                           backup_dir=backup)
    check(str(conn.execute("SELECT review_state FROM fact WHERE fact_id = ?", (b5,)).fetchone()[0])
          == "active" and str(conn.execute(
              "SELECT review_state FROM fact WHERE fact_id = ?", (b6,)).fetchone()[0])
          == "active", "живые основания не задеты стиранием вывода")
    check(not (erased_d.get("revoked_dependents") or []),
          "стирание вывода не отзывает его основания",
          str(erased_d.get("revoked_dependents")))
    check(edges_touching(conn, d4) == 0, "рёбра стёртого вывода удалены")
    check(edges_touching(conn, b5) == before_b5 - 1,
          "у живого основания снято только ребро к стёртому выводу",
          f"{before_b5} -> {edges_touching(conn, b5)}")

    print("\n=== 5. область: чужой отзыв не трогает вывод другой области ===")
    beta = FactStore(control, session_scope="beta")
    bb = beta.store(subject="tenant", predicate="plan", value="pro",
                    source_kind="stated", source_ref="b.md", author="a")["fact_id"]
    rd = beta.consolidate(candidates=[{"subject": "tenant", "predicate": "summary",
                                       "value": "pro beta", "because_of": [bb]}],
                          dry_run=False)["created"][0]
    beta.approve(fact_id=rd)
    beta.forget(fact_id=bb, reason="отзыв beta")
    check(str(conn.execute("SELECT review_state FROM fact WHERE fact_id = ?", (rd,)).fetchone()[0])
          == "rejected", "вывод в своей области отозван")
    check(str(conn.execute("SELECT review_state FROM fact WHERE fact_id = ?", (b5,)).fetchone()[0])
          == "active", "факты alpha не тронуты отзывом beta")

    print("\n=== 6. pending-вывод: держится на живом основании, скрыт ===")
    p1 = store_fact("queue", "topic", "a", "q1.md")
    p2 = store_fact("queue", "depth", "3", "q2.md")
    pres = store.consolidate(candidates=[{"subject": "queue", "predicate": "summary",
                                          "value": "a 3", "because_of": [p1, p2]}],
                             dry_run=False)
    pend = pres["created"][0]
    pf = store.forget(fact_id=p1, reason="один из двух")
    check(pend in [item.get("fact_id") for item in pf.get("kept_dependents") or []],
          "pending-вывод с живым основанием назван в kept")
    check(str(conn.execute("SELECT review_state FROM fact WHERE fact_id = ?", (pend,)).fetchone()[0])
          == "pending", "pending-вывод остался pending")
    pj = store.reject(fact_id=p2, reason="последнее")
    check(pend in (pj.get("revoked_dependents") or []),
          "pending-вывод с последним отозванным основанием отзывается",
          str(pj.get("revoked_dependents")))

    print("\n=== 7. числа замера: классы ошибок закрыты ===")
    # redaction_ok снят в §1: d2 остался active и в recall после forget b1.
    check(redaction_ok, "over_redaction = 0 (вывод с живым основанием сохранён)")
    edge_residue = edges_touching(conn, b3)
    check(edge_residue == 0, "over_retention (рёбра стёртого) = 0 (после фикса)",
          str(edge_residue))
    active_derived = int(conn.execute(
        "SELECT COUNT(*) FROM fact WHERE fact_id = ? AND review_state = 'active'",
        (d3,)).fetchone()[0])
    check(active_derived == 0, "вывод стёртого основания не активен", str(active_derived))

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
