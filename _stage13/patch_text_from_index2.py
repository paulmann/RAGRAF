#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Вторая (правильная) правка раздела 13 в tests/test_text_from_index.py.

Что выяснилось пробой ветви: `op_db_schema` читает АКТИВНУЮ ревизию
(`self.current_rev()`), а не переменную `rev` в наборе. Поэтому сравнивать
ответ операции с SQL по `rev` можно только когда `rev` и есть активная
ревизия. Правка делает это явным:

  * `active_rev = facade.current_rev()` — ревизия, о которой отвечает операция;
  * если у неё живого слоя нет (законный случай: собрана из каталога без
    `db_access.json`), набор называет это числом, и свойство «ответ не
    подмешивает чужие ревизии» проверяется на пустом ответе, а изоляция —
    на последней ревизии, где слой есть;
  * приманка строится от базы с живым слоем, иначе она доказывала бы «0 против 0».
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

OLD_BLOCK_START = '''n_cur = real.execute("SELECT COUNT(*) AS c FROM db_live_table WHERE rev_id = ?",
                     (rev,)).fetchone()["c"]'''
OLD_BLOCK_END = '''    check(op_names == sql_names,
          "db_schema(limit=500) совпал с прямым SQL по текущей ревизии",
          f"операция {len(op_names)}, SQL {len(sql_names)}")'''

NEW_BLOCK = '''# Операция `db_schema` отвечает за АКТИВНУЮ ревизию (`current_rev`), а не за
# переменную `rev` этого набора. Сравнивать её ответ с SQL можно только по
# активной. Замер 01.11.2026: ревизия, собранная из каталога без
# `db_access.json` (прогон с отводом состояния), живого слоя не имеет вовсе —
# и `db_schema` честно отвечает `info.collected=false` с причиной.
active_rev = facade.current_rev() or rev
n_cur = real.execute("SELECT COUNT(*) AS c FROM db_live_table WHERE rev_id = ?",
                     (active_rev,)).fetchone()["c"]
schema_rev = active_rev
if n_cur == 0:
    # Пустой слой — законное состояние, но не повод молча пропустить свойство:
    # называем числом и проверяем изоляцию там, где слой есть.
    row = real.execute(
        "SELECT rev_id, COUNT(*) AS c FROM db_live_table GROUP BY rev_id"
        " ORDER BY rev_id DESC LIMIT 1").fetchone()
    if row is not None:
        schema_rev = str(row["rev_id"])
        print(f"  ! у активной ревизии {active_rev} живого слоя баз нет (строк 0);"
              f" изоляция ревизий проверяется на {schema_rev}:"
              f" таблиц {int(row['c'])}. Пустота названа в ответе:"
              " db_schema → info.collected=false")
check(n_cur > 0 or schema_rev != active_rev,
      "живая схема есть либо у активной ревизии, либо у предыдущей (иначе проверять нечего)",
      f"активная {active_rev}: строк {n_cur}, образец {schema_rev}")

env = facade.op_db_schema(limit=500)
op_names = {(r["database_name"], r["table_name"])
            for r in (env.get("result") or {}).get("tables") or []}
sql_names = {(r["database_name"], r["table_name"]) for r in real.execute(
    "SELECT database_name, table_name FROM db_live_table WHERE rev_id = ?",
    (active_rev,))}
check(op_names == sql_names,
      "db_schema(limit=500) совпал с прямым SQL по активной ревизии",
      f"операция {len(op_names)}, SQL {len(sql_names)}")'''


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    path = Path(args.root) / "tests" / "test_text_from_index.py"
    text = path.read_text(encoding="utf-8")
    start = text.find(OLD_BLOCK_START)
    end = text.find(OLD_BLOCK_END)
    if start < 0 or end < 0:
        raise SystemExit("блок раздела 13 не найден — правка не применена")
    end += len(OLD_BLOCK_END)
    print(f"заменяю блок {start}..{end} ({end - start} символов)")
    text = text[:start] + NEW_BLOCK + text[end:]
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"записано: {path} {path.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
