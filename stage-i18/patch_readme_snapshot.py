# -*- coding: utf-8 -*-
"""README: снимок размеров индекса под активную ревизию.

Числа берутся из tools/rev_snapshot.py (активная запись ревизии), а не из памяти:
правило проверки Test-DocumentedNumbers — снимок обязан совпадать с активной
ревизией, иначе он описывает прошлое состояние.
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
TARGET = ROOT / "README.md"


def snapshot() -> dict:
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "rev_snapshot.py")],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def main() -> int:
    data = snapshot()
    files, nodes, edges = data["files"], data["nodes"], data["edges"]
    print(f"активная ревизия {data['rev_id']}: {files} файлов, {nodes} узлов, {edges} рёбер")
    text = TARGET.read_text(encoding="utf-8", newline="")
    pattern = re.compile(r"собственный индекс RAGRAF — ([\d ]+?) файл\w*, ([\d ]+?) уз\w* и ([\d ]+?) рёб\w*")
    match = pattern.search(text)
    if match is None:
        print("ОШИБКА: снимок в README не найден — править нечего")
        return 2
    old = match.group(0)
    new = (f"собственный индекс RAGRAF — {files} файла, {nodes:,} узлов и {edges:,} рёбер"
           .replace(",", " "))
    if old == new:
        print("снимок уже совпадает — правка не нужна")
        return 0
    TARGET.write_text(text.replace(old, new, 1), encoding="utf-8", newline="")
    print(f"было:  {old}")
    print(f"стало: {new}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
