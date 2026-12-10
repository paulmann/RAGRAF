# -*- coding: utf-8 -*-
"""Сверка обвязки поставки с опубликованным деревом (этап И19).

Сравнивает каждый файл `community/**` с его копией в опубликованном `main`:
путь в поставке берётся из последнего столбца таблицы `RELEASE-SOURCES.md`,
хэши считаются по фактическим байтам, а не по записи в таблице.

Запуск: python compare_pub.py <каталог распакованного main>
Код возврата: 0 — расхождений нет, 1 — есть.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
DOC = REPO / "docs/03_implementation/RELEASE-SOURCES.md"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(text: str) -> list[list[str]]:
    out = []
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 6 and cells[0].startswith("community/"):
            out.append(cells)
    return out


def main() -> int:
    pub = Path(sys.argv[1])
    table = rows(DOC.read_text(encoding="utf-8"))
    bad = 0
    print(f"строк в таблице: {len(table)}; опубликованных файлов: {sum(1 for p in pub.rglob('*') if p.is_file())}")
    print(f"{'файл дерева':45} {'путь в поставке':28} {'дерево':10} {'main':10} вердикт")
    for cells in table:
        rel, published = cells[0], cells[5]
        tree_path = REPO / rel
        pub_path = pub / published
        tree_hash = digest(tree_path) if tree_path.is_file() else None
        pub_hash = digest(pub_path) if pub_path.is_file() else None
        if tree_hash is None:
            verdict = "НЕТ ФАЙЛА В ДЕРЕВЕ"
        elif pub_hash is None:
            verdict = "НЕТ В MAIN"
        elif tree_hash == pub_hash:
            verdict = "совпадает"
        else:
            verdict = "РАСХОЖДЕНИЕ"
        if verdict != "совпадает":
            bad += 1
        print(f"{rel:45} {published:28} {(tree_hash or '-')[:10]:10} {(pub_hash or '-')[:10]:10} {verdict}")
    print(f"\nрасхождений: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
