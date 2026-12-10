#!/usr/bin/env python3
"""Снимок ревизии: сколько файлов, узлов и рёбер записано в активной ревизии.

Зачем отдельный инструмент. README публикует размеры собственного индекса как
измерение («N файлов, M узлов, K рёбер»), но измерение без проверки стареет
молча: на 25.10.2026 документ называл 804 / 4 771 / 61 080 при фактических
810 / 4 814 / 62 162, и заметить это было нечем. Числа берутся из ЗАПИСИ
РЕВИЗИИ (таблица `rev`), а не из документа и не из литерала: сверка идёт с
фактом, который записан индексатором.

Печатает JSON:
    {"rev_id": "rev-0284", "files": 810, "nodes": 4814, "edges": 62162,
     "capability": "full"}

Коды возврата: 0 — снимок получен, 2 — получить не удалось (нет конфига, нет
базы, нет такой ревизии). Ноль вместо кода 2 здесь был бы ложным успехом.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"

# Каталог скрипта выкидывается из sys.path: файл `tools/ragraf.py` иначе
# затеняет пакет `src/ragraf` при установленном пакете (измерено 12.10.2026).
_TOOLS_DIR = str(Path(__file__).resolve().parent)
sys.path[:] = [p for p in sys.path if str(Path(p or ".").resolve()) != _TOOLS_DIR]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def main() -> int:
    parser = argparse.ArgumentParser(description="снимок активной ревизии корпуса")
    parser.add_argument("--project", default=str(REPO_ROOT / "config" / "ragraf.yaml"),
                        help="конфиг корпуса (по умолчанию config/ragraf.yaml проекта)")
    parser.add_argument("--rev", default="", help="идентификатор ревизии; пусто — активная")
    args = parser.parse_args()

    try:
        from ragraf.config import load as load_config  # noqa: PLC0415

        cfg = load_config(args.project)
    except Exception as exc:  # noqa: BLE001 — причина отказа важнее типа
        print(json.dumps({"error": f"конфиг не прочитан: {type(exc).__name__}: {exc}"},
                         ensure_ascii=False))
        return 2

    db = Path(cfg.graph_db)
    if not db.exists():
        print(json.dumps({"error": f"нет базы графа: {db}"}, ensure_ascii=False))
        return 2

    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        if args.rev:
            row = conn.execute(
                "SELECT rev_id, file_count, node_count, edge_count, capability"
                " FROM rev WHERE rev_id = ?", (args.rev,)).fetchone()
        else:
            row = conn.execute(
                "SELECT rev_id, file_count, node_count, edge_count, capability"
                " FROM rev ORDER BY rev_id DESC LIMIT 1").fetchone()
    finally:
        conn.close()

    if row is None:
        print(json.dumps({"error": f"ревизии {args.rev or '(активная)'} нет в базе"}, ensure_ascii=False))
        return 2

    payload = {"rev_id": str(row[0]), "files": int(row[1] or 0),
               "nodes": int(row[2] or 0), "edges": int(row[3] or 0),
               "capability": str(row[4] or "")}
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
