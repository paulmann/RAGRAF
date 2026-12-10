# -*- coding: utf-8 -*-
"""Ссылки в переводах README: какие относительные адреса не существуют в поставке.

Проверяется не «красиво ли написано», а факт: относительная ссылка обязана
указывать на файл живого дерева, иначе читатель перевода попадает в 404.

Запуск: python stage-i20/links.py [--root <дерево>] [--json <файл>]
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

FILES = [
    "README.md",
    "community/README.ru.md",
    "community/README.de.md",
    "community/README.es.md",
    "community/README.hi.md",
    "community/README.zh.md",
]

# [текст](цель) и [текст](<цель>) — без картинок ![..](..)
LINK = re.compile(r"(?<!!)\[[^\]\n]*\]\(([^)\n]+)\)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    ap.add_argument("--pub", help="дерево публикации: ссылки разрешаются от его корня и по именам поставки")
    ap.add_argument("--json")
    args = ap.parse_args()
    root = Path(args.root)
    # В поставке перевод лежит в корне репозитория под своим именем (README.de.md),
    # поэтому ссылки разрешаются от корня поставки, а не от community/.
    base = Path(args.pub) if args.pub else root

    report: dict[str, dict] = {}
    total_missing = 0
    for name in FILES:
        path = root / name
        if not path.is_file():
            report[name] = {"missing_file": True}
            continue
        text = path.read_text(encoding="utf-8")
        lines = text.split("\n")
        relative: list[tuple[int, str]] = []
        for i, line in enumerate(lines, start=1):
            for target in LINK.findall(line):
                target = target.strip()
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                relative.append((i, target))
        missing = []
        for lineno, target in relative:
            clean = target.split("#", 1)[0]
            if not clean:
                continue
            resolved = (base / clean).resolve()
            if not resolved.exists():
                missing.append({"line": lineno, "target": target})
        report[name] = {
            "relative_links": len(relative),
            "missing": missing,
        }
        total_missing += len(missing)
        print(f"=== {name}: относительных ссылок {len(relative)}, отсутствуют {len(missing)} ===")
        for item in missing:
            print(f"    {item['line']:>4}: {item['target']}")

    print(f"ИТОГО отсутствующих целей: {total_missing}")
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
