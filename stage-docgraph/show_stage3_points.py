# -*- coding: utf-8 -*-
"""Адреса ключевых точек этапа 3 — для отчёта, с точностью до строки."""

from __future__ import annotations

from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
WANTED = {
    "src/ragraf/docgraph_ops.py": ["def resolve_entity(", "def entity_neighbors(",
                                   "def _walk(", "def doc_relations(",
                                   "def _both_sides(", "def layer_state(",
                                   "def clamp_limit(", "def check_depth("],
    "src/ragraf/facade.py": ["def op_entity_neighbors(", "def op_doc_relations(",
                             "def _docgraph_layer("],
    "src/ragraf/cli.py": ["def _docgraph_denial(", 'if op == "entity_neighbors"'],
    "src/ragraf/edition.py": ["def feature_denial("],
    "src/ragraf/mcp_server.py": ['"name": "ragraf_entity_neighbors"',
                                 '"ragraf_doc_relations": {'],
    "src/ragraf/indexer.py": ["denial = edition_mod.feature_denial",
                              "denial = _docgraph"],
    "src/ragraf/edition_baseline.json": ['"doc-graph"'],
    "tests/test_docgraph_ops.py": ["def main("],
}


def main() -> int:
    for relative, needles in WANTED.items():
        lines = (LIVE / relative).read_text(encoding="utf-8").splitlines()
        for needle in needles:
            hits = [i for i, line in enumerate(lines, 1) if needle in line]
            print(f"{relative}:{hits[0] if hits else '-'}  {needle}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
