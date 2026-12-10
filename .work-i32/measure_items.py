#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Замер слоя «строки списков» (этап И32, до правки).

Печатает по каждому из шести файлов: списки, их пункты, отступ, маркер,
защищённые части пункта (обрамлённый код, адрес ссылки, числа), строки
переноса. Ничего не проверяет и не меняет: это замер, а не проверка.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
BULLET = re.compile(r"^(?P<indent>[ \t]*)(?P<marker>[-*+]|\d+[.)])(?P<gap>[ \t]+)(?P<body>\S.*)$")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s")
CODE = re.compile(r"`[^`]+`")
NUMBER = re.compile(r"(?<!\d)\d+(?:[ \u00a0]\d{3})*(?:[.,]\d+)?(?!\d)")
LINK = re.compile(r"\]\(([^)]*)\)")


def scan(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    lists: list[dict] = []
    current: dict | None = None
    in_fence = False
    previous: dict | None = None  # пункт, к которому может относиться перенос
    for number, raw in enumerate(text.splitlines(), 1):
        if FENCE.match(raw):
            in_fence = not in_fence
            current = None
            previous = None
            continue
        if in_fence:
            continue
        if not raw.strip():
            current = None
            previous = None
            continue
        if HEADING.match(raw):
            current = None
            previous = None
            continue
        match = BULLET.match(raw)
        if match:
            marker = match.group("marker")
            ordered = marker[0].isdigit()
            if current is None:
                current = {"open": number, "ordered": ordered, "items": []}
                lists.append(current)
            current["items"].append({
                "line": number,
                "indent": len(match.group("indent").replace("\t", "    ")),
                "marker": marker,
                "body": match.group("body"),
                "continuation": [],
            })
            previous = current["items"][-1]
            continue
        # не пункт и не пустая строка: продолжение предыдущего пункта?
        if previous is not None and raw.startswith((" ", "\t")):
            previous["continuation"].append((number, raw.strip()))
            continue
        previous = None
        current = None
    return lists


def describe(item: dict) -> str:
    body = " ".join([item["body"]] + [part for _, part in item["continuation"]])
    code = CODE.findall(body)
    links = LINK.findall(body)
    numbers = NUMBER.findall(CODE.sub(" ", body.replace("](", " ")))
    flags = []
    if code:
        flags.append(f"код {code}")
    if links:
        flags.append(f"ссылка {links}")
    if numbers:
        flags.append(f"числа {numbers}")
    if item["continuation"]:
        flags.append(f"переносов {len(item['continuation'])}")
    return ", ".join(flags) if flags else "текст"


def main() -> int:
    states = json.loads((ROOT / "docs/03_implementation/translations.json")
                        .read_text(encoding="utf-8"))["states"]
    files = [("main", "README.md")] + [(item["language"], item["path"]) for item in states]
    total = 0
    for label, relative in files:
        lists = scan(ROOT / relative)
        items = sum(len(item["items"]) for item in lists)
        nested = sum(1 for group in lists for item in group["items"] if item["indent"] > 0)
        ordered = sum(len([i for i in group["items"] if i["marker"][0].isdigit()]) for group in lists)
        print(f"=== {label}: {relative} — списков {len(lists)}, пунктов {items}, "
              f"нумерованных {ordered}, с отступом {nested}")
        for order, group in enumerate(lists, 1):
            markers = "".join("N" if item["marker"][0].isdigit() else "B" for item in group["items"])
            print(f"  список {order} (строка {group['open']}): пунктов {len(group['items'])}, "
                  f"маркеры {markers}")
            for position, item in enumerate(group["items"], 1):
                print(f"    {position:2} стр.{item['line']:4} отступ {item['indent']:2} "
                      f"[{item['marker']}] {describe(item)}")
        total += items
    print(f"всего пунктов по шести файлам: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
