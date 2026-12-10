"""Список содержимого app.asar без распаковки: читаем только заголовок (JSON-дерево).

Формат asar: [uint32 = 4][uint32 = размер заголовка][JSON заголовка][выравнивание].
Полезная нагрузка файлов лежит после заголовка, её не читаем.
"""
from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path

ASAR = Path(sys.argv[1])
PATTERN = re.compile(sys.argv[2]) if len(sys.argv) > 2 else None

with ASAR.open("rb") as fh:
    head = fh.read(16)
    pickled = struct.unpack("<I", head[4:8])[0]      # размер pickle-блока с заголовком
    json_len = pickled - 4                          # сам JSON на 4 байта короче
    fh.seek(16)                                     # заголовок строки начинается с 16
    blob = fh.read(json_len)
header, _end = json.JSONDecoder().raw_decode(blob.decode("utf-8"))

paths: list[str] = []


def walk(node: dict, prefix: str) -> None:
    for name, meta in (node.get("files") or {}).items():
        path = f"{prefix}{name}"
        if "files" in meta:
            walk(meta, path + "/")
        else:
            paths.append(path)


walk(header, "")
print(f"всего файлов в asar: {len(paths)}")
if PATTERN:
    hits = [p for p in paths if PATTERN.search(p)]
    print(f"совпало с {PATTERN.pattern}: {len(hits)}")
    for p in hits[:400]:
        print("  " + p)
