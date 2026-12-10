# -*- coding: utf-8 -*-
"""Правки выпуска 0.5.2: исправленный пусковой файл активации.

Дефект найден приёмкой уже ОПУБЛИКОВАННОЙ 0.5.1: `.bat` без аргументов печатал
«[OK] activation finished», не выполнив ни одной команды. История не переписывается,
поэтому исправление едет отдельным выпуском.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

SECTION = """## [0.5.2] — 2026-10-30

### Fixed — пусковой файл активации ничего не делал при двойном клике

- **`Activate-RAGRAF.bat` без аргументов не выполнял ни одной команды** и при этом
  печатал `[OK] activation finished, edition is active`. Причина — вложенное условие
  `if not "%~1"=="" if exist "%~1" ( … ) else ( … )`: `else` привязывается к
  ВНУТРЕННЕМУ `if`, поэтому при отсутствии аргументов не срабатывала ни одна ветвь, а
  код возврата оставался нулевым. Замер 30.10.2026 на копии поставки: `bat` печатал
  «[OK]», а `ragraf edition` отвечал `community`, 6 возможностей — то есть ровно
  молчаливый отказ, который комплект и должен был исключить.
- **Исправление:** имя перетащенного файла собирается в переменную `DROP`, ветвление
  идёт по `if defined DROP`. Проверено в четырёх режимах на копии поставки: без
  аргументов (активация), `--status`, лицензия аргументом (перетаскивание),
  `--request`. Метки и `goto` не используются намеренно: договор проекта держит все
  файлы поставки в LF, а в LF-батниках ломаются именно метки и `goto`.
- **Код возврата теперь приходит от скрипта активации**, а не от последней команды,
  которая ничего не сделала: `0` — издание действует, иначе bat печатает `[FAIL]`.

"""


def rewrite(path: pathlib.Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"{path.name}: ожидалось 1 вхождение, найдено {count}: {old[:50]!r}")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"  {path.name}: записано")


def main() -> int:
    print("правки 0.5.2:")
    rewrite(ROOT / "src" / "ragraf" / "__init__.py", [
        ('__version__ = "0.5.1"', '__version__ = "0.5.2"'),
    ])
    rewrite(ROOT / "community" / "CITATION.cff", [
        ('version: "0.5.1"', 'version: "0.5.2"'),
        ('date-released: "2026-10-30"', 'date-released: "2026-10-30"'),
    ])
    rewrite(ROOT / "community" / "CHANGELOG.md", [
        ("## [0.5.1] — 2026-10-30", SECTION + "## [0.5.1] — 2026-10-30"),
    ])
    for rel in ("src/ragraf/__init__.py", "community/CITATION.cff", "community/CHANGELOG.md"):
        data = (ROOT / rel).read_bytes()
        if data[:3] == b"\xef\xbb\xbf" or b"\r\n" in data:
            raise SystemExit(f"{rel}: BOM или CRLF — нарушение кодировки")
    print("кодировки: чисто")
    return 0


if __name__ == "__main__":
    sys.exit(main())
