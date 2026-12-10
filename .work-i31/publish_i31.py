#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Заменить рабочее дерево клона сборкой, сохранив `.git`.

Порядок (правило 0.0): сначала песочница с приманками, потом боевой прогон.
Песочница проверяет три свойства: `.git` уцелел, приманка вне `.git` убрана
(зеркало, а не слияние), вложенные каталоги скопированы.

Запуск:
    python publish_i31.py --rehearse
    python publish_i31.py --run <сборка> <клон>
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

SANDBOX = Path(r"C:\AutoClaw\RAGRAF-sandbox-i31-publish")


def mirror(source: Path, target: Path) -> tuple[int, int]:
    """Скопировать source в target, убрав всё, кроме `.git` на верхнем уровне."""
    removed = 0
    for entry in target.iterdir():
        if entry.name == ".git":
            continue
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()
        removed += 1
    copied = 0
    for path in source.rglob("*"):
        relative = path.relative_to(source)
        destination = target / relative
        if path.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
            copied += 1
    return removed, copied


def rehearse() -> int:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    source = SANDBOX / "build"
    target = SANDBOX / "clone"
    (source / "docs" / "sub").mkdir(parents=True)
    (source / "README.md").write_text("новое\n", encoding="utf-8", newline="\n")
    (source / "docs" / "sub" / "deep.md").write_text("глубоко\n", encoding="utf-8", newline="\n")
    (target / ".git").mkdir(parents=True)
    (target / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (target / "README.md").write_text("старое\n", encoding="utf-8", newline="\n")
    (target / "приманка.txt").write_text("не должна исчезнуть из песочницы незаметно\n",
                                         encoding="utf-8")
    (target / "stale").mkdir()
    (target / "stale" / "old.md").write_text("старое\n", encoding="utf-8")

    removed, copied = mirror(source, target)

    problems: list[str] = []
    if not (target / ".git" / "HEAD").is_file():
        problems.append("каталог .git не уцелел")
    if (target / "приманка.txt").exists():
        problems.append("приманка не убрана — это слияние, а не зеркало")
    if (target / "stale").exists():
        problems.append("устаревший каталог не убран")
    if (target / "README.md").read_text(encoding="utf-8") != "новое\n":
        problems.append("файл не заменён содержимым сборки")
    if not (target / "docs" / "sub" / "deep.md").is_file():
        problems.append("вложенный каталог не скопирован")
    print(f"песочница: убрано {removed}, скопировано {copied}")
    if problems:
        for problem in problems:
            print(f"  провал: {problem}")
        return 1
    print("песочница: .git цел, приманка убрана, вложенность скопирована — 5 свойств из 5")
    return 0


def main(argv: list[str]) -> int:
    if "--rehearse" in argv:
        return rehearse()
    if "--run" not in argv:
        print("укажите --rehearse или --run <сборка> <клон>")
        return 2
    paths = [item for item in argv if not item.startswith("--")]
    if len(paths) != 2:
        print("нужны два пути: <сборка> <клон>")
        return 2
    source, target = Path(paths[0]), Path(paths[1])
    if not (target / ".git").is_dir():
        print(f"{target}: нет .git — это не клон")
        return 2
    for marker in ("src", "tools"):
        if not (source / marker).is_dir():
            print(f"{source}: нет каталога {marker} — похоже, это не сборка")
            return 2
    removed, copied = mirror(source, target)
    print(f"клон {target}: убрано {removed} записей, скопировано {copied} файлов, .git сохранён")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
