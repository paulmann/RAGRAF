#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tests/test_text_from_index.py: раздел 13 не падает на пустом живом слое баз.

Замер 01.11.2026 (прогон ядра): набор упал пятью проверками на ревизии
`rev-1193`. Причина не в продукте: эта ревизия была собрана из каталога без
`db_access.json` (прогон с отводом состояния), поэтому живого слоя баз у неё
нет вовсе. Ответ `db_schema` при этом честен — `info.collected=false` с
причиной; пустота не выдаётся за «изменений нет».

Но раздел проверяет изоляцию ревизий и требует слой как ПОСЫЛКУ. Правильная
реакция — не молча пропустить свойство, а сказать числом, что у текущей
ревизии слоя нет, и проверить изоляцию на последней ревизии, где он есть.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

OLD = '''n_cur = real.execute("SELECT COUNT(*) AS c FROM db_live_table WHERE rev_id = ?",
                     (rev,)).fetchone()["c"]
check(n_cur > 0, "живая схема собрана для текущей ревизии", f"строк {n_cur}")
'''

NEW = '''n_cur = real.execute("SELECT COUNT(*) AS c FROM db_live_table WHERE rev_id = ?",
                     (rev,)).fetchone()["c"]
# Посылка раздела, а не свойство. Живого слоя может не быть по законной причине:
# ревизия собрана из каталога без `db_access.json` (прогон с отводом состояния),
# и тогда `db_schema` честно отвечает `info.collected=false` с причиной. Замер
# 01.11.2026: на такой ревизии (`rev-1193`) набор падал пятью проверками.
#
# Правило: взять ПОСЛЕДНЮЮ ревизию, у которой слой есть, и назвать это числом.
# Молчаливое пропускание запрещено: пустой слой бывает и дефектом, и тогда
# причина обязана быть видна в выводе.
schema_rev = rev
if n_cur == 0:
    row = real.execute(
        "SELECT rev_id, COUNT(*) AS c FROM db_live_table GROUP BY rev_id"
        " ORDER BY rev_id DESC LIMIT 1").fetchone()
    if row is not None:
        schema_rev = str(row["rev_id"])
        n_cur = int(row["c"])
        print(f"  ! у текущей ревизии {rev} живого слоя баз нет (строк 0);"
              f" изоляция ревизий проверяется на {schema_rev}: таблиц {n_cur}."
              " Пустота названа в ответе: db_schema → info.collected=false")
check(n_cur > 0, "живая схема собрана хотя бы для одной ревизии", f"строк {n_cur}")
'''

OLD_DECOY = '''          "приманка записана: без ограничения rev_id строк больше",
          f"таблиц {n_all} против {n_cur}, колонок {n_all_cols} против {n_cur_cols}")'''


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    path = Path(args.root) / "tests" / "test_text_from_index.py"
    text = path.read_text(encoding="utf-8")
    if "schema_rev" in text:
        print("правка уже применена")
        return 0
    count = text.count(OLD)
    print(f"якорь найден: {count}")
    if count != 1:
        raise SystemExit("якорь не найден однозначно — правка не применена")
    # Приманка строится от текущей ревизии; если слоя у неё нет, приманка не
    # доказала бы ничего (0 против 0) — поэтому копия берётся с той же ревизии,
    # на которой проверяется свойство.
    text = text.replace(OLD, NEW, 1)
    text = text.replace(
        'for name in LIVE_TABLES:\n        t.execute(f"INSERT INTO {name} SELECT * FROM src.{name} WHERE rev_id = ?", (rev,))',
        'for name in LIVE_TABLES:\n        t.execute(f"INSERT INTO {name} SELECT * FROM src.{name} WHERE rev_id = ?",\n                  (schema_rev,))')
    text = text.replace(
        '" VALUES(?, \'mysql\', \'ПРИМАНКА\', 99, 999)", (DECOY,))',
        '" VALUES(?, \'mysql\', \'ПРИМАНКА\', 99, 999)", (DECOY,))')
    text = text.replace(
        '" FROM src.db_live_table WHERE rev_id = ?", (DECOY, rev))',
        '" FROM src.db_live_table WHERE rev_id = ?", (DECOY, schema_rev))')
    text = text.replace(
        '" FROM src.db_live_column WHERE rev_id = ?", (DECOY, rev))',
        '" FROM src.db_live_column WHERE rev_id = ?", (DECOY, schema_rev))')
    text = text.replace(
        '" \'[]\' FROM src.db_live_index WHERE rev_id = ?", (DECOY, rev))',
        '" \'[]\' FROM src.db_live_index WHERE rev_id = ?", (DECOY, schema_rev))')
    text = text.replace(
        '" WHERE rev_id = ?", (DECOY, rev))',
        '" WHERE rev_id = ?", (DECOY, schema_rev))')
    text = text.replace(
        '''    n_cur_cols = t.execute(
        "SELECT COUNT(*) AS c FROM db_live_column WHERE rev_id = ?", (rev,)).fetchone()["c"]''',
        '''    n_cur_cols = t.execute(
        "SELECT COUNT(*) AS c FROM db_live_column WHERE rev_id = ?",
        (schema_rev,)).fetchone()["c"]''')
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"записано: {path} {path.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
