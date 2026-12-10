"""Что именно в вики сайта расходится с кодом: числа и исчезнувшие операции.

Инвентарь нужен до правки, чтобы пост-X7 работа была по списку, а не по памяти.
"""

from __future__ import annotations

import pathlib
import re
import sys

SITE = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site")
sys.path.insert(0, r"C:\AutoClaw\RAGRAF\src")
from ragraf import surface  # noqa: E402

ops = {item["name"] for item in surface.ops_of(pathlib.Path(r"C:\AutoClaw\RAGRAF"))}
NUMBERS = re.compile(r"(?<!\d)(52|59|68|23|21|11)(?!\d)")

for lang in ("ru", "en"):
    print(f"=== {lang}")
    for page in sorted((SITE / "content" / "wiki" / lang).glob("*.md")):
        text = page.read_text(encoding="utf-8")
        hits = []
        for match in NUMBERS.finditer(text):
            start = max(0, match.start() - 45)
            hits.append(text[start:match.end() + 35].replace("\n", " "))
        # упоминания операций в обратных кавычках, которых в коде нет
        cited = set(re.findall(r"`([a-z][a-z0-9_]{2,30})`", text))
        unknown = sorted(name for name in cited
                         if re.fullmatch(r"[a-z_]+", name) and name not in ops
                         and name not in {"capability", "provenance", "confidence", "result",
                                          "limits", "stale_warnings", "index_rev", "found",
                                          "ensure", "index", "reindex", "status", "search",
                                          "symbol", "impact", "slice", "schema", "routes",
                                          "policy", "live", "admin", "document", "query",
                                          "drift", "gate", "note", "notes", "catalog",
                                          "compact", "calibrate", "route", "routes", "diff",
                                          "freshness", "code", "callers", "callees",
                                          "references", "neighbors", "duplicates",
                                          "entrypoints", "dead_code", "repo_map",
                                          "edge_evidence", "table_usage", "class_usage",
                                          "write_check", "db_schema", "db_table", "db_relations",
                                          "db_sample", "db_drift", "db_cross", "live_read",
                                          "search_multi", "doc_search", "doc_get", "doc_status",
                                          "doc_validate", "doc_ocr", "themes",
                                          "global_overview", "task_set", "task_stats",
                                          "quality_suite", "quality_diff", "quality_prune",
                                          "drift_report", "drift_ack", "attest_bundle",
                                          "broker_issue", "broker_rotate", "sso_login",
                                          "sso_map_roles", "siem_export", "siem_test",
                                          "license_offline", "shared_index_publish",
                                          "shared_index_query", "shared_index_status",
                                          "excludes", "preflight", "contract_drift",
                                          "contract_pin_status", "contract_pin_approve",
                                          "quality_pair", "doc_asof", "dependents",
                                          "entity_neighbors", "doc_relations",
                                          "doc_search_levels", "index_status", "policy_trace"})
        print(f"{page.name}: чисел {len(hits)}, неизвестных операций: "
              f"{', '.join(unknown[:8]) if unknown else '—'}")
        for hit in hits[:4]:
            print(f"    … {hit} …")
