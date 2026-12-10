# -*- coding: utf-8 -*-
"""Этап И21, шаг 4: запись в RELEASE-SOURCES.md §1а и файл в списке очистки BOM.

Обе правки — вставка строк, ни один существующий абзац не удаляется.

Запуск: python stage-i21/apply_sources.py --root <дерево> [--dry]
"""
from __future__ import annotations

import argparse
from pathlib import Path

SOURCES = "docs/03_implementation/RELEASE-SOURCES.md"
BOM = "tools/check_bom_crlf.py"

SOURCES_ANCHOR = (
    "относительная ссылка, не находящая файла в поставке, — провал (до правки таких было 45).\n"
    "## 2. Решение по установщику"
)

SOURCES_NEW = (
    "относительная ссылка, не находящая файла в поставке, — провал (до правки таких было 45).\n"
    "\n"
    "**Состояние перевода — проверяемое свойство, а не обещание (этап И21, 27.10.2026).**\n"
    "Тридцать третья проверка чекера (`Test-TranslationStates`) вызывает\n"
    "`tools/check_translations.py` и падает, если зеркало `README.ru.md` разошлось с\n"
    "`README.md` хотя бы на строку; если у частичного перевода исчезла шапка или она\n"
    "называет меньше трёх недостающих пунктов; если вернулась ссылка `docs/ru/**` или\n"
    "`docs/DEFECTS.md`; если в примерах команд остался русский заполнитель; если\n"
    "кириллица появилась вне ярлыка «Русский»; если относительная ссылка — включая\n"
    "изображения — не находит файла в составе поставки. Проверка вдобавок сверяет\n"
    "перечень переводов в `community/` с тем, что инструмент осмотрел: новый файл\n"
    "`README.<язык>.md` не может остаться непроверенным при зелёном прогоне.\n"
    "\n"
    "Измерено в тот же день и исправлено: шапки четырёх переводов ссылались на\n"
    "`assets/social-preview.png`, которого не было ни в живом дереве, ни в поставке.\n"
    "Замер ссылок этапа И20 изображения не видел — шаблон ссылки исключал их\n"
    "(`(?<!!)`), поэтому обложка была битой у читателя при зелёном замере. Файл\n"
    "восстановлен из сохранённой копии `editions/legacy-v0.1.0/assets/` (sha256\n"
    "сверен) и внесён в манифест поставки; проверка сторожит и это. Прогон\n"
    "27.10.2026: 33 проверки, 0 ошибок, 0 предупреждений.\n"
    "## 2. Решение по установщику"
)

BOM_ANCHOR = (
    "    # Этап И17: документы единственной поставки и два уровня лицензии.\n"
    '    "tools/check_single_delivery.py",\n'
)

BOM_NEW = (
    "    # Этап И17: документы единственной поставки и два уровня лицензии.\n"
    '    "tools/check_single_delivery.py",\n'
    "    # Этап И21: состояние переводов README (33-я проверка чекера). Новый файл\n"
    "    # вне списка остался бы вне штатной очистки — так уже было с i18n.py.\n"
    '    "tools/check_translations.py",\n'
)


def patch(path: Path, anchor: str, replacement: str, dry: bool) -> int:
    text = path.read_text(encoding="utf-8")
    count = text.count(anchor)
    if count != 1:
        print(f"ОТКАЗ: {path.name}: место найдено {count} раз вместо одного")
        return 1
    updated = text.replace(anchor, replacement, 1)
    if not dry:
        path.write_bytes(updated.encode("utf-8"))
    print(f"правка: {path.name}: байт {len(text.encode('utf-8'))} → {len(updated.encode('utf-8'))}"
          f"{' (репетиция)' if dry else ''}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    root = Path(args.root)
    problems = patch(root / SOURCES, SOURCES_ANCHOR, SOURCES_NEW, args.dry)
    problems += patch(root / BOM, BOM_ANCHOR, BOM_NEW, args.dry)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
