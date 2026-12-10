# -*- coding: utf-8 -*-
"""Песочница этапа И26: тот же скрипт правки, приманки, сверка «до/после».

Правило 0.0: необратимая (перезапись трёх файлов) операция сначала выполняется
в изолированном каталоге, где воспроизведены боевые имена и структура, и где
лежат ПРИМАНКИ — файлы, которые меняться не должны: соседние переводы, копия
прежнего zh рядом с боевым именем, копии объявления и документа с суффиксом.

Запуск: python sandbox_i26.py --root C:\\AutoClaw\\RAGRAF-sandbox-i26\\RAGRAF
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APPLY = HERE / "apply_i26.py"

TARGETS = {
    "community/README.zh.md",
    "docs/03_implementation/translations.json",
    "docs/03_implementation/RELEASE-SOURCES.md",
}

DECOYS = {
    # копия боевого имени с суффиксом: шаблон «README.*.md» её не покрывает
    "community/README.zh.md.bak-decoy": "СТАРАЯ КОПИЯ — МЕНЯТЬ НЕЛЬЗЯ",
    "community/decoy-README.zh.md.orig": "ЛЕЖИТ РЯДОМ — МЕНЯТЬ НЕЛЬЗЯ",
    "docs/03_implementation/translations.json.bak-decoy": '{"decoy": true}',
    "docs/03_implementation/RELEASE-SOURCES.md.bak-decoy": "ПРИМАНКА",
}

WATCH = [
    "community/README.ru.md",
    "community/README.de.md",
    "community/README.es.md",
    "community/README.hi.md",
    "docs/03_implementation/translations.json.bak-decoy",
    "community/README.zh.md.bak-decoy",
]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): digest(p) for p in root.rglob("*") if p.is_file()}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    args = parser.parse_args()
    root = Path(args.root)
    if not (root / "community" / "README.zh.md").is_file():
        print(f"ОТКАЗ: {root} не похож на дерево проекта")
        return 2

    print("=== 0. приманки ===")
    for name in DECOYS:
        target = root / name
        if not target.is_file():
            target.write_text(f"{DECOYS[name]}\n", encoding="utf-8")
            print(f"  создана приманка {name}")
        else:
            print(f"  приманка уже есть {name}")

    before = snapshot(root)
    print(f"=== 1. до правки: файлов {len(before)} ===")
    for name in sorted(TARGETS):
        print(f"  {name}: {before[name][:12]}")

    print("=== 2. тот же скрипт в песочнице ===")
    result = subprocess.run([sys.executable, str(APPLY), "--root", str(root)],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(result.stdout.strip())
    if result.returncode != 0:
        print(f"ОТКАЗ: скрипт правки вернул {result.returncode}")
        print(result.stderr.strip()[:2000])
        return 1

    after = snapshot(root)
    print(f"=== 3. после правки: файлов {len(after)} ===")
    changed = sorted(name for name in after if name in before and after[name] != before[name])
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    print(f"  изменено: {len(changed)} — {changed}")
    print(f"  появилось: {len(added)} — {added}")
    print(f"  исчезло: {len(removed)} — {removed}")

    problems = []
    if set(changed) != TARGETS:
        problems.append(f"изменены не те файлы: ожидались {sorted(TARGETS)}")
    if added or removed:
        problems.append("состав файлов изменился — правка не должна ничего создавать или удалять")
    for name in WATCH:
        if name not in before:
            problems.append(f"приманка {name} не найдена до правки")
        elif before[name] != after.get(name):
            problems.append(f"ПРИМАНКА ИЗМЕНЕНА: {name}")
    for name in DECOYS:
        if DECOYS[name] not in (root / name).read_text(encoding="utf-8"):
            problems.append(f"содержимое приманки {name} не сохранилось")

    print("=== 4. свойства изменённых файлов ===")
    raw = (root / "community" / "README.zh.md").read_bytes()
    print(f"  README.zh.md: {len(raw)} б, BOM={raw.startswith(b'\xef\xbb\xbf')}, "
          f"CRLF={b'\r\n' in raw}")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r\n" in raw:
        problems.append("README.zh.md записан не как UTF-8 без BOM и LF")
    data = json.loads((root / "docs" / "03_implementation" / "translations.json")
                      .read_text(encoding="utf-8"))
    state = next(s for s in data["states"] if s["path"] == "community/README.zh.md")
    print(f"  запись zh: state={state['state']}, version={state.get('version')}, "
          f"этап={data['stage']}")
    if state["state"] != "full" or state.get("partial_marker"):
        problems.append("запись zh не переведена в full или сохранила partial_marker")
    doc = (root / "docs" / "03_implementation" / "RELEASE-SOURCES.md").read_text(encoding="utf-8")
    if "**частичный перевод**" in doc:
        problems.append("в §1а осталась строка «частичный перевод»")
    if "Частичных переводов не осталось" not in doc:
        problems.append("счётная фраза о частичных переводах не приведена к факту")

    for problem in problems:
        print(f"FAIL: {problem}")
    print(f"нарушений: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
