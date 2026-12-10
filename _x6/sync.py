"""Синхронизация копий навыка и пересборка объявленных хешей.

Копии берутся из объявления (VARIANTS.json), а не из памяти: каталогов пять, и
забыть один — обычная ошибка. После синхронизации хеш источника в объявлении
пересобирается, иначе проверка считает копию «непересобранной».
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
MANIFEST = ROOT / "docs" / "skills" / "ragraf-core" / "VARIANTS.json"

data = json.loads(MANIFEST.read_text(encoding="utf-8"))
roots: list[str] = []
for variant in data["variants"]:
    for copy in variant.get("copies") or []:
        raw = str(copy.get("root") or "")
        if not raw:
            continue
        path = pathlib.Path(raw.replace("~", str(pathlib.Path.home())))
        if path.exists():
            roots.append(str(path))
        else:
            print(f"копия отсутствует: {path}")

print(f"копий найдено: {len(roots)}")
for target in roots:
    done = subprocess.run([sys.executable, str(ROOT / "tools" / "sync_skill_variants.py"),
                           "--to", target],
                          capture_output=True, text=True, encoding="utf-8")
    tail = (done.stdout or done.stderr).strip().splitlines()
    print(f"  {target}: код {done.returncode} {tail[-1] if tail else ''}")

source = ROOT / "docs" / "skills" / "ragraf-core" / "SKILL.md"
digest = hashlib.sha256(source.read_bytes()).hexdigest()
text = MANIFEST.read_text(encoding="utf-8")
old = data["variants"][0]["files"][0] if False else None
previous = None
for variant in data["variants"]:
    for item in variant.get("files_declared") or []:
        pass
# Прежний хеш ищем по значению в объявлении: он один на все declared-копии.
import re

candidates = set(re.findall(r'"sha256_source": "([0-9a-f]{64})"', text))
print(f"объявленных хешей источника: {len(candidates)}")
if candidates and candidates != {digest}:
    for value in candidates:
        text = text.replace(value, digest)
    MANIFEST.write_text(text, encoding="utf-8", newline="\n")
    print(f"sha256_source: {len(candidates)} значений пересобраны на {digest[:12]}")
elif candidates == {digest}:
    print("sha256_source уже верен")
