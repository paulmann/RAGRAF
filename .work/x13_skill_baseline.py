# -*- coding: utf-8 -*-
"""База сравнения: чекер навыка на ЧИСТОМ дереве (git stash невозможен — 27 правок).

Берём версию файлов навыка из HEAD во временный корень и запускаем чекер с --root.
Копии (plugin/skills, ~/.dsh, профили AutoClaw) берутся настоящие: они не менялись.
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(".").resolve()
sandbox = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-skill-base-"))
print("песочница:", sandbox)

# 1. Дерево навыка из HEAD.
skill = sandbox / "docs" / "skills" / "ragraf-core"
skill.mkdir(parents=True)
for name in ("SKILL.md", "VARIANTS.json", "reference/operations.md", "reference/repair.md"):
    data = subprocess.run(["git", "show", f"HEAD:docs/skills/ragraf-core/{name}"],
                          capture_output=True, check=False)
    if data.returncode != 0:
        print("нет в HEAD:", name)
        continue
    target = skill / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data.stdout)

# 2. Копии, которые чекер ищет внутри дерева, кладём рядом (символической копией).
for rel in ("plugin/skills/ragraf-core", "harness/skills/ragraf-core"):
    src = REPO / rel
    if src.is_dir():
        shutil.copytree(src, sandbox / rel)
    else:
        print("в дереве нет:", rel)

result = subprocess.run([sys.executable, str(REPO / "tools" / "check_skill_variants.py"),
                         "--root", str(sandbox)], capture_output=True, text=True, check=False)
lines = [line for line in (result.stdout or "").splitlines()
         if "FAIL" in line or "осмотрено" in line]
print("\n".join(lines[-12:]))
print("код:", result.returncode)
