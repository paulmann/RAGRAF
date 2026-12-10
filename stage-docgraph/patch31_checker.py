# -*- coding: utf-8 -*-
"""Этап 3.1, часть 2: числа навыка — под сверку, а не под честное слово.

Измеренная дыра: правило `numbers_match_code` существовало, но применялось только к
КОПИЯМ файлов с режимом `declared`. Файлы `reference/operations.md` и
`reference/repair.md` объявлены `identical`, то есть у них проверялось лишь
побайтовое совпадение копий — а совпадать они могли и в неверном числе (что и
произошло: «39 операций / 41 инструмент» при 64 и 71, «33 проверки» при 45).
Сам источник навыка не проверялся вовсе.

Что добавляется:
  * `source_rules` в объявлении — правила для САМОГО файла навыка, независимо от
    варианта. Это и закрывает дыру: источник обязан разделять числа с кодом;
  * вид правила `bold_numbers_match_code` — для текста, где рядом живут
    исторические числа: проверяются только числа внутри `**…**`, то есть
    действующее утверждение, а не рассказ о прошлом;
  * `--root` — чтобы проверку можно было прогнать на песочнице, а не только на
    живом дереве (иначе свойство проверяло бы само себя).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage31"

CHECKER = "tools/check_skill_variants.py"
DECLARATION = "docs/skills/ragraf-core/VARIANTS.json"

# --- 1. Разбор `--root`: пути считаются от корня проверки -------------------
ROOT_OLD = '''def main() -> int:
    global EXAMINED
    if not DECLARATION.exists():
'''

ROOT_NEW = '''def retarget(root: pathlib.Path) -> None:
    """Пересчитать пути от другого корня: без этого проверку нельзя испытать.

    Живой корень остаётся значением по умолчанию. Песочница нужна свойству
    `tests/test_skill_numbers.py`: подсадка испорченного числа обязана ронять
    проверку, а испортить живой навык ради этого нельзя.
    """
    global REPO, DECLARATION, MCP_SERVER, FACADE, DOCTRINE
    REPO = pathlib.Path(root).resolve()
    DECLARATION = REPO / "docs" / "skills" / "ragraf-core" / "VARIANTS.json"
    MCP_SERVER = REPO / "src" / "ragraf" / "mcp_server.py"
    FACADE = REPO / "src" / "ragraf" / "facade.py"
    DOCTRINE = REPO / "tools" / "Invoke-ProjectDoctrine.ps1"


def main() -> int:
    global EXAMINED
    import argparse

    parser = argparse.ArgumentParser(
        description="Копии навыка: совпадение либо объявленное различие — и числа")
    parser.add_argument("--root", default="",
                        help="корень проверки (по умолчанию — каталог проекта)")
    args = parser.parse_args()
    if args.root:
        retarget(pathlib.Path(args.root))
    if not DECLARATION.exists():
'''

# --- 2. Новый вид правила: числа внутри **…** ------------------------------
BOLD_OLD = '''    if kind == "numbers_match_code":
'''

BOLD_NEW = '''    if kind == "bold_numbers_match_code":
        EXAMINED += 1
        spans = re.findall(r"\\*\\*(.+?)\\*\\*", text, re.S)
        claims = [match for span in spans for match in NUMBER_CLAIM.finditer(span)]
        if not claims:
            note(label + ": действующих чисел в выделении нет — правило проверять "
                      "нечего (исторические числа здесь не считаются утверждением)")
            return
        for match in claims:
            stated = int(match.group(1))
            kind_key = NUMBER_KIND[match.group(2)]
            actual = len(counts["tools"]) if kind_key == "tools" else int(counts[kind_key])
            if stated != actual:
                fail(label + ": действующее число " + str(stated) + " ("
                     + match.group(0) + "), в коде " + str(actual))
            else:
                note(label + ": действующее число " + str(stated) + " совпадает с кодом")
        return
    if kind == "numbers_match_code":
'''

# --- 3. Правила источника: применяются к самому файлу навыка --------------
SOURCE_OLD = '''    print()
    print("осмотрено: " + str(EXAMINED) + ", находок: " + str(len(FAILS)))
'''

SOURCE_NEW = '''    # Правила САМОГО источника. Прежде их не было: у файлов в режиме `identical`
    # проверялось только побайтовое совпадение копий, поэтому «39 операций» жили
    # в источнике и во всех копиях одинаково — и одинаково неверно.
    source_rules = declaration.get("source_rules") or {}
    for file_name, rules in source_rules.items():
        target = source_dir / str(file_name)
        EXAMINED += 1
        if not target.is_file():
            fail("source_rules называет файл, которого нет в навыке: " + str(file_name))
            continue
        if not isinstance(rules, list) or not rules:
            fail("source_rules для " + str(file_name) + ": правил нет — объявление "
                 "ничего не проверяет")
            continue
        for rule in rules:
            apply_rule(rule, target.read_text(encoding="utf-8"),
                       "источник: " + str(file_name), counts)

    print()
    print("осмотрено: " + str(EXAMINED) + ", находок: " + str(len(FAILS)))
'''

# --- 4. Объявление: правила источника -------------------------------------
DECLARED_RULES = {
    "reference/operations.md": [
        {
            "kind": "numbers_match_code",
            "why": "действующие числа операций и инструментов обязаны совпадать с "
                   "кодом: этот файл объявлен identical, поэтому его текст уходит в "
                   "копии без изменений, и ошибка размножается молча (замер: 39/41 "
                   "при фактических 64/71)",
        },
    ],
    "reference/repair.md": [
        {
            "kind": "numbers_match_code",
            "why": "baseline чекера назван числом проверок; при 45 проверках текст "
                   "говорил 33 — то есть агент, сверяясь с ним, считал нормой "
                   "устаревшее состояние",
        },
    ],
    "SKILL.md": [
        {
            "kind": "bold_numbers_match_code",
            "why": "в этом файле рядом с действующими числами стоит рассказ о прошлых "
                   "расхождениях (31 инструмент, 28 операций, 18/16/21). Утверждением "
                   "является только выделенное число, поэтому проверяются числа внутри "
                   "**…**, а история остаётся историей",
        },
    ],
}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def backup(path: Path) -> None:
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / path.name)


def replace(path: Path, old: str, new: str, *, label: str) -> None:
    text = read(path)
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: вхождений {count}, а должно быть одно")
    backup(path)
    write(path, text.replace(old, new, 1))
    print(f"  {path.name}: {label}")


def main() -> int:
    checker = LIVE / CHECKER
    replace(checker, ROOT_OLD, ROOT_NEW, label="--root и пересчёт путей")
    replace(checker, BOLD_OLD, BOLD_NEW, label="правило bold_numbers_match_code")
    replace(checker, SOURCE_OLD, SOURCE_NEW, label="правила источника навыка")

    declaration_path = LIVE / DECLARATION
    data = json.loads(read(declaration_path))
    if "source_rules" in data:
        raise SystemExit("source_rules уже объявлены")
    data["source_rules"] = DECLARED_RULES
    data["why_source_rules"] = (
        "Правила ниже применяются к САМОМУ файлу навыка, а не к копиям. Причина "
        "измерена 01.11.2026: `reference/operations.md` заявлял «39 операций / "
        "41 инструмент» при фактических 64 и 71, `repair.md` — «33 проверки» при 45. "
        "Оба файла объявлены `identical`, и проверка сравнивала только копии между "
        "собой: копии совпадали побайтово, поэтому расхождение с кодом не видел никто."
    )
    backup(declaration_path)
    write(declaration_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print("  VARIANTS.json: source_rules (три файла)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
