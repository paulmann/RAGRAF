"""Состояние ревизий: что записано, что запечатано, где остановился прогон."""

import sqlite3
import sys

sys.path.insert(0, r"C:\AutoClaw\RAGRAF\src")
from ragraf import config  # noqa: E402

cfg = config.load(r"C:\AutoClaw\RAGRAF\config\ragraf.yaml")
con = sqlite3.connect(str(cfg.graph_db))
print("rev | created_at | state | capability | files | nodes | edges")
for row in con.execute("SELECT rev_id, created_at, state, capability, file_count,"
                       " node_count, edge_count FROM rev ORDER BY rev_id DESC LIMIT 8"):
    print(" | ".join(str(item) for item in row))
for rev in ("rev-1483", "rev-1484", "rev-1485", "rev-1486", "rev-1477"):
    try:
        count = con.execute("SELECT COUNT(*) FROM file WHERE rev_id = ?", (rev,)).fetchone()[0]
        paths = {row[0] for row in con.execute(
            "SELECT DISTINCT path FROM file WHERE rev_id = ?", (rev,))}
        print(f"{rev}: записей о файлах {count}, уникальных путей {len(paths)},"
              f" есть CONTRACT-PIN.md: {'docs/03_implementation/CONTRACT-PIN.md' in paths}")
    except sqlite3.Error as error:
        print(f"{rev}: {error}")
con.close()
