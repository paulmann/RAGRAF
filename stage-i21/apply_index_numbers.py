# -*- coding: utf-8 -*-
"""Этап И21, шаг 5: числа собственного индекса после переиндексации.

Переиндексация (rev-0379) сдвинула числа: 858 → 859 файлов, 5 130 → 5 143 узла,
67 413 → 67 626 рёбер. Гейт публикации сверяет README с АКТИВНОЙ записью ревизии,
поэтому числа обязаны быть обновлены; зеркало `README.ru.md` — вместе с README.md,
иначе 33-я проверка падает на равенстве.

Четыре частичных перевода называют тот же снимок. Они обновлены ТОЛЬКО в этих
числах и в идентификаторе записи: шапка, структура и текст не меняются. Это
названо в отчёте как единственная правка содержимого переводов на этом этапе —
оставить их с прежней записью значило бы создать ровно то молчаливое
расхождение, которое этап и закрывает.

Запуск: python stage-i21/apply_index_numbers.py --root <дерево> [--dry]
"""
from __future__ import annotations

import argparse
from pathlib import Path

OLD_REV = "rev-0377"
NEW_REV = "rev-0379"
OLD_NUMBERS = ("858", "5 130", "67 413")
NEW_NUMBERS = ("859", "5 143", "67 626")

FILES = {
    "README.md": [
        ("`rev-0377` от 27.10.2026", "`rev-0379` от 27.10.2026"),
        ("858 файлов, 5 130 узлов и 67 413 рёбер", "859 файлов, 5 143 узла и 67 626 рёбер"),
    ],
    "community/README.ru.md": [
        ("`rev-0377` от 27.10.2026", "`rev-0379` от 27.10.2026"),
        ("858 файлов, 5 130 узлов и 67 413 рёбер", "859 файлов, 5 143 узла и 67 626 рёбер"),
    ],
    "community/README.de.md": [
        ("`rev-0377` (27.10.2026)", "`rev-0379` (27.10.2026)"),
        ("858 Dateien, 5 130 Knoten, 67 413 Kanten", "859 Dateien, 5 143 Knoten, 67 626 Kanten"),
    ],
    "community/README.es.md": [
        ("`rev-0377` (27.10.2026)", "`rev-0379` (27.10.2026)"),
        ("858 archivos, 5 130 nodos, 67 413 aristas", "859 archivos, 5 143 nodos, 67 626 aristas"),
    ],
    "community/README.hi.md": [
        ("`rev-0377` (27.10.2026)", "`rev-0379` (27.10.2026)"),
        ("858 फ़ाइलें, 5 130 नोड, 67 413 किनारे", "859 फ़ाइलें, 5 143 नोड, 67 626 किनारे"),
    ],
    "community/README.zh.md": [
        ("`rev-0377`（2026-10-27）", "`rev-0379`（2026-10-27）"),
        ("858 个文件、5 130 个节点、67 413 条边", "859 个文件、5 143 个节点、67 626 条边"),
    ],
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    root = Path(args.root)

    problems = 0
    for name, pairs in FILES.items():
        path = root / name
        text = path.read_text(encoding="utf-8")
        original = text
        for old, new in pairs:
            count = text.count(old)
            if count != 1:
                print(f"ОТКАЗ: {name}: место найдено {count} раз: {old[:50]!r}")
                problems += 1
                continue
            text = text.replace(old, new, 1)
        if text != original and not args.dry:
            path.write_bytes(text.encode("utf-8"))
        left = sum(text.count(item) for item in OLD_NUMBERS)
        print(f"{name}: {'обновлено' if text != original else 'без изменений'}, "
              f"прежних чисел осталось {left}")
        if left:
            problems += 1
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
