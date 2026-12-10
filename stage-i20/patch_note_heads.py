# -*- coding: utf-8 -*-
"""Записка И20 называет ОБЕ головы: правка переводов и правка чисел.

Причина: этап ушёл двумя коммитами документов (`e97ff8c` — переводы, `d217aec` —
числа собственного индекса по записи `rev-0377`). Записка называла только первую,
и читатель не связал бы её с головой сверки в заголовке раздела.

Запуск: python stage-i20/patch_note_heads.py [--apply]
"""
from __future__ import annotations

import argparse
from pathlib import Path

DOC = Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\RELEASE-SOURCES.md")
BACKUP = Path(r"C:\AutoClaw\RAGRAF\.ragraf\backup-i20")

OLD = ("> Отправлено без тега: голова `e97ff8c`, это правка документов, а не выпуск версии.\n"
       "> Таблица ниже пересчитана на этой голове.")
NEW = ("> Отправлено без тега, двумя правками документов: `e97ff8c` — сами переводы,\n"
       "> `d217aec` — числа собственного индекса по записи `rev-0377` (пересборка корпуса\n"
       "> после правки документов сдвинула число рёбер: 67 428 → 67 413). Выпуск версии не\n"
       "> объявлялся; таблица ниже пересчитана на голове `d217aec`.")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    text = DOC.read_text(encoding="utf-8")
    if "\r\n" in text:
        raise SystemExit("документ с CRLF — правка запрещена")
    count = text.count(OLD)
    print(f"вхождений прежней формулировки: {count}")
    if count == 0:
        print("уже применено" if NEW in text else "не найдено ни старой, ни новой — стоп")
        return 0
    if count != 1:
        raise SystemExit("ожидалось одно вхождение")

    updated = text.replace(OLD, NEW, 1)
    print(f"байт {len(text)} → {len(updated)}")
    if not args.apply:
        print("репетиция: файл не записан")
        return 0
    BACKUP.mkdir(parents=True, exist_ok=True)
    (BACKUP / "RELEASE-SOURCES.md.bak-20261027-i20c").write_bytes(text.encode("utf-8"))
    DOC.write_bytes(updated.encode("utf-8"))
    print("записано")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
