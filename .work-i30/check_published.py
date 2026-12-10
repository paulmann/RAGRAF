#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка опубликованного дерева: контрольные суммы и три проверки документов."""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

TREE = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
LIVE = Path(r"C:\AutoClaw\RAGRAF")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    sums = TREE / "checksums.sha256"
    rows = [line.split("  ", 1) for line in sums.read_text(encoding="utf-8").splitlines() if line.strip()]
    missing, wrong = [], []
    for digest, name in rows:
        path = TREE / name
        if not path.is_file():
            missing.append(name)
            continue
        actual = sha(path)
        if actual != digest:
            wrong.append(f"{name}: {digest[:12]}… против {actual[:12]}…")
    print(f"checksums: строк {len(rows)}, нет файлов {len(missing)}, хэш не совпал {len(wrong)}")
    for item in missing[:5]:
        print(f"  нет: {item}")
    for item in wrong[:5]:
        print(f"  не совпал: {item}")

    for tool in ("tools/check_command_blocks.py", "tools/check_document_addresses.py",
                 "tools/check_translations.py", "tools/check_glossary.py",
                 "tools/check_prose_profile.py"):
        target = TREE / tool
        if not target.is_file():
            target = LIVE / tool
        done = subprocess.run([sys.executable, str(target), "--root", str(TREE)],
                              capture_output=True, text=True, encoding="utf-8")
        tail = [line for line in (done.stdout or "").splitlines()
                if line.startswith(("осмотрено:", "нарушений:", "FAIL:"))]
        print(f"{tool}: код {done.returncode}; " + " | ".join(tail[:3]))
    return 0 if not missing and not wrong else 1


if __name__ == "__main__":
    sys.exit(main())
