# -*- coding: utf-8 -*-
"""База и после: чекер навыка на HEAD и на моих правках (файлы навыка подменяются)."""
import pathlib
import shutil
import subprocess
import sys

SKILL = pathlib.Path("docs/skills/ragraf-core")
FILES = ("SKILL.md", "reference/operations.md", "reference/repair.md", "VARIANTS.json")
BACKUP = pathlib.Path(".work/skill-x13-new")


def snapshot(dst: pathlib.Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    for name in FILES:
        target = dst / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SKILL / name, target)


def restore(src: pathlib.Path) -> None:
    for name in FILES:
        shutil.copy2(src / name, SKILL / name)


def check(label: str) -> None:
    done = subprocess.run([sys.executable, "tools/check_skill_variants.py"],
                          capture_output=True, text=True, check=False)
    text = (done.stdout or "") + (done.stderr or "")
    fails = [line.strip() for line in text.splitlines() if "FAIL" in line]
    print(f"--- {label}: провалов {len(fails)}, код {done.returncode}")
    for line in fails:
        print("   ", line[:150])


snapshot(BACKUP)
subprocess.run(["git", "checkout", "--", str(SKILL)], check=False)
check("HEAD (до правки)")
restore(BACKUP)
check("после правки текстов")
