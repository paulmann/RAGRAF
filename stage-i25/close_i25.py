# -*- coding: utf-8 -*-
"""Закрытие объявленного расхождения в RELEASE-SOURCES.md после публикации (этап И25).

До публикации абзац честно говорил: пять переводов разошлись с `main`, столбец
«совпадает» у них «нет». После публикации это перестало быть правдой — таблица
пересчитана на новой голове и все строки стали «да». Абзац, оставленный в прежнем
виде, описывал бы прошлое как текущее.

Запуск: python close_i25.py --head <полный sha1 опубликованной головы> [--dry]
"""
from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

DOC = Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\RELEASE-SOURCES.md")

OLD = (
    "**Правка 27.10.2026 (правило «`.ragraf` не попадает в git»).** Числа\n"
    "собственного индекса в переводах `README.{de,es,ru,hi,zh}.md` обновлены по записи\n"
    "`rev-0397` (861 файл / 5 165 узлов / 67 914 рёбер), поэтому пять переводов\n"
    "разошлись с публичным `main`: столбец «совпадает» у них стоит «нет» и это\n"
    "объявленное расхождение, а не забытая синхронизация. После публикации правки\n"
    "таблица пересчитывается на новой голове `main`, как это было с `d217aec`.\n"
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--head", required=True)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()

    text = io.open(DOC, encoding="utf-8").read()
    if OLD not in text:
        if "закрыла расхождение" in text:
            print("правка уже применена — расхождение названо закрытым")
            return 0
        print("ОТКАЗ: абзац о расхождении не найден в ожидаемом виде")
        return 2
    new = (
        "**Правка 27.10.2026 (правило «`.ragraf` не попадает в git»).** Числа\n"
        "собственного индекса в переводах `README.{de,es,ru,hi,zh}.md` обновлены по записи\n"
        "`rev-0397` (861 файл / 5 165 узлов / 67 914 рёбер), поэтому пять переводов\n"
        "разошлись с публичным `main`: до публикации этой правки столбец «совпадает» у них\n"
        "стоял «нет» — объявленное расхождение, а не забытая синхронизация. Публикация\n"
        f"этапа И25 (голова `{args.head[:12]}…`) расхождение закрыла: таблица пересчитана\n"
        "на новой голове, все 23 строки «да».\n"
    )
    text = text.replace(OLD, new, 1)
    if args.dry:
        print("--- репетиция ---")
        print(new)
        return 0
    io.open(DOC, "w", encoding="utf-8", newline="\n").write(text)
    print(f"записано: {DOC} ({len(text.encode('utf-8'))} б)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
