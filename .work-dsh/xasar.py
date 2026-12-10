"""Extract selected directories from an asar archive (read-only on the archive)."""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path


def read_header(path: Path):
    with path.open("rb") as fh:
        head = fh.read(16)
        json_len = struct.unpack("<I", head[12:16])[0]
        raw = fh.read(json_len)
    return json.loads(raw.decode("utf-8")), 8 + struct.unpack("<I", head[4:8])[0]


def walk(node: dict, prefix: str = ""):
    for name, meta in node.get("files", {}).items():
        full = f"{prefix}/{name}" if prefix else name
        if "files" in meta:
            yield from walk(meta, full)
        else:
            yield full, meta


def main() -> int:
    asar = Path(sys.argv[1])
    outdir = Path(sys.argv[2])
    wanted = sys.argv[3:]
    header, base = read_header(asar)
    n = 0
    with asar.open("rb") as fh:
        for full, meta in walk(header):
            if not any(full.startswith(w) for w in wanted):
                continue
            dest = outdir / full
            dest.parent.mkdir(parents=True, exist_ok=True)
            fh.seek(base + int(meta["offset"]))
            dest.write_bytes(fh.read(int(meta["size"])))
            n += 1
    print(f"extracted {n} files to {outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

