# -*- coding: utf-8 -*-
"""Правки основного README, найденные при работе над переводами (этап И20).

1. Путь внутрь служебного каталога (`.staging/polygon_labels.json`) — публикуемый
   файл не должен ссылаться на сборочную копию: `tools/check_community_wrapper.py`
   считает это нарушением, и после того как `community/README.ru.md` стал копией
   README.md, правило сработало на зеркале.
2. Дата реестра корпусов: чекер (`Test-DocumentedNumbers`) требует, чтобы
   «по реестру на ДД.ММ.ГГГГ» совпадало с `catalog/catalog.json`.updated_at.
   Замер 27.10.2026: реестр обновлён 2026-10-27T00:28:55, а README говорил
   26.10.2026 — расхождение видел только чекер.

Правки идемпотентны: уже применённая пропускается с сообщением.
Запуск: python stage-i20/patch_readme.py [--apply]
"""
from __future__ import annotations

import argparse
from pathlib import Path

README = Path(r"C:\AutoClaw\RAGRAF\README.md")
BACKUP = Path(r"C:\AutoClaw\RAGRAF\.ragraf\backup-i20")

EDITS = [
    (
        "Приватная карта меток `C-*` → проекты лежит вне репозитория "
        "(`.staging/polygon_labels.json`).",
        "Приватная карта меток `C-*` → проекты лежит вне репозитория: она у автора "
        "и в поставку не входит.",
    ),
    (
        "**по реестру на 26.10.2026: 42 корпуса, 33 проиндексированы**",
        "**по реестру на 27.10.2026: 42 корпуса, 33 проиндексированы**",
    ),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    text = README.read_text(encoding="utf-8")
    if "\r\n" in text:
        raise SystemExit("README.md с CRLF — правка запрещена")

    updated = text
    applied = 0
    for old, new in EDITS:
        count = updated.count(old)
        if count == 0:
            if new in updated:
                print(f"уже применено: {new[:60]!r}")
                continue
            raise SystemExit(f"не найдено ни старого, ни нового: {old[:60]!r}")
        if count != 1:
            raise SystemExit(f"ожидалось одно вхождение, найдено {count}: {old[:60]!r}")
        updated = updated.replace(old, new)
        applied += 1
        print(f"правка: {old[:60]!r} → {new[:60]!r}")

    print(f"README.md: {len(text)} → {len(updated)} байт, правок {applied}")
    if not args.apply or updated == text:
        print("файл не записан" if not args.apply else "изменений нет")
        return 0

    BACKUP.mkdir(parents=True, exist_ok=True)
    (BACKUP / "README.md.bak-20261027-i20b").write_bytes(text.encode("utf-8"))
    README.write_bytes(updated.encode("utf-8"))
    print("записано: README.md (копия до правки: .ragraf/backup-i20/)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
