"""Граф фактов: fact_edge, about/supersedes, fact_neighbors, границы и скрытые узлы."""
from __future__ import annotations

import pathlib
import sqlite3
import sys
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


def code_of(fn, *args, **kwargs) -> str:
    try:
        fn(*args, **kwargs)
    except FactError as exc:
        return exc.code
    return ""


def new_store(scope: str = "alpha"):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    return FactStore(SimpleNamespace(conn=conn, cfg=None),
                     session_scope=scope, actor="tester"), conn


def test_about_and_depth() -> None:
    store, conn = new_store("alpha")
    first = store.store(subject="сервис", predicate="порт", value="8080",
                        now=100.0)
    second = store.store(subject="сервис", predicate="хост", value="local",
                         now=101.0)
    edge_rows = conn.execute(
        "SELECT src_fact_id, dst_fact_id, kind, provenance FROM fact_edge"
        " WHERE scope_id = 'alpha' ORDER BY edge_id").fetchall()
    check(len(edge_rows) == 1 and tuple(edge_rows[0])[:3] ==
          (second["fact_id"], first["fact_id"], "about"),
          "два факта одного subject связаны ребром about", str([tuple(r) for r in edge_rows]))
    n = store.neighbors(fact_id=first["fact_id"], depth=1, now=200.0)
    ids = {node["fact_id"] for node in n["nodes"]}
    check(ids == {first["fact_id"], second["fact_id"]},
          "fact_neighbors возвращает оба узла на глубине 1", str(ids))
    check(any(e["kind"] == "about" and e["direction"] == "in"
              for e in n["edges"]),
          "ребро about видно со стороны старого факта (direction=in)")
    check(n["nodes"][0]["node_id"].endswith(":v1"),
          "корневой узел назван версией fact_id:vN", n["nodes"][0]["node_id"])
    check(code_of(store.neighbors, fact_id=first["fact_id"], depth=4)
          == "bad_depth", "глубина > 3 отвергается bad_depth")
    check(code_of(store.neighbors, fact_id=first["fact_id"], depth=0)
          == "bad_depth", "глубина < 1 отвергается bad_depth")


def test_supersedes_versions() -> None:
    store, conn = new_store("alpha")
    made = store.store(subject="тариф", predicate="цена", value="100",
                       now=100.0)
    replaced = store.replace(fact_id=made["fact_id"], value="120",
                             reason="новая цена", now=200.0)
    check(replaced["version"] == 2, "замена поднимает версию до 2")
    rows = conn.execute(
        "SELECT src_fact_id, dst_fact_id, kind, provenance FROM fact_edge"
        " WHERE kind = 'supersedes' ORDER BY edge_id").fetchall()
    check(len(rows) == 1 and tuple(rows[0]) ==
          (f"{made['fact_id']}:v2", f"{made['fact_id']}:v1",
           "supersedes", "fact_replace"),
          "замена создаёт ребро supersedes v2 -> v1 с провенансом", str([tuple(r) for r in rows]))
    n = store.neighbors(fact_id=made["fact_id"], depth=1, now=300.0)
    versions = {node["version"] for node in n["nodes"]}
    check(versions == {1, 2}, "соседи показывают обе версии факта", str(versions))
    check(any(e["kind"] == "supersedes" and e["direction"] == "out"
              for e in n["edges"]),
          "ребро supersedes направлено от новой версии к старой")
    old = store.neighbors(fact_id=f"{made['fact_id']}:v1", depth=1, now=300.0)
    check(old["root"] == f"{made['fact_id']}:v1" and old["total_nodes"] == 2,
          "fact_neighbors принимает адрес версии fact_id:vN")


def test_scope_boundary_and_hidden() -> None:
    alpha, conn = new_store("alpha")
    beta = FactStore(SimpleNamespace(conn=conn, cfg=None), session_scope="beta")
    a = alpha.store(subject="общий", predicate="p", value="alpha", now=100.0)
    b = beta.store(subject="общий", predicate="q", value="beta", now=101.0)
    a_edges = conn.execute(
        "SELECT COUNT(*) FROM fact_edge WHERE scope_id = 'alpha'"
        " AND dst_fact_id = ?", (b["fact_id"],)).fetchone()[0]
    check(a_edges == 0, "рёбра не пересекают границу области")
    check(code_of(alpha.neighbors, fact_id=b["fact_id"])
          == "scope_violation", "сосед чужой области без причины — scope_violation")
    cross = alpha.neighbors(fact_id=b["fact_id"], scope_id="beta",
                            cross_scope="разбор")
    check(cross["scope_id"] == "beta" and cross["total_nodes"] == 1,
          "чужой сосед открывается с scope_id и cross_scope")

    pending = alpha.store(subject="общий", predicate="вывод", value="кандидат",
                          source_kind="derived", confidence=0.5, now=102.0)
    n = alpha.neighbors(fact_id=a["fact_id"], now=200.0)
    check(all(node["fact_id"] != pending["fact_id"] for node in n["nodes"]),
          "pending-узел по умолчанию скрыт")
    check(n["hidden"].get("pending", 0) >= 1, "hidden.pending считает скрытый узел")
    ni = alpha.neighbors(fact_id=a["fact_id"], include_pending=True, now=200.0)
    check(any(node["fact_id"] == pending["fact_id"] for node in ni["nodes"]),
          "include_pending показывает pending-узел")

    alpha.reject(fact_id=pending["fact_id"], reason="не подтверждено")
    nr = alpha.neighbors(fact_id=a["fact_id"], include_pending=True, now=201.0)
    check(all(node["fact_id"] != pending["fact_id"] for node in nr["nodes"]),
          "rejected-узел не отдаётся даже с include_pending")
    check(nr["hidden"].get("rejected", 0) >= 1,
          "hidden.rejected считает отклонённый узел")
    check(code_of(alpha.neighbors, fact_id=pending["fact_id"])
          == "fact_gone", "корень rejected — fact_gone")

    alpha.forget(fact_id=a["fact_id"], reason="устарел", now=300.0)
    check(code_of(alpha.neighbors, fact_id=a["fact_id"]) == "fact_gone",
          "корень deleted — fact_gone")


def test_declarations() -> None:
    from ragraf import cli, edition, mcp_server
    check("fact_neighbors" in cli.OPS, "CLI: fact_neighbors объявлен")
    names = {item.get("name") for item in mcp_server.TOOLS}
    check("ragraf_fact_neighbors" in names, "MCP: инструмент объявлен")
    check("ragraf_fact_neighbors" in mcp_server._TOOL_META,
          "MCP: метаданные инструмента объявлены")
    src = (REPO / "src" / "ragraf" / "mcp_server.py").read_text(encoding="utf-8")
    check('"ragraf_fact_neighbors": lambda a: f().op_fact_neighbors(' in src,
          "MCP: обработчик подключён")
    baseline = edition.load_baseline()
    ops = []
    for feature in baseline.get("features") or []:
        if feature.get("name") == "memory-facts":
            ops = list(feature.get("operations") or [])
    check("fact_neighbors" in ops, "memory-facts перечисляет fact_neighbors")


def main() -> int:
    print("=" * 70)
    print("ГРАФ ФАКТОВ (FACT-EDGE-GRAPH)")
    print("=" * 70)
    for fn in (test_about_and_depth, test_supersedes_versions,
               test_scope_boundary_and_hidden, test_declarations):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
