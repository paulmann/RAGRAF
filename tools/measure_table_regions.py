#!/usr/bin/env python
"""Стенд table-region-check: разобранная таблица ↔ кроп её региона (docvisual).

Создаёт маленький XLSX с намеренно неровной строкой (симптом сдвига/слитой
ячейки), читает строки как парсер, рендерит регион `sheet=Data!A1:C4` через
`docvisual.render` и печатает JSON-отчёт `tablecheck.check_table`.
Модель с изображением не вызывается: в `LLMClient` RAGRAF картинок нет —
отчёт честно назовёт границу `vision_unavailable`.

Запуск: python tools/measure_table_regions.py [--out .work/bench-table-region-2026-12-28.json]
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragraf import tablecheck  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="table-region-check стенд")
    parser.add_argument("--out", default=str(ROOT / ".work" / "bench-table-region-2026-12-28.json"))
    args = parser.parse_args()
    try:
        import openpyxl
    except Exception as exc:  # noqa: BLE001
        print(f"нет openpyxl: {exc}")
        return 1

    work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_tablecheck_"))
    path = work / "demo.xlsx"
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Data"
    sheet.append(["ID", "Name", "Amount"])
    sheet.append([1, "Alpha", 100.5])
    sheet.append([2, "Beta"])          # намеренно нет Amount — ragged_row
    sheet.append([3, "Gamma", 200])
    book.save(path)
    book.close()

    parsed_book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    rows = [list(row) for row in parsed_book["Data"].iter_rows(values_only=True)]
    parsed_book.close()

    locator = "demo.xlsx:sheet=Data!A1:C4"
    report = tablecheck.check_table("demo.xlsx", path, locator, rows,
                                    dpi=120)
    # Приманка: парсер «потерял» последнюю ячейку строки 3 — структурная
    # проверка обязана назвать ragged_row (номера строк — из разобранной
    # таблицы, а не молчание).
    bait_rows = [list(r) for r in rows]
    if len(bait_rows) > 2:
        bait_rows[2] = list(bait_rows[2])[:-1]
    bait = tablecheck.structural_checks(bait_rows)
    payload = {
        "card": "table-region-check",
        "date": "2026-12-28",
        "locator": locator,
        "rows": rows,
        "report": report,
        "bait_ragged": {"flags": bait["flags"], "problem_count": bait["problem_count"]},
        "limits": [
            "модель с изображением не подключена (LLMClient RAGRAF — только текст)",
            "структурные проверки не заменяют vision: ragged_row — симптом, не приговор",
            "данные не переписываются — только отчёт",
        ],
    }
    out_path = pathlib.Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")
    print(json.dumps({
        "verdict": report["verdict"],
        "crop": report["crop"],
        "structural": {"flags": report["structural"]["flags"],
                       "numeric_cells": report["structural"]["numeric_cells"]},
        "vision": report["vision"].get("status"),
        "out": str(out_path),
    }, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
