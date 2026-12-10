"""Красная проба: остаток прошлого прогона в ~/_ragraf_ensure_probe даёт 3/17.

Порядок: создать каталог пробы с маркером проекта, зарегистрировать корпус
через ensure (как это делает прерванный прогон), затем запустить
tests/test_ensure.py и напечатать итог. В конце убрать за собой.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
sys.path.insert(0, str(REPO / "src"))

from ragraf import ensure as ensure_mod  # noqa: E402
from ragraf.catalog import Catalog  # noqa: E402

HOME = Path(os.path.expanduser("~"))
PROBE = HOME / "_ragraf_ensure_probe"


def main() -> int:
    PROBE.mkdir(exist_ok=True)
    (PROBE / ".gitignore").write_text("probe\n", encoding="utf-8")
    for name in ("alpha", "beta", "gamma"):
        (PROBE / f"{name}.py").write_text(f"def probe_{name}(x):\n    return x\n",
                                          encoding="utf-8")
    first = ensure_mod.ensure(PROBE, create=True, index=True)
    print(f"подготовка остатка: status={first.status} category={first.category}")

    proc = subprocess.run([sys.executable, str(REPO / "tests" / "test_ensure.py")],
                          cwd=str(REPO), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900)
    tail = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
    print("--- хвост прогона test_ensure на остатке:")
    for line in tail[-8:]:
        print("   ", line)
    fails = [ln.strip() for ln in tail if "[FAIL]" in ln]
    print(f"--- провалов в выводе: {len(fails)}")
    for line in fails[:4]:
        print("   ", line[:160])

    catalog = Catalog()
    data = catalog.load()
    removed = 0
    for name, raw in list(data.get("entries", {}).items()):
        if "_ragraf_ensure_probe" in str(raw.get("root", "")):
            data["entries"].pop(name, None)
            removed += 1
    if removed:
        catalog.save()
    print(f"--- убрано записей реестра: {removed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
