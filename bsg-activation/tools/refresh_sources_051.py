# -*- coding: utf-8 -*-
"""Обновление таблицы источников для двух изменённых файлов выпуска 0.5.1.

Генератор `registry_line.py --write` освежает хэши только шести документов
реестра (README и переводы), поэтому строки `community/CHANGELOG.md` и
`community/CITATION.cff` приходится обновлять отдельно — иначе проверяльщик
поставки честно отказывает: «таблица описывает другое содержимое».

Меняется ОДИН столбец — «sha256 в дереве». Столбец «sha256 в публичном main»
описывает опубликованное, и до отправки он остаётся прежним; признак
«совпадает» поэтому остаётся «нет».
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
TABLE = ROOT / "docs" / "03_implementation" / "RELEASE-SOURCES.md"
TARGETS = ("community/CHANGELOG.md", "community/CITATION.cff")


def sha256_of(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    lines = TABLE.read_text(encoding="utf-8").split("\n")
    changed = 0
    for rel in TARGETS:
        digest = sha256_of(ROOT / rel)
        prefix = f"| {rel} |"
        hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
        if len(hits) != 1:
            raise SystemExit(f"{rel}: строк таблицы {len(hits)}, ожидалась одна")
        index = hits[0]
        cells = lines[index].split("|")
        # ячейки: ['', ' файл ', ' источник ', ' sha256 main ', ' sha256 дерево ', ' совпадает ', ' путь ', '']
        if len(cells) < 7:
            raise SystemExit(f"{rel}: строка таблицы не разобрана: {lines[index][:80]!r}")
        old = cells[4].strip()
        cells[4] = f" {digest} "
        lines[index] = "|".join(cells)
        print(f"  {rel}: sha256 в дереве {old[:12]}… -> {digest[:12]}…")
        changed += 1
    if changed == 0:
        print("нечего менять")
        return 0
    text = "\n".join(lines)
    TABLE.write_text(text, encoding="utf-8", newline="\n")
    data = TABLE.read_bytes()
    if data[:3] == b"\xef\xbb\xbf" or b"\r\n" in data:
        raise SystemExit("таблица записана с BOM или CRLF — нарушение кодировки")
    print(f"  записано: {TABLE.name} ({len(data)} байт, BOM=False CRLF=False)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
