"""Замер бюджета документного чанка против vector_partial: 1200 / 950 / 800.

Идея `doc-chunk-vector-budget`. Читает активную ревизию индекса (document_node,
document_chunk), пересобирает документные чанки для вариантов общего максимума
бюджета (`docbudget.compare_variants`) и печатает таблицу: число чанков, доля
vector_partial, суммарные символы, максимум чанка. Отчёт пишется в JSON.

Запуск:
  python tools/measure_doc_chunk_budget.py --config config/ragraf.yaml \
    --out .work/bench-doc-chunk-vector-budget-2026-12-27.json
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from ragraf import config as config_mod  # noqa: E402
from ragraf import docbudget  # noqa: E402
from ragraf.docnode import DocumentNode  # noqa: E402


def _json_dict(raw) -> dict:
    try:
        data = json.loads(raw) if raw else {}
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_nodes(conn: sqlite3.Connection, rev_id: str) -> dict[str, list[DocumentNode]]:
    rows = conn.execute(
        "SELECT doc_id, kind, locator, node_index, text, structure_json,"
        " metadata_json, provenance_json, extraction_status"
        " FROM document_node WHERE rev_id = ? ORDER BY doc_id, node_index",
        (rev_id,),
    ).fetchall()
    by_doc: dict[str, list[DocumentNode]] = {}
    for row in rows:
        node = DocumentNode(
            kind=str(row["kind"] or ""),
            locator=str(row["locator"] or ""),
            text=str(row["text"] or ""),
            structure=_json_dict(row["structure_json"]),
            metadata=_json_dict(row["metadata_json"]),
            provenance=_json_dict(row["provenance_json"]),
            extraction_status=str(row["extraction_status"] or "ok"),
            extraction_warnings=[],
            index=int(row["node_index"] or 0),
        )
        by_doc.setdefault(str(row["doc_id"]), []).append(node)
    return by_doc


class _Chunk:
    __slots__ = ("text", "kind")

    def __init__(self, text: str, kind: str) -> None:
        self.text = text
        self.kind = kind


def db_summary(conn: sqlite3.Connection, rev_id: str) -> dict:
    rows = conn.execute(
        "SELECT text, kind FROM document_chunk WHERE rev_id = ?", (rev_id,)
    ).fetchall()
    chunks = [_Chunk(str(r["text"] or ""), str(r["kind"] or "")) for r in rows]
    return docbudget.summarize(chunks)


def active_rev(lexvec_db: Path) -> str:
    rev_path = Path(lexvec_db).parent.parent / "rev.json"
    data = json.loads(rev_path.read_text(encoding="utf-8"))
    return str(data.get("rev_id") or "")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(REPO / "config" / "ragraf.yaml"))
    parser.add_argument("--out", default="")
    parser.add_argument("--variants", default="1200,950,800")
    args = parser.parse_args()
    variants = [int(x) for x in str(args.variants).split(",") if x.strip()]
    cfg = config_mod.load(args.config)
    lexvec_db = Path(str(cfg.lexvec_db))
    rev = active_rev(lexvec_db)
    if not rev:
        print("нет активной ревизии: rev.json не назвал rev_id")
        return 2
    conn = sqlite3.connect(str(lexvec_db))
    conn.row_factory = sqlite3.Row
    try:
        nodes_by_doc = load_nodes(conn, rev)
        db_stats = db_summary(conn, rev)
    finally:
        conn.close()
    current = docbudget.summarize(docbudget.rechunk(nodes_by_doc))
    result = docbudget.compare_variants(nodes_by_doc, variants)
    report = {
        "rev": rev,
        "db_document_chunks": db_stats,
        "current_budgets_rechunked": current,
        "variants": result,
        "db_match": (
            current["chunks"] == db_stats["chunks"]
            and current["vector_partial"] == db_stats["vector_partial"]
        ),
    }
    print(f"rev={rev}  документов: {len(nodes_by_doc)}")
    print(
        f"БД document_chunk: chunks={db_stats['chunks']} "
        f"vector_partial={db_stats['vector_partial']} "
        f"({db_stats['vector_partial_share'] * 100:.2f} %) "
        f"chars={db_stats['chars']}"
    )
    print("вариант | chunks | vector_partial | доля | chars | max_chunk_chars")
    for name, item in result.items():
        print(
            f"  {name} | {item['chunks']} | {item['vector_partial']} | "
            f"{item['vector_partial_share'] * 100:.2f}% | {item['chars']} | "
            f"{item['max_chunk_chars']}"
        )
    print(f"сходится с document_chunk (текущие бюджеты): {report['db_match']}")
    out = str(args.out or "").strip()
    if out:
        path = Path(out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
        )
        print("отчёт:", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
