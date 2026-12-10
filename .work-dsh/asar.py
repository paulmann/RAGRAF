"""Read an Electron asar archive: list entries, extract by path. Read-only."""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

HEADER = 8  # 4-byte uint32 header-size-pickle + 4-byte uint32 pickle-size


def _read_header(path: Path) -> dict:
    with path.open("rb") as fh:
        head = fh.read(16)
        if len(head) < 16:
            raise SystemExit("too short")
        # [0:4] = 4, [4:8] = pickle size, [8:12] = json length, [12:16] = json size
        json_len = struct.unpack("<I", head[12:16])[0]
        raw = fh.read(json_len)
    return json.loads(raw.decode("utf-8"))


def walk(node: dict, prefix: str = ""):
    for name, meta in node.get("files", {}).items():
        full = f"{prefix}/{name}" if prefix else name
        if "files" in meta:
            yield from walk(meta, full)
        else:
            yield full, meta


def main() -> int:
    asar = Path(sys.argv[1])
    cmd = sys.argv[2]
    header = _read_header(asar)
    base = HEADER + struct.unpack("<I", asar.open("rb").read(16)[12:16])[0]
    if cmd == "list":
        pattern = sys.argv[3].lower() if len(sys.argv) > 3 else ""
        entries = [(full, m) for full, m in walk(header)]
        print(f"entries: {len(entries)}")
        for full, meta in entries:
            if pattern in full.lower():
                print(f"{meta.get('size', 0):>10} {full}")
    elif cmd == "cat":
        target = sys.argv[3].replace("\\", "/")
        for full, meta in walk(header):
            if full == target:
                with asar.open("rb") as fh:
                    fh.seek(base + int(meta["offset"]))
                    data = fh.read(int(meta["size"]))
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
                print(data.decode("utf-8", "replace"))
                return 0
        print("not found", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
