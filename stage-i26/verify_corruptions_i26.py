# -*- coding: utf-8 -*-
"""Порчи этапа И26: каждая — ровно одна находка, откат — снова зелено.

Три порчи, по одной на свойство нового полного перевода:

(а) убрать шапку полного перевода  — состояние «полный» перестаёт быть отличимым;
(б) изменить одно число индекса   — документ называет состояние, которого не было;
(в) вернуть признак неполноты     — «полный» объявлен, а текст говорит обратное.

Число адресуется ЯКОРЕМ к фразе с числами индекса, а не первой попавшейся строке:
в документе есть таблица кандидатов и снимок полигона со своими цифрами.

Сверх трёх порч проверяется пустой вход: «ноль осмотренных объектов» — провал.

Запуск: python verify_corruptions_i26.py --root C:\\AutoClaw\\RAGRAF-sandbox-i26\\RAGRAF
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ZH = "community/README.zh.md"

HEADER_LINE = (
    "> **0.4.0 完整译本。** 本文件是主文档 [`README.md`](README.md) 的中文译本："
    "改动只发生在主文档，两者不一致时以英文文本为准。本译本状态：27.10.2026。"
)
HEADER_REPLACEMENT = "> 本文件是中文译本。"

NUMBERS_ANCHOR = "RAGRAF 自身索引——861 个文件"
NUMBERS_CORRUPT = "RAGRAF 自身索引——860 个文件"

SWITCHER_ANCHOR = " · 中文"
SWITCHER_CORRUPT = " · 中文 · 本译本不完整"


def run_checker(tool: Path, root: Path) -> tuple[int, list[str], str]:
    """Запуск инструмента ИЗ дерева песочницы с проверкой указанного корня.

    Инструмент берётся из дерева (в нём есть tools/release/manifest.toml), а
    `--root` может указывать и на пустой каталог: проверять «ноль осмотренных
    объектов» можно только так — у пустого каталога своего инструмента нет.
    """
    result = subprocess.run(
        [sys.executable, str(tool), "--root", str(root)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    output = (result.stdout or "") + (result.stderr or "")
    failures = [line.strip() for line in output.splitlines() if line.strip().startswith("FAIL:")]
    return result.returncode, failures, output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    args = parser.parse_args()
    root = Path(args.root)
    target = root / ZH
    if not target.is_file():
        print(f"ОТКАЗ: нет {target}")
        return 2

    original = target.read_bytes()
    tool = root / "tools" / "check_translations.py"
    problems: list[str] = []

    code, failures, _ = run_checker(tool, root)
    print(f"[база] код {code}, находок {len(failures)}")
    if code != 0 or failures:
        print("ОТКАЗ: песочница не зелена до порч — портить нечего")
        for line in failures:
            print(f"  {line}")
        return 1

    cases = [
        ("а: убрать шапку полного перевода", HEADER_LINE, HEADER_REPLACEMENT),
        ("б: изменить число индекса", NUMBERS_ANCHOR, NUMBERS_CORRUPT),
        ("в: вернуть признак неполноты", SWITCHER_ANCHOR, SWITCHER_CORRUPT),
    ]

    for title, anchor, replacement in cases:
        text = original.decode("utf-8")
        hits = text.count(anchor)
        if hits != 1:
            problems.append(f"{title}: якорь встречается {hits} раз(а), а должен ровно один")
            continue
        target.write_bytes(text.replace(anchor, replacement, 1).encode("utf-8"))
        code, failures, output = run_checker(tool, root)
        print(f"[порча {title}] код {code}, находок {len(failures)}")
        for line in failures:
            print(f"    {line}")
        if code == 0:
            problems.append(f"{title}: проверка осталась зелёной — дефект не виден")
        elif len(failures) != 1:
            problems.append(f"{title}: находок {len(failures)}, а ожидалась ровно одна")
        target.write_bytes(original)
        code, failures, _ = run_checker(tool, root)
        print(f"[откат {title}] код {code}, находок {len(failures)}")
        if code != 0 or failures:
            problems.append(f"{title}: после отката проверка не зелёная")

    print("=== пустой вход ===")
    with tempfile.TemporaryDirectory() as empty:
        code, failures, output = run_checker(tool, Path(empty))
        print(f"  код {code}, находок {len(failures)}")
        for line in failures[:4]:
            print(f"    {line}")
        if code == 0:
            problems.append("пустой вход объявлен PASS — «ноль осмотренного» не провал")
        if not any("осмотрено" in line or "нет README" in line for line in failures):
            problems.append("пустой вход: провал не назвал отсутствие проверяемого")

    print(f"порч проверено: {len(cases)}; пустой вход: да")
    for problem in problems:
        print(f"FAIL: {problem}")
    print(f"нарушений: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
