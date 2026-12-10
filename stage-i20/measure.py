# -*- coding: utf-8 -*-
"""Замер расхождения переводов README с основным README.md.

Считает по каждому файлу: строки, символы, число H2 и их заголовки, а также
встречаемость смысловых маркеров текущего продукта (брокер секретов, уровни
лицензии, снятые возможности, реестр дефектов) и чисел поверхности.

Запуск: python stage-i20/measure.py [--root <дерево>] [--json <файл>]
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

MARKERS = {
    "broker": r"(?i)secret[- ]?broker|secret_broker|брокер",
    "pro_tier": r"(?i)\bPro\b|уровень\s+Pro",
    "enterprise": r"(?i)\bEnterprise\b",
    "editions": r"(?i)edition_baseline|Community\s*/|издани|editions?",
    "connectors": r"(?i)\bconnectors\b|\bконнектор",
    "fleet": r"(?i)\bfleet\b",
    "license_word": r"(?i)licen[cs]|лиценз",
    "eula": r"(?i)\bEULA\b",
    "defects_doc": r"DEFECTS\.md",
}

NUMBERS = ["54", "61", "50", "21", "67", "52527", "52 527", "38", "40", "39"]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    ap.add_argument("--json")
    ap.add_argument("--compare", help="каталог опубликованного дерева для сверки")
    args = ap.parse_args()
    root = Path(args.root)

    out: dict[str, dict] = {}
    for name in FILES:
        path = root / name
        if not path.is_file():
            out[name] = {"missing": True}
            continue
        text = read(path)
        lines = text.split("\n")
        h2 = [(i + 1, ln[3:].strip()) for i, ln in enumerate(lines) if ln.startswith("## ")]
        body = "\n".join(lines)
        counts = {key: len(re.findall(rx, body)) for key, rx in MARKERS.items()}
        nums = {n: body.count(n) for n in NUMBERS}
        out[name] = {
            "lines": len(lines),
            "chars": len(text),
            "h2_count": len(h2),
            "h2": h2,
            "markers": counts,
            "numbers": nums,
            "crlf": "\r\n" in text,
        }

    for name, info in out.items():
        print(f"=== {name} ===")
        if info.get("missing"):
            print("  НЕТ ФАЙЛА")
            continue
        print(f"  строк {info['lines']}, символов {info['chars']}, H2 {info['h2_count']}, CRLF={info['crlf']}")
        print("  маркеры: " + ", ".join(f"{k}={v}" for k, v in info["markers"].items()))
        print("  числа:   " + ", ".join(f"{k}={v}" for k, v in info["numbers"].items() if v))
        for lineno, title in info["h2"]:
            print(f"    {lineno:>4}: {title}")

    if args.compare:
        pub = Path(args.compare)
        print("=== сверка с публикацией ===")
        for name in FILES:
            p = pub / Path(name).name if name != "README.md" else pub / "README.md"
            local = root / name
            if not p.is_file() or not local.is_file():
                print(f"  {name}: нет файла для сверки")
                continue
            same = p.read_bytes() == local.read_bytes()
            print(f"  {name}: {'совпадает' if same else 'РАСХОДИТСЯ'} с {p.name}")

    if args.json:
        Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
