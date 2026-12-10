# -*- coding: utf-8 -*-
"""Числа собственного индекса в README и переводах — из активной записи ревизии.

Измеренная причина (этап И20): после правки документов корпус пересобрался и
активная запись стала `rev-0377` с 67 413 рёбер вместо 67 428 при `rev-0376`.
README и переводы продолжали называть прежнее значение, то есть описывали
прошлую ревизию как текущую — ровно тот дефект, ради которого этап и делался.

Скрипт правит ОДНО место на файл и падает, если вхождений не ровно одно:
так «обновление чисел» не превращается в слепую замену по всему тексту.
Русское зеркало (`community/README.ru.md`) не правится здесь — оно
пересобирается из `README.md` (patch_translations.py --ru-only).

Запуск: python stage-i20/refresh_numbers.py --rev rev-0377 --edges 67 413 [--apply]
"""
from __future__ import annotations

import argparse
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
BACKUP = ROOT / ".ragraf/backup-i20"

OLD_PAREN = "(сверены 26.10.2026; размеры индекса совпадают с активной записью ревизии)"
TRANSLATIONS = ("de", "es", "hi", "zh")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rev", required=True)
    parser.add_argument("--edges", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    edits: list[tuple[Path, str, str]] = []

    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    if text.count(OLD_PAREN) != 1:
        raise SystemExit(f"README.md: ожидалось одно вхождение «{OLD_PAREN}», "
                         f"найдено {text.count(OLD_PAREN)}")
    new_paren = f"(сверены 26.10.2026; размеры индекса — по записи `{args.rev}` от 27.10.2026)"
    edits.append((readme, OLD_PAREN, new_paren))

    for lang in TRANSLATIONS:
        path = ROOT / f"community/README.{lang}.md"
        text = path.read_text(encoding="utf-8")
        # ревизия: одна на файл; число рёбер: одна на файл
        pending = [
            ("rev-0376", args.rev),
            ("67 428", args.edges),
        ]
        for old, new in pending:
            if text.count(old) != 1:
                raise SystemExit(f"{path.name}: ожидалось одно вхождение {old!r}, "
                                 f"найдено {text.count(old)}")
            edits.append((path, old, new))

    for path, old, new in edits:
        print(f"{path.name}: {old[:44]!r} → {new[:52]!r}")

    if not args.apply:
        print("репетиция: файлы не записаны (нужен --apply)")
        return 0

    BACKUP.mkdir(parents=True, exist_ok=True)
    done: set[Path] = set()
    for path, old, new in edits:
        if path not in done:
            (BACKUP / f"{path.name}.bak-20261027-i20c").write_bytes(path.read_bytes())
            done.add(path)
        text = path.read_text(encoding="utf-8")
        path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
    print(f"записано файлов: {len(done)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
