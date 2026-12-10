# -*- coding: utf-8 -*-
"""Этап И21, шаг 2: 33-я проверка в реестре чекера.

Вставка функции перед реестром `$script:CheckFunctions`, запись в реестр,
шапка чекера 32 → 33, обновлённый инструмент на месте. Текст функции берётся
из `stage-i21/function-translation-states.ps1`, а не перепечатывается в скрипте:
один экземпляр текста — одно место правки.

Запуск: python stage-i21/apply_checker.py --root <дерево> [--dry]
"""
from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path

STAGE = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i21")
CHECKER = "tools/Invoke-ProjectDoctrine.ps1"
TOOL = "tools/check_translations.py"
REGISTRY = "$script:CheckFunctions = @("
LAST_ENTRY = "    'Test-SingleDeliveryCopy'\n)"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    root = Path(args.root)
    dry = args.dry

    # --- инструмент: обновить до текущей редакции ---------------------------
    tool_text = (STAGE / "check_translations.py").read_text(encoding="utf-8")
    tool_target = root / TOOL
    if not dry:
        tool_target.write_bytes(tool_text.replace("\r\n", "\n").encode("utf-8"))
    print(f"{TOOL}: байт {len(tool_text.encode('utf-8'))}"
          f"{' (репетиция)' if dry else ''}")

    checker = root / CHECKER
    text = checker.read_text(encoding="utf-8")
    function_text = (STAGE / "function-translation-states.ps1").read_text(encoding="utf-8").rstrip() + "\n"

    if "Test-TranslationStates" in text:
        print("ОТКАЗ: проверка уже в чекере — повторная вставка запрещена")
        return 2

    # --- 1. шапка: число проверок ------------------------------------------
    if "    32 проверки — ровно столько" not in text:
        print("ОТКАЗ: в шапке чекера нет строки «32 проверки — ровно столько»")
        return 1
    text = text.replace("    32 проверки — ровно столько", "    33 проверки — ровно столько", 1)

    # --- 2. функция перед реестром -----------------------------------------
    if text.count(REGISTRY) != 1:
        print(f"ОТКАЗ: строка реестра найдена {text.count(REGISTRY)} раз — вставка неоднозначна")
        return 1
    index = text.find(REGISTRY)
    head, tail = text[:index], text[index:]
    if not head.endswith("\n\n"):
        print(f"ОТКАЗ: перед реестром не пустая строка, а {head[-6:]!r} — вставка изменит вид файла")
        return 1
    text = head + function_text + "\n" + tail

    # --- 3. запись в реестре ------------------------------------------------
    if text.count(LAST_ENTRY) != 1:
        print(f"ОТКАЗ: последняя запись реестра найдена {text.count(LAST_ENTRY)} раз")
        return 1
    text = text.replace(
        LAST_ENTRY,
        "    'Test-SingleDeliveryCopy'\n    'Test-TranslationStates'\n)",
        1,
    )

    if not dry:
        checker.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))

    # --- отчёт о результате -------------------------------------------------
    lines = text.splitlines()
    registry_start = next(
        index for index, line in enumerate(lines, 1) if line.startswith("$script:CheckFunctions = @(")
    )
    entries = []
    for line in lines[registry_start:]:
        if line.startswith(")"):
            break
        match = re.match(r"\s+'([^']+)'", line)
        if match:
            entries.append(match.group(1))
    stated = re.search(r"(\d+) проверки — ровно столько", text)
    print(f"шапка чекера называет: {stated.group(1) if stated else '—'} проверки")
    print(f"реестр: {len(entries)} записей, последняя «{entries[-1]}»")
    print(f"строка реестра в файле: {registry_start} (было 2878 — ссылки в документах надо сдвинуть)")
    print(f"функций с именем Test-TranslationStates: {text.count('function Test-TranslationStates')}, "
          f"записей в реестре: {entries.count('Test-TranslationStates')}")
    print(f"чекер: байт {len(text.encode('utf-8'))}, sha {hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]}…")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
