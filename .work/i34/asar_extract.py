"""Извлечение одного файла из app.asar по пути внутри архива.

Заголовок asar: [uint32][uint32 = размер pickle][JSON][выравнивание 4].
Байты файлов лежат после заголовка: base = 8 + размер pickle; поле offset
в заголовке отсчитывается от base.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

asar = Path(sys.argv[1])
want = sys.argv[2].replace("\\", "/")
out = Path(sys.argv[3]) if len(sys.argv) > 3 else None

with asar.open("rb") as fh:
    head = fh.read(16)
    pickled = struct.unpack("<I", head[4:8])[0]
    fh.seek(16)
    blob = fh.read(pickled - 4)
header, _ = json.JSONDecoder().raw_decode(blob.decode("utf-8"))
base = 8 + pickled

node = header
for part in want.split("/"):
    node = (node.get("files") or {}).get(part)
    if node is None:
        raise SystemExit(f"нет такого пути: {want}")
if "files" in node:
    names = sorted(node["files"])[:40]
    raise SystemExit(f"это каталог, внутри: {names}")

offset = int(node["offset"])
size = int(node["size"])
with asar.open("rb") as fh:
    fh.seek(base + offset)
    data = fh.read(size)

if out:
    out.write_bytes(data)
    print(f"извлечено {len(data)} Б → {out}")
else:
    sys.stdout.write(data.decode("utf-8", "replace"))
