# -*- coding: utf-8 -*-
"""Реестр объявленных ссылок `tools/check_line_refs.py`: убрать две устаревшие.

Измерено (этап И20): реестр объявлений называл `community/README.ru.md:429` и
`:431` как ссылки, которые «фиксируют дефект в публикуемом снимке». Документ
`RELEASE-SOURCES.md` эти ссылки больше не содержит (строка таблицы теперь
называет файл и этап без номера строки), поэтому проверка видит ровно две
устаревшие объявления и падает кодом 1.

Объявление удаляется, а не переписывается: ссылки на прежнюю редакцию больше нет,
и держать её в реестре значило бы объявлять то, чего в документе не существует.

Запуск: python stage-i20/patch_line_refs.py [--apply]
"""
from __future__ import annotations

import argparse
from pathlib import Path

TOOL = Path(r"C:\AutoClaw\RAGRAF\tools\check_line_refs.py")
BACKUP = Path(r"C:\AutoClaw\RAGRAF\.ragraf\backup-i20")

STALE = (
    '    dict(doc="docs/03_implementation/RELEASE-SOURCES.md", '
    'ref="community/README.ru.md:429", key="C"),',
    '    dict(doc="docs/03_implementation/RELEASE-SOURCES.md", '
    'ref="community/README.ru.md:431", key="C"),',
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    text = TOOL.read_text(encoding="utf-8")
    lines = text.split("\n")
    present = [line for line in lines if line in STALE]
    print(f"найдено устаревших объявлений: {len(present)}")
    if len(present) != len(STALE):
        print("нечего удалять или состав расходится — правка не выполнена")
        return 0 if not present else 1
    if not args.apply:
        print("репетиция: файл не записан (нужен --apply)")
        return 0

    kept = [line for line in lines if line not in STALE]
    BACKUP.mkdir(parents=True, exist_ok=True)
    (BACKUP / "tools_check_line_refs.py.bak-20261027-i20").write_bytes(text.encode("utf-8"))
    TOOL.write_bytes("\n".join(kept).encode("utf-8"))
    print(f"записано: строк {len(lines)} → {len(kept)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
