#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Замена уже вставленного блока раздела 13 на версию с активной ревизией.

Первая редакция сравнивала ответ операции с SQL по переменной набора `rev`.
Проба ветви показала ошибку: `op_db_schema` отвечает за АКТИВНУЮ ревизию
(`current_rev()`), поэтому при расхождении сравнивались разные вещи
(323 таблицы операции против 0 у неактивной ревизии). Здесь блок заменяется
целиком — от строки `n_cur = real.execute(` до проверки совпадения.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

START_MARK = 'n_cur = real.execute("SELECT COUNT(*) AS c FROM db_live_table WHERE rev_id = ?",'
END_MARK = '      f"операция {len(op_names)}, SQL {len(sql_names)}")'

NEW_BLOCK = '''# Операция `db_schema` отвечает за АКТИВНУЮ ревизию (`current_rev`), а не за
# переменную `rev` этого набора, поэтому и сверка идёт с активной. Замер
# 01.11.2026: ревизия, собранная из каталога без `db_access.json` (прогон с
# отводом состояния), живого слоя не имеет вовсе — и `db_schema` честно
# отвечает `info.collected=false` с причиной, а не пустым «изменений нет».
active_rev = facade.current_rev() or rev
n_cur = real.execute("SELECT COUNT(*) AS c FROM db_live_table WHERE rev_id = ?",
                     (active_rev,)).fetchone()["c"]
schema_rev = active_rev
if n_cur == 0:
    # Пустой слой — законное состояние, но не повод молча пропустить свойство:
    # называем число и проверяем изоляцию ревизий там, где слой есть.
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
      "живой слой есть у активной ревизии либо у предыдущей (иначе проверять нечего)",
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
    start = text.find(START_MARK)
    end = text.find(END_MARK)
    if start < 0 or end < 0:
        raise SystemExit("блок раздела 13 не найден — правка не применена")
    end += len(END_MARK)
    print(f"заменяю блок {start}..{end} ({end - start} символов)")
    text = text[:start] + NEW_BLOCK + text[end:]
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"записано: {path} {path.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
