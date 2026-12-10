# -*- coding: utf-8 -*-
"""Что именно должна содержать полная китайская версия: контракт из README.md."""
from __future__ import annotations

import posixpath
import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
LINK = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]+)\)")
REMOTE = ("http://", "https://", "mailto:", "#", "ftp://")
FENCE = re.compile(r"^\s*(```|~~~)")


def relative_targets(text: str) -> list[tuple[int, str]]:
    found = []
    for index, line in enumerate(text.splitlines(), 1):
        for target in LINK.findall(line):
            target = target.strip()
            if target.lower().startswith(REMOTE):
                continue
            found.append((index, target))
    return found


def profile(lines: list[str]) -> list[tuple[int, int]]:
    result = []
    started = False
    current = [0, 0]
    in_fence = False
    for line in lines:
        if line.startswith("## "):
            if started:
                result.append((current[0], current[1]))
            started = True
            current = [0, 0]
            continue
        if not started:
            continue
        if FENCE.match(line):
            if not in_fence:
                current[0] += 1
            in_fence = not in_fence
            continue
        if line.startswith("|"):
            current[1] += 1
    if started:
        result.append((current[0], current[1]))
    return result


def delivered() -> set[str]:
    sys.path.insert(0, str(ROOT / "tools" / "release"))
    import relcommon as rel  # noqa: PLC0415

    manifest = rel.load_manifest(ROOT / "tools" / "release" / "manifest.toml", ROOT)
    plan = rel.collect(ROOT, manifest)
    return set(plan.files)


def resolve(target: str, have: set[str]) -> bool:
    clean = target.split("#", 1)[0].strip().strip("<>").strip()
    if not clean:
        return True
    clean = posixpath.normpath(clean.replace("\\", "/"))
    if clean.startswith("..") or clean.startswith("/"):
        return False
    if clean in have:
        return True
    prefix = clean.rstrip("/") + "/"
    return any(path.startswith(prefix) for path in have)


def main() -> int:
    main_text = (ROOT / "README.md").read_text(encoding="utf-8")
    lines = main_text.splitlines()
    print("=== профиль README.md (блоков, строк таблиц) ===")
    print(profile(lines))
    print("разделов ##:", sum(1 for l in lines if l.startswith("## ")),
          "подразделов ###:", sum(1 for l in lines if l.startswith("### ")))
    print()
    print("=== заголовки README.md ===")
    for index, line in enumerate(lines, 1):
        if line.startswith("## ") or line.startswith("### "):
            print(f"{index}: {line}")
    print()
    own = "README.zh.md"
    required = []
    for index, target in relative_targets(main_text):
        base = target.split("#", 1)[0].strip()
        if base == own:
            continue
        if base not in required:
            required.append(base)
    print(f"=== обязательные относительные цели ({len(required)}) ===")
    have = delivered()
    for target in required:
        print(f"  {target:55s} в поставке: {resolve(target, have)}")
    print()
    print("=== все относительные цели README.md с номерами строк ===")
    for index, target in relative_targets(main_text):
        print(f"  {index}: {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
