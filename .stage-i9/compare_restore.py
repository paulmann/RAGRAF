"""Сверить ЖИВОЕ хранилище и копию: ревизия, числа, поиск.

Сверяется то, что обещает проверка восстановления: копия обязана отдавать ту же
ревизию и те же числа файлов/узлов/рёбер, а поиск по ней — находить тот же текст.
Расхождение хотя бы в одном числе означает, что копия не резерв, а мусор.
"""

from __future__ import annotations

import sys

sys.path.insert(0, r"C:\AutoClaw\RAGRAF\src")

from ragraf import config as config_mod  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

LIVE = r"C:\AutoClaw\RAGRAF\config\ragraf.yaml"
COPY = r"C:\AutoClaw\RAGRAF-restore-config\ragraf.yaml"
QUERY = "политика хранения ревизий"


def snapshot(config_path: str, label: str) -> dict:
    cfg = config_mod.load(config_path)
    fc = Facade(cfg, tool="dev", agent="AutoClaw", agent_kind="autoclaw")
    try:
        status = fc.op_index_status().get("result") or {}
        rev = status.get("rev") or {}
        search = fc.op_search(QUERY, limit=10).get("result") or {}
        hits = search.get("hits") or []
        return {
            "label": label,
            "rev": rev.get("rev_id"),
            "files": int(rev.get("file_count") or 0),
            "nodes": int(rev.get("node_count") or 0),
            "edges": int(rev.get("edge_count") or 0),
            "capability": rev.get("capability"),
            "lexvec": status.get("lexvec"),
            "hits": len(hits),
            "first_paths": [h.get("path") for h in hits[:5]],
        }
    finally:
        fc.close()


def main() -> int:
    live = snapshot(LIVE, "живое")
    copy = snapshot(COPY, "копия")
    for item in (live, copy):
        print(f"{item['label']:6s} {item['rev']} файлов {item['files']}, узлов {item['nodes']}, "
              f"рёбер {item['edges']}, capability {item['capability']}, "
              f"лексика {item['lexvec']}")
        print(f"       поиск «{QUERY}»: {item['hits']} попаданий, первые: {item['first_paths']}")
    same = all(live[key] == copy[key] for key in ("rev", "files", "nodes", "edges", "capability"))
    print("ЧИСЛА СОВПАДАЮТ:" , same)
    if live["first_paths"]:
        print("ПОИСК ОДИНАКОВ:", live["first_paths"] == copy["first_paths"])
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
