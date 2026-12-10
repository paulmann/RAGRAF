"""Сверить хранилища БЕЗ запуска индексатора: только чтение ревизии и счётчиков.

Зачем без фасада. Первый же вызов фасада на копии под другим корнем запускает
переиндексацию: `config_hash` включает путь корня, и копия считается «другой
конфигурацией». Это правильное поведение, но для проверки «копия отдаёт ТУ ЖЕ
ревизию» нужен путь без записи — прямое чтение SQLite, как в
`tools/check_restore_from_copy.py`.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF\.ragraf")
COPY = Path(r"C:\AutoClaw\RAGRAF-restore-check\.ragraf")


def read(root: Path, label: str) -> dict:
    graph = root / "index" / "graph" / "graph.sqlite"
    lex = root / "index" / "lex" / "lexvec.sqlite"
    con = sqlite3.connect(f"file:{graph.as_posix()}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT rev_id, file_count, node_count, edge_count, capability, state, corpus_hash"
            " FROM rev ORDER BY rev_id DESC LIMIT 1").fetchone()
        revs = [r[0] for r in con.execute("SELECT rev_id FROM rev ORDER BY rev_id DESC")]
    finally:
        con.close()
    lexvec = {}
    con = sqlite3.connect(f"file:{lex.as_posix()}?mode=ro", uri=True)
    try:
        for table in ("ft_chunk", "vec_meta", "document_chunk", "chunk_text"):
            try:
                lexvec[table] = int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            except sqlite3.Error:
                lexvec[table] = None
    finally:
        con.close()
    return {"label": label, "rev": row[0], "files": row[1], "nodes": row[2], "edges": row[3],
            "capability": row[4], "state": row[5], "corpus_hash": str(row[6])[:16],
            "revisions": revs, "lexvec": lexvec}


def main() -> int:
    live = read(LIVE, "живое")
    copy = read(COPY, "копия")
    for item in (live, copy):
        print(f"{item['label']:6s} {item['rev']} файлов {item['files']}, узлов {item['nodes']}, "
              f"рёбер {item['edges']}, {item['capability']}/{item['state']}, "
              f"сумма корпуса {item['corpus_hash']}…")
        print(f"       ревизии в хранилище: {item['revisions']}")
        print(f"       лексика: {item['lexvec']}")
    keys = ("rev", "files", "nodes", "edges", "capability", "state", "lexvec", "revisions")
    same = all(live[key] == copy[key] for key in keys)
    print("СОВПАДАЮТ ВСЕ ЧИСЛА:", same)
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
