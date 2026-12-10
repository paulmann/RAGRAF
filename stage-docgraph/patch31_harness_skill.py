# -*- coding: utf-8 -*-
"""Копия SKILL.md варианта HARNESS: та же правка чисел плюс новое объявление.

Почему вручную, а не `sync_skill_variants.py`: этот файл объявлен `declared` —
он написан под вход `mcp__ragraf__*`, и инструмент синхронизации его намеренно не
трогает. Правится ровно одно утверждение (действующие числа), затем пересобирается
пара sha256 в `VARIANTS.json`; правило `bold_numbers_match_code` проверяет обе
стороны.

Каталоги копий берутся из объявления, а не из памяти: их два, и второй живёт у
учётной записи (вне дерева).
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import pathlib
import shutil
import sys

LIVE = pathlib.Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = pathlib.Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage31"
DECLARATION = LIVE / "docs" / "skills" / "ragraf-core" / "VARIANTS.json"
SOURCE = LIVE / "docs" / "skills" / "ragraf-core" / "SKILL.md"

#: Правка одна и та же в источнике и в копии; в копии числа могли быть в другой
#: формулировке, поэтому замена ищется по признаку, а не по всему абзацу.
PATTERNS = [
    ("**41 инструмент", "**71 инструмент"),
    ("и 39 операций**", "и **64 операции**"),
]


def sha256_of(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def roots_for(name: str) -> list[pathlib.Path]:
    data = json.loads(DECLARATION.read_text(encoding="utf-8"))
    out: list[pathlib.Path] = []
    for variant in data.get("variants") or []:
        if str(variant.get("name")) != name:
            continue
        for entry in variant.get("copies") or []:
            raw = str(entry.get("root") or "")
            if raw.startswith("~"):
                raw = str(pathlib.Path.home()) + raw[1:]
            candidate = pathlib.Path(raw).expanduser()
            if "*" in str(candidate):
                out.extend(pathlib.Path(item)
                           for item in sorted(glob.glob(str(candidate), recursive=True)))
            else:
                out.append(candidate)
    return out


def main() -> int:
    BACKUP.mkdir(parents=True, exist_ok=True)
    targets = [SOURCE] + [root / "SKILL.md" for root in roots_for("harness")]
    changed = 0
    for path in targets:
        if not path.is_file():
            print(f"  нет файла (не осмотрен): {path}")
            continue
        text = path.read_text(encoding="utf-8")
        before = text
        for old, new in PATTERNS:
            if text.count(old) > 1:
                raise SystemExit(f"{path}: «{old}» встречается {text.count(old)} раз(а)")
            text = text.replace(old, new, 1)
        if text != before:
            shutil.copy2(path, BACKUP / f"{path.parent.parent.name}-SKILL.md")
            path.write_text(text, encoding="utf-8", newline="\n")
            changed += 1
            print(f"  правка: {path}")
        else:
            print(f"  без изменений: {path}")

    data = json.loads(DECLARATION.read_text(encoding="utf-8"))
    source_hash = sha256_of(SOURCE)
    updated = 0
    for variant in data.get("variants") or []:
        if str(variant.get("name")) != "harness":
            continue
        spec = (variant.get("files") or {}).get("SKILL.md") or {}
        if str(spec.get("mode")) != "declared":
            raise SystemExit("SKILL.md варианта harness перестал быть declared")
        copies = roots_for("harness")
        if not copies:
            raise SystemExit("копий harness нет: объявление не проверить")
        # Пара объявляется по ПЕРВОЙ существующей копии; остальные обязаны совпасть
        # с ней побайтово, и это проверяет сам инструмент проверки.
        copy_hash = ""
        for root in copies:
            target = root / "SKILL.md"
            if target.is_file():
                copy_hash = sha256_of(target)
                break
        if not copy_hash:
            raise SystemExit("ни одной копии SKILL.md не найдено")
        declared = spec.setdefault("declared", {})
        declared["sha256_source"] = source_hash
        declared["sha256_copy"] = copy_hash
        note = str(declared.get("note") or "")
        add = (" 01.11.2026: действующие числа обновлены в источнике и в копии "
               "(было «41 инструмент и 39 операций», стало 71 и 64) — расхождение "
               "прожило с этапа документов и не ловилось, потому что правило чисел "
               "применялось только к копиям с режимом declared. Пара пересобрана "
               "вместе, числа источника проверяет `source_rules`.")
        if "01.11.2026" not in note:
            declared["note"] = (note + add).strip()
        updated += 1
    if not updated:
        raise SystemExit("вариант harness не найден в объявлении")
    shutil.copy2(DECLARATION, BACKUP / "VARIANTS.json")
    DECLARATION.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8", newline="\n")
    print(f"  объявление: пара SKILL.md пересобрана (источник {source_hash[:12]}, "
          f"копия {copy_hash[:12]})")
    print(f"  правок файлов: {changed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
