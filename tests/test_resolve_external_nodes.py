"""Резолвер заглушек-узлов external: уникальное имя, derived, без догадок.

Проверяется поведение, а не наличие метода:

  1. Уникальное имя в одном файле → ребро `calls_heuristic`, `evidence_kind=derived`,
     confidence 0.4, в props — исходное внешнее имя.
  2. Имя, объявленное в двух файлах (ничьё), НЕ разрешается: выбор одного был бы
     догадкой; имя попадает в счётчик неоднозначных.
  3. Имя без символа в графе → unresolved, рёбер нет.
  4. Вызов из того же файла, где объявлен символ, второго ребра не даёт.
  5. Повторный прогон не удваивает рёбра (uid стабилен).
  6. Исходное ребро в заглушку остаётся: это доказательство «цель не найдена».
  7. Рёбра другого вида (`overrides`) не разрешаются.
  8. Пустой граф → (0, 0) без исключения.

Приманки: ничье имя и ребро не-вызова — оба обязаны остаться вне разрешения.
"""

from __future__ import annotations

import pathlib
import sqlite3
import sys
import types

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from ragraf import indexer, util  # noqa: E402

PASS = 0
FAIL = 0
OK = 0

DDL_NODE = ("CREATE TABLE node (rev_id TEXT, node_id TEXT, kind TEXT, name TEXT,"
            " path TEXT, PRIMARY KEY (rev_id, node_id))")
DDL_EDGE = ("CREATE TABLE edge (rev_id TEXT, edge_uid TEXT, src TEXT, dst TEXT,"
            " kind TEXT, evidence_kind TEXT, evidence_path TEXT, evidence_line INTEGER,"
            " confidence REAL, extractor TEXT, props TEXT,"
            " PRIMARY KEY (rev_id, edge_uid))")


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL, OK
    if cond:
        PASS += 1
        OK += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


class Graph:
    """Мини-хранилище: тот же контракт add_edges/commit, что у графа индексатора."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def add_edges(self, rows: list[tuple]) -> int:
        before = self.conn.total_changes
        self.conn.executemany("INSERT OR IGNORE INTO edge VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        return self.conn.total_changes - before

    def commit(self) -> None:
        self.conn.commit()


def make_db(extra_nodes=(), extra_edges=()) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(DDL_NODE)
    conn.execute(DDL_EDGE)
    nodes = [
        ("r1", "f1", "function", "alpha", "src/a.py"),
        ("r1", "f2", "function", "beta", "src/b.py"),
        ("r1", "c1", "function", "gamma", "src/c.py"),
        ("r1", "c2", "function", "gamma", "src/d.py"),   # ничье имя: два файла
        ("r1", "f3", "method", "delta", "src/a.py"),
        ("r1", "f4", "function", "epsilon", "src/e.py"),
        ("r1", "x1", "external", "alpha", ""),
        ("r1", "x2", "external", "gamma", ""),
        ("r1", "x3", "external", "unknown_name", ""),
        ("r1", "x4", "external", "delta", ""),
        ("r1", "x5", "external", "beta", ""),
        ("r1", "x6", "external", "epsilon", ""),
    ]
    nodes += list(extra_nodes)
    conn.executemany("INSERT INTO node VALUES (?,?,?,?,?)", nodes)
    edges = [
        ("r1", "e1", "f1", "x1", "calls", "derived", "src/a.py", 10, 0.4, "[]", "{}"),
        ("r1", "e2", "f1", "x2", "calls_heuristic", "derived", "src/a.py", 11, 0.4, "[]", "{}"),
        ("r1", "e3", "f1", "x3", "calls", "derived", "src/a.py", 12, 0.4, "[]", "{}"),
        ("r1", "e4", "f3", "x4", "calls", "derived", "src/a.py", 13, 0.4, "[]", "{}"),
        ("r1", "e5", "f1", "x5", "overrides", "stated", "src/a.py", 14, 1.0, "[]", "{}"),
        ("r1", "e6", "f1", "x6", "calls", "derived", "src/a.py", 15, 0.4, "[]", "{}"),
    ]
    edges += list(extra_edges)
    conn.executemany("INSERT INTO edge VALUES (?,?,?,?,?,?,?,?,?,?,?)", edges)
    conn.commit()
    return conn


def resolve(conn: sqlite3.Connection) -> tuple[int, int]:
    obj = types.SimpleNamespace(graph=Graph(conn))
    return indexer.Indexer._resolve_external_nodes(obj, "r1")


def test_unique_and_labels() -> None:
    conn = make_db()
    resolved, ambiguous = resolve(conn)
    rows = conn.execute(
        "SELECT dst, kind, evidence_kind, confidence, props FROM edge"
        " WHERE rev_id='r1' AND dst='f4'").fetchall()
    check(len(rows) == 1, "уникальное имя разрешено одним ребром", str(len(rows)))
    row = rows[0]
    check(row["kind"] == "calls_heuristic", "вид ребра — calls_heuristic", row["kind"])
    check(row["evidence_kind"] == "derived", "ребро помечено derived, не stated", row["evidence_kind"])
    check(abs(float(row["confidence"]) - 0.6) < 1e-9, "достоверность 0.6", str(row["confidence"]))
    props = util.loads(row["props"])
    check(props.get("resolved_from") == "external_node" and props.get("external_name") == "epsilon",
          "в props — происхождение и внешнее имя", str(props))
    check(ambiguous >= 1, "ничье имя посчитано неоднозначным", str(ambiguous))


def test_ambiguous_not_resolved() -> None:
    conn = make_db()
    resolve(conn)
    to_c = conn.execute("SELECT COUNT(*) FROM edge WHERE rev_id='r1' AND dst IN ('c1','c2')").fetchone()[0]
    check(to_c == 0, "ничье имя (gamma в двух файлах) не разрешено", str(to_c))


def test_unknown_and_same_file() -> None:
    conn = make_db()
    obj = types.SimpleNamespace(graph=Graph(conn))
    indexer.Indexer._resolve_external_nodes(obj, "r1")
    check(conn.execute("SELECT COUNT(*) FROM edge WHERE rev_id='r1' AND dst='x3'").fetchone()[0] == 1,
          "заглушка без символа осталась заглушкой")
    check(getattr(obj, "_stub_unresolved", 0) >= 1, "неразрешённая заглушка посчитана",
          str(getattr(obj, "_stub_unresolved", None)))
    same = conn.execute("SELECT COUNT(*) FROM edge WHERE rev_id='r1' AND src='f3' AND dst='f3'").fetchone()[0]
    check(same == 0, "вызов внутри своего файла второго ребра не дал")


def test_idempotent_and_original_kept() -> None:
    conn = make_db()
    resolve(conn)
    first = conn.execute("SELECT COUNT(*) FROM edge WHERE rev_id='r1'").fetchone()[0]
    resolve(conn)
    second = conn.execute("SELECT COUNT(*) FROM edge WHERE rev_id='r1'").fetchone()[0]
    check(first == second, "повторный прогон рёбер не удваивает", f"{first} → {second}")
    check(conn.execute("SELECT COUNT(*) FROM edge WHERE rev_id='r1' AND edge_uid='e1'").fetchone()[0] == 1,
          "исходное ребро в заглушку сохранено")


def test_other_kinds_and_empty() -> None:
    conn = make_db()
    resolve(conn)
    check(conn.execute("SELECT COUNT(*) FROM edge WHERE rev_id='r1' AND src='f1' AND dst='f2'"
                       " AND kind='overrides'").fetchone()[0] == 0,
          "ребро overrides не разрешено как вызов")
    check(conn.execute("SELECT COUNT(*) FROM edge WHERE rev_id='r1' AND dst='f2'").fetchone()[0] == 0,
          "цель overrides (beta) вызовом не стала")
    empty = sqlite3.connect(":memory:")
    empty.row_factory = sqlite3.Row
    empty.execute(DDL_NODE)
    empty.execute(DDL_EDGE)
    resolved, ambiguous = resolve(empty)
    check(resolved == 0 and ambiguous == 0, "пустой граф: 0 и 0 без исключения",
          f"{resolved}/{ambiguous}")


if __name__ == "__main__":
    print(__doc__.splitlines()[0])
    test_unique_and_labels()
    test_ambiguous_not_resolved()
    test_unknown_and_same_file()
    test_idempotent_and_original_kept()
    test_other_kinds_and_empty()
    print(f"проверок: {PASS}, успешно: {OK}, провалов: {FAIL}")
    sys.exit(1 if FAIL else 0)
