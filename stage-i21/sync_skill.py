# -*- coding: utf-8 -*-
"""Синхронизация установленных копий навыка ragraf-core с проектной версией.

Требование AGENTS.md §11: копия навыка вне дерева обязана совпадать с проектной
побайтово. Правка числа проверок (32 → 33) сдвинула проектную версию, и три
установленные копии остались на прежней — чекер назвал их «забытой
синхронизацией».

Порядок §0.0: перед перезаписью — копия `.bak-i21`, после записи — сверка sha256,
при расхождении запись не считается выполненной.

Запуск: python stage-i21/sync_skill.py [--dry]
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
SOURCE = ROOT / "docs/skills/ragraf-core/reference/repair.md"
RELATIVE = Path("reference/repair.md")

ROOTS = [
    Path(r"C:\Users\mvd.AMD5700X3D\.dsh\skills\ragraf-core"),
    Path(r"C:\Users\mvd.AMD5700X3D\AppData\Roaming\AutoClaw-oversea-official\accounts"
         r"\53fa6b3b559c638c798a72686d01e6da331c2f0a886bd5428db5ed926884a587"
         r"\runtime\zwork-agent\skills\ragraf-core"),
    Path(r"C:\Users\mvd.AMD5700X3D\AppData\Roaming\AutoClaw-oversea-official\accounts"
         r"\fe79f9171d45287e51711ad5acd75648ac5c24af77965bf7cc761a590e5213d4"
         r"\runtime\zwork-agent\skills\ragraf-core"),
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    expected = sha(SOURCE)
    print(f"проект: {SOURCE.as_posix()} sha {expected[:12]}… {SOURCE.stat().st_size} б")

    problems = 0
    for root in ROOTS:
        target = root / RELATIVE
        if not target.is_file():
            print(f"нет копии: {target}")
            continue
        current = sha(target)
        if current == expected:
            print(f"уже совпадает: {target}")
            continue
        backup = target.with_name(target.name + ".bak-i21")
        if not backup.exists() and not args.dry:
            shutil.copy2(target, backup)
        if not args.dry:
            shutil.copy2(SOURCE, target)
        after = sha(target) if not args.dry else current
        ok = after == expected
        print(f"{'репетиция' if args.dry else 'записано'}: {target} {current[:12]}… → {after[:12]}… "
              f"{'СОВПАДАЕТ' if ok else 'НЕ СОВПАДАЕТ'} (копия до правки: {backup.name})")
        if not ok:
            problems += 1
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
