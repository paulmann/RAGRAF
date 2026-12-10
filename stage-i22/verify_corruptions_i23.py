# -*- coding: utf-8 -*-
"""Порчи в песочнице: три обязательные + пустой вход (этап И23).

Песочница собирается как КОПИЯ ЖИВОГО ДЕРЕВА по списку нужных частей, а не
целиком и не из сборки. Почему именно так:

* проверка ссылок разрешает их против СОСТАВА ПОСТАВКИ из манифеста, а манифест
  описывает пути ЖИВОГО дерева (`community/README.de.md`). В собранном дереве
  переводы лежат в корне, и те же правила находят «файла нет» там, где он есть:
  проверено прогоном — 52 находки на чистой сборке. Порчи должны проверять
  ПРАВИЛА, а не расхождение раскладок;
* целиком живое дерево копировать нельзя: `.ragraf` — это больше гигабайта;
* запись ревизии берётся из живой конфигурации корпуса (`--project`), поэтому
  число сверяется с настоящим фактом.

Требование этапа: каждая порча даёт РОВНО ОДНУ находку и код 1, после отката
прогон снова зелёный. Пустой вход — провал («ноль проверенного» — не PASS).

Запуск: python verify_corruptions_i23.py <живое дерево> <конфиг корпуса>
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

SANDBOX_NAME = "ragraf-i23-sandbox"
EMPTY_NAME = "ragraf-i23-empty"

#: Что копируется в песочницу. Список — ровно то, что читает проверка: переводы,
#: основной документ, объявление состояний, манифест поставки, инструмент снимка
#: ревизии и цели ссылок переводов.
PARTS = [
    "community",
    "docs",
    "assets",
    "bench",
    "examples",
    "tools",
    "src",
    "README.md",
    "LICENSE",
    "NOTICE",
    "CLA.md",
    "SUPPORT.md",
    "pyproject.toml",
]


def run(tool: Path, root: Path, project: Path | None) -> tuple[int, list[str], str]:
    command = [sys.executable, str(tool), "--root", str(root)]
    if project is not None:
        command += ["--project", str(project)]
    completed = subprocess.run(
        command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False
    )
    text = (completed.stdout or "") + (completed.stderr or "")
    failures = [line.strip() for line in text.splitlines() if line.startswith("FAIL: ")]
    return completed.returncode, failures, text


def build_sandbox(source: Path, sandbox: Path) -> None:
    if sandbox.exists():
        shutil.rmtree(sandbox)
    sandbox.mkdir(parents=True)
    for part in PARTS:
        origin = source / part
        if not origin.exists():
            raise SystemExit(f"ОТКАЗ: в живом дереве нет {part}")
        target = sandbox / part
        if origin.is_dir():
            shutil.copytree(origin, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy2(origin, target)


def main() -> int:
    if len(sys.argv) != 3:
        print("ОТКАЗ: нужны два аргумента — живое дерево и конфиг корпуса")
        return 2
    source = Path(sys.argv[1])
    project = Path(sys.argv[2])
    if not (source / "README.md").is_file():
        print(f"ОТКАЗ: {source} не похож на живое дерево проекта")
        return 2
    if not project.is_file():
        print(f"ОТКАЗ: нет конфига корпуса {project}")
        return 2

    sandbox = Path(str(project)).parent.parent / ".ragraf" / SANDBOX_NAME
    build_sandbox(source, sandbox)
    tool = sandbox / "tools" / "check_translations.py"
    if not tool.is_file():
        print(f"ОТКАЗ: в песочнице нет {tool}")
        return 2
    target = sandbox / "community" / "README.de.md"
    original = target.read_text(encoding="utf-8")

    print(f"=== песочница: {sandbox}")
    code, failures, text = run(tool, sandbox, project)
    examined = re.search(r"осмотрено: (\d+)", text)
    print(f"[чисто] код {code}, находок {len(failures)}, наблюдений "
          f"{examined.group(1) if examined else '?'}")
    if code != 0 or failures:
        print("ОТКАЗ: песочница не чиста до порч — дальше доказывать нечего")
        for line in failures[:5]:
            print("   ", line)
        return 1

    corruptions = [
        (
            "шапка полного перевода убрана",
            lambda body: re.sub(r"^> \*\*Vollständige Übersetzung auf 0\.4\.0\.\*\*.*\n", "",
                                body, count=1, flags=re.MULTILINE),
            "шапка не называет",
        ),
        (
            "одно число индекса изменено в de",
            # Порча бьёт именно по числам индекса: в документе есть и другие
            # «N Dateien» (таблица кандидатов, снимок полигона), и первый
            # прогон портил таблицу вместо замера (измерено).
            lambda body: re.sub(
                r"(der eigene Index von RAGRAF — \d[\d ]*?)(\d)( Dateien)",
                lambda m: f"{m.group(1)}{int(m.group(2)) + 1}{m.group(3)}",
                body, count=1,
            ),
            "такого состояния не было",
        ),
        (
            "в шапку возвращён признак неполноты",
            lambda body: body.replace(
                "> **Vollständige Übersetzung auf 0.4.0.**",
                "> **Diese Übersetzung ist unvollständig.**\n"
                "> **Vollständige Übersetzung auf 0.4.0.**",
                1,
            ),
            "признак неполноты",
        ),
    ]

    problems = 0
    for index, (name, mutate, expected) in enumerate(corruptions, 1):
        changed = mutate(original)
        if changed == original:
            print(f"[{index}/3] {name}: ОТКАЗ — порча не внесена (текст не изменился)")
            problems += 1
            continue
        target.write_text(changed, encoding="utf-8")
        code, failures, _ = run(tool, sandbox, project)
        ok = code == 1 and len(failures) == 1 and expected in failures[0]
        print(f"[{index}/3] {name}: код {code}, находок {len(failures)} — "
              f"{'ПОЙМАНО' if ok else 'НЕ ПОЙМАНО'}")
        if failures:
            print(f"        {failures[0][:190]}")
        if not ok:
            problems += 1
        target.write_text(original, encoding="utf-8")
        code, failures, _ = run(tool, sandbox, project)
        print(f"        после отката: код {code}, находок {len(failures)}"
              f"{'' if code == 0 and not failures else ' — ОТКАТ НЕПОЛНЫЙ'}")
        if code != 0 or failures:
            problems += 1

    empty = sandbox.parent / EMPTY_NAME
    if empty.exists():
        shutil.rmtree(empty)
    empty.mkdir()
    code, failures, text = run(tool, empty, project)
    zero = "осмотрено: 0" in text
    ok = code == 1 and zero
    print(f"[4/4] пустой вход: код {code}, находок {len(failures)}, "
          f"«осмотрено: 0» {'есть' if zero else 'нет'} — {'ПОЙМАНО' if ok else 'НЕ ПОЙМАНО'}")
    if not ok:
        problems += 1
    shutil.rmtree(empty)

    print(f"порч и входов: 4, отклонений: {problems}")
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
