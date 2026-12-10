#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Порчи в песочнице для tools/check_command_blocks.py.

Каждая порча: ровно одна находка, код 1. Откат после каждой: код 0, находок 0.
Пустой вход: провал. Дополнительно проверяются правило продолжения строки `\\` и
объявление исключения (использованное и неиспользованное).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
TOOL = "tools/check_command_blocks.py"
FILES = [
    "README.md",
    "community/README.ru.md",
    "community/README.de.md",
    "community/README.es.md",
    "community/README.hi.md",
    "community/README.zh.md",
    "docs/03_implementation/commands.json",
    "docs/03_implementation/translations.json",
    TOOL,
]

results: list[tuple[str, bool, str]] = []


def sandbox() -> Path:
    root = Path(tempfile.mkdtemp(prefix="i30-sb-"))
    for rel in FILES:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(LIVE / rel, target)
    return root


def run(root: Path) -> tuple[int, list[str], str]:
    done = subprocess.run([sys.executable, str(root / TOOL), "--root", str(root)],
                          capture_output=True, text=True, encoding="utf-8")
    text = (done.stdout or "") + (done.stderr or "")
    findings = [line for line in text.splitlines() if line.startswith("FAIL:")]
    return done.returncode, findings, text


def report(name: str, ok: bool, detail: str) -> None:
    results.append((name, ok, detail))
    print(f"{'OK  ' if ok else 'ПРОВАЛ'} {name}: {detail}")


def portage(name: str, mutate, expect: int = 1, adjust_baseline: dict | None = None) -> None:
    root = sandbox()
    try:
        code, findings, _ = run(root)
        if code != 0:
            report(name, False, f"песочница не зелёная до порчи: код {code}, находок {len(findings)}")
            return
        if adjust_baseline:
            path = root / "docs/03_implementation/commands.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["baseline"].update(adjust_baseline)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8", newline="\n")
        mutate(root)
        code, findings, text = run(root)
        ok = code == 1 and len(findings) == expect
        report(name, ok, f"код {code}, находок {len(findings)}" + ("" if ok else f"; {findings[:3]}"))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"нет подстроки для порчи: {old!r}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


def main() -> int:
    # 0. Чистая песочница зелёная.
    root = sandbox()
    try:
        code, findings, text = run(root)
        report("песочница без порчи", code == 0 and not findings, f"код {code}, находок {len(findings)}")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    # (а) команда в одном переводе изменена: переставлен параметр.
    portage("а) переставлен параметр в команде перевода",
            lambda root: edit(root / "community/README.de.md",
                              'ragraf -p <config> query impact --target Facade --depth 2',
                              'ragraf query impact -p <config> --target Facade --depth 2'))

    # (б) одна строка команды удалена из блока.
    def drop_line(root: Path) -> None:
        path = root / "community/README.hi.md"
        text = path.read_text(encoding="utf-8")
        assert "ragraf -p <config> query callers --name dedupe\n" in text
        path.write_text(text.replace("ragraf -p <config> query callers --name dedupe\n", "", 1),
                        encoding="utf-8", newline="\n")

    portage("б) удалена одна строка команды из блока", drop_line)

    # (в) переведена подстановка внутри команды.
    portage("в) переведена подстановка внутри команды",
            lambda root: edit(root / "community/README.zh.md",
                              'ragraf -p <config> register',
                              'ragraf -p <配置> register'))

    # (г) переведён аргумент поискового запроса.
    portage("г) переведён аргумент поискового запроса",
            lambda root: edit(root / "community/README.es.md",
                              'query search "reindex latency"',
                              'query search "latencia"'))

    # (д) переведён хвостовой комментарий — находкой быть не должен.
    root = sandbox()
    try:
        edit(root / "community/README.de.md",
             "# Zustand: Revision, Abdeckung, Größe des Journals",
             "# состояние: ревизия, покрытие, размер журнала")
        code, findings, _ = run(root)
        report("д) переведён хвостовой комментарий — не находка",
               code == 0 and not findings, f"код {code}, находок {len(findings)}")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    # (е) блок с новым языком ограждения — находка о необъявленном языке.
    portage("е) блок с необъявленным языком ограждения",
            lambda root: edit(root / "README.md", "```json", "```yaml"))

    # (ж) правило продолжения строки: перенос `\\` в переводе не даёт находки.
    root = sandbox()
    try:
        edit(root / "README.md",
             'ragraf -p <config> query impact --target Facade --depth 2',
             'ragraf -p <config> query impact \\\n  --target Facade --depth 2')
        edit(root / "community/README.ru.md",
             'ragraf -p <config> query impact --target Facade --depth 2',
             'ragraf -p <config> query impact \\\n  --target Facade --depth 2')
        # Перенос добавил строку в основной документ: объявление строк следует за
        # файлом, иначе находка была бы про объявление, а не про команду.
        path = root / "docs/03_implementation/commands.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["baseline"]["lines"] = 71
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")
        code, findings, _ = run(root)
        report("ж) перенос строки `\\` одинаков в обоих — не находка",
               code == 0 and not findings, f"код {code}, находок {len(findings)}")
        # разный перенос: второй файл без склейки — одна находка
        edit(root / "community/README.ru.md",
             'ragraf -p <config> query impact \\\n  --target Facade --depth 2',
             'ragraf -p <config> query impact \\\n  --target Facade --depth 3')
        code, findings, _ = run(root)
        report("ж2) другое продолжение строки — ровно одна находка",
               code == 1 and len(findings) == 1, f"код {code}, находок {len(findings)}")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    # (з) пустой вход: в переводе нет ни одной команды.
    def no_blocks(root: Path) -> None:
        path = root / "community/README.ru.md"
        text = path.read_text(encoding="utf-8")
        kept = re.sub(r"(?ms)^```[^\n]*\n.*?^```\n", "", text)
        path.write_text(kept, encoding="utf-8", newline="\n")

    portage("з) пустой вход: в переводе ни одной команды", no_blocks, expect=1)

    # (и) пустой вход: в основном документе ни одной команды.
    def main_no_blocks(root: Path) -> None:
        path = root / "README.md"
        text = path.read_text(encoding="utf-8")
        path.write_text(re.sub(r"(?ms)^```[^\n]*\n.*?^```\n", "", text),
                        encoding="utf-8", newline="\n")

    portage("и) пустой вход: в основном документе ни одной команды", main_no_blocks, expect=1)

    # (к) объявленное исключение использовано — находки нет, есть наблюдение.
    root = sandbox()
    try:
        path = root / "docs/03_implementation/commands.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["languages"]["de"]["exceptions"].append({
            "block": 6,
            "main": 'ragraf -p <config> query search "reindex latency"',
            "reason": "проверка объявления: аргумент запроса намеренно переведён",
        })
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        edit(root / "community/README.de.md",
             'query search "reindex latency"', 'query search "Verzögerung"')
        code, findings, text = run(root)
        report("к) использованное исключение снимает находку",
               code == 0 and not findings and "по объявленному исключению" in text,
               f"код {code}, находок {len(findings)}")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    # (л) исключение объявлено, но не использовано — находка.
    root = sandbox()
    try:
        path = root / "docs/03_implementation/commands.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["languages"]["hi"]["exceptions"].append({
            "block": 1,
            "main": "git clone https://github.com/paulmann/RAGRAF.git",
            "reason": "исключение, которого нет",
        })
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        code, findings, text = run(root)
        report("л) неиспользованное исключение — находка",
               code == 1 and len(findings) == 1 and "не использовано" in findings[0],
               f"код {code}, находок {len(findings)}")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    # (м) нет объявления — провал, а не PASS.
    root = sandbox()
    try:
        (root / "docs/03_implementation/commands.json").unlink()
        code, findings, _ = run(root)
        report("м) нет объявления — провал", code == 1 and findings,
               f"код {code}, находок {len(findings)}")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    failed = [name for name, ok, _ in results if not ok]
    print()
    print(f"проверок песочницы: {len(results)}, провалено: {len(failed)}")
    if failed:
        for name in failed:
            print(f"  провал: {name}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
