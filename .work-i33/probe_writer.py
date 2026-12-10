"""Кто пишет в живой catalog/catalog.json при изоляции: точечная проверка набора.

Запускает набор так же, как раннер (env RAGRAF_CATALOG_DIR = свой каталог),
и печатает, изменился ли живой файл. Затем то же без переменной.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
LIVE = REPO / "catalog"
FILES = ("catalog.json", "registry_history.jsonl", "settings.json")


def snap() -> dict[str, str]:
    out = {}
    for name in FILES:
        p = LIVE / name
        out[name] = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "-"
    return out


def run(suite: str, isolate: bool) -> None:
    before = snap()
    env = dict(os.environ)
    state = None
    if isolate:
        state = Path(tempfile.mkdtemp(prefix="probe-state-"))
        for name in FILES:
            if (LIVE / name).exists():
                shutil.copy2(LIVE / name, state / name)
        env["RAGRAF_CATALOG_DIR"] = str(state)
    proc = subprocess.run([sys.executable, str(REPO / "tests" / suite)], cwd=str(REPO),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=900, env=env)
    after = snap()
    changed = [k for k in FILES if before[k] != after[k]]
    tail = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()][-1:] or [""]
    print(f"{suite:32} isolate={isolate!s:5} exit={proc.returncode} "
          f"changed={changed or 'нет'} | {tail[0][:70]}")
    if state:
        shutil.rmtree(state, ignore_errors=True)


for name in sys.argv[1:]:
    run(name, True)
    run(name, False)
