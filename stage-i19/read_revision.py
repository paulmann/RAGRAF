# -*- coding: utf-8 -*-
"""Активная запись ревизии корпуса: числа, которые называют README и документы."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
db = root / ".ragraf" / "control.sqlite"
conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
tables = [r[0] for r in conn.execute("select name from sqlite_master where type='table'")]
print("таблицы:", tables)
for table in tables:
    if "rev" not in table.lower() and "index" not in table.lower():
        continue
    cols = [d[1] for d in conn.execute(f"PRAGMA table_info({table})")]
    print(f"\n{table}: {cols}")
    for row in conn.execute(f"select * from {table} order by rowid desc limit 2"):
        record = dict(zip(cols, row))
        for key, value in list(record.items()):
            if isinstance(value, str) and len(value) > 300:
                try:
                    record[key] = json.loads(value)
                except Exception:
                    record[key] = value[:200] + "…"
        print("  ", json.dumps(record, ensure_ascii=False)[:1200])
