# -*- coding: utf-8 -*-
"""Показать полную трассировку отказа записи слоя (разбор, не проверка)."""

from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

tmp = Path(tempfile.mkdtemp(prefix="ragraf_write_debug_"))
os.environ["RAGRAF_CATALOG_DIR"] = str(tmp / "catalog")
os.environ["RAGRAF_HOME"] = str(tmp / "home")
os.environ["RAGRAF_CONFIG_DIR"] = str(tmp / "config")
(tmp / "catalog").mkdir()

from ragraf import docgraph as dg  # noqa: E402
from ragraf import store  # noqa: E402


def main() -> int:
    db = tmp / "lex.sqlite"
    conn = store.connect(db)
    dg.ensure_schema(conn)
    mention = dg.Mention(chunk_id="c1", path="docs/a.md", start_line=1, end_line=2,
                         char_start=0, char_end=20, quote="текст цитаты здесь")
    try:
        eid = dg.add_entity(conn, "rev-0001", name="RAGRAF", kind="system",
                            mentions=[mention], commit=False)
        print("сущность:", eid)
        rid = dg.add_relation(conn, "rev-0001", src_entity_id=eid, dst_entity_id=eid,
                              kind="mentions", mention=mention, commit=False)
        print("отношение:", rid)
        conn.commit()
    except Exception:
        traceback.print_exc()
        return 1
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
