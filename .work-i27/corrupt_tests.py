#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Порчи в песочнице: каждая — ровно одна находка и код 1; после откат снова зелёный.

Каждая порча выполняется в СВОЁМ каталоге-копии, поэтому откат — это отсутствие
копии: боевое дерево и зелёная песочница не меняются вовсе.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF-sandbox-i27")
TOOL = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i27\check_glossary.py")
FILES = [
    "README.md",
    "community/README.ru.md",
    "community/README.de.md",
    "community/README.es.md",
    "community/README.hi.md",
    "community/README.zh.md",
    "docs/03_implementation/translations.json",
    "docs/03_implementation/glossary.json",
]


def fresh(where: Path) -> Path:
    for relative in FILES:
        target = where / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(LIVE / relative, target)
    return where


def run(root: Path) -> tuple[int, list[str], list[str]]:
    result = subprocess.run(
        [sys.executable, str(TOOL), "--root", str(root)],
        capture_output=True, text=True, encoding="utf-8",
    )
    lines = (result.stdout or "").splitlines() + (result.stderr or "").splitlines()
    fails = [line for line in lines if line.startswith("FAIL:")]
    observations = [line for line in lines if line.startswith("осмотрено:")]
    return result.returncode, fails, observations


def replace(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    hits = text.count(old)
    if hits < 1:
        raise SystemExit(f"порча не применилась: {old!r} не найдено в {path.name}")
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def case(name: str, mutate) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix="glossary-corrupt-") as temp:
        root = fresh(Path(temp))
        mutate(root)
        code, fails, observed = run(root)
        ok = code == 1 and len(fails) == 1
        detail = "; ".join(fails) if fails else "находок нет"
        report = (f"[{'ok' if ok else 'FAIL'}] {name}: код {code}, находок {len(fails)}"
                  f"{', ' + observed[0] if observed else ''}\n        {detail}")
        return ok, report


def main() -> int:
    results: list[bool] = []
    reports: list[str] = []

    # Исходное состояние: зелено (иначе порчи нечего доказывать).
    code, fails, observed = run(LIVE)
    base_ok = code == 0 and not fails
    results.append(base_ok)
    reports.append(f"[{'ok' if base_ok else 'FAIL'}] песочница без порчи: код {code}, "
                   f"находок {len(fails)}{', ' + observed[0] if observed else ''}")

    def case_a(root: Path) -> None:
        # (а) канонический термин заменён синонимом в одном переводе.
        replace(root / "community/README.de.md", "Lieferung", "Auslieferung")

    def case_b(root: Path) -> None:
        # (б) обязательный термин убран из перевода целиком (заменён словом вне объявления).
        replace(root / "community/README.hi.md", "डिलीवरी", "वितरण")

    def case_v(root: Path) -> None:
        # (в) в объявление вписан термин, которого в README.md нет.
        path = root / "docs/03_implementation/glossary.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["terms"].append({
            "term_en": "quorum",
            "forms_en": ["quorum"],
            "required": True,
            "names": "порча: термина в основном документе нет",
            "translations": {
                "ru": {"allowed": ["кворум"]},
                "de": {"allowed": ["Quorum"]},
                "es": {"allowed": ["quórum"]},
                "hi": {"allowed": ["कोरम"]},
                "zh": {"allowed": ["法定人数"]},
            },
        })
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")

    def case_drift(root: Path) -> None:
        # Обратный дрейф словаря: одно слово объявлено переводом двух понятий.
        # Взят вариант, который НЕ меняет счёт вхождений (`срез` уже переводит slice
        # и встречается реже канонического «поставк»), иначе порча дала бы две
        # находки — о словаре и о тексте — и перестала бы быть одной.
        path = root / "docs/03_implementation/glossary.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        for term in data["terms"]:
            if term["term_en"] == "delivery":
                term["translations"]["ru"]["allowed"] = ["поставк", "срез"]
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")

    for name, mutate in (
        ("(а) канонический термин заменён синонимом в de", case_a),
        ("(б) обязательный термин убран из hi целиком", case_b),
        ("(в) в объявление вписан термин, которого нет в README.md", case_v),
        ("(обратный дрейф) одно слово у двух терминов", case_drift),
    ):
        ok, report = case(name, mutate)
        results.append(ok)
        reports.append(report)

    # Пустой вход — провал, а не PASS.
    with tempfile.TemporaryDirectory(prefix="glossary-empty-") as temp:
        code, fails, observed = run(Path(temp))
        ok = code == 1 and len(fails) >= 1
        results.append(ok)
        reports.append(f"[{'ok' if ok else 'FAIL'}] пустой вход: код {code}, находок {len(fails)}"
                       f"\n        {'; '.join(fails)}")

    for report in reports:
        print(report)
    print()
    print(f"пройдено: {sum(1 for item in results if item)} из {len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
