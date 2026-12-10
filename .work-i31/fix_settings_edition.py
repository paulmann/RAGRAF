#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Снять машинную настройку `edition` из catalog/settings.json.

Измеренный дефект (27.10.2026): SettingsStore.save() (src/ragraf/settings.py:396)
записывает ВСЕ ключи STORE_KEYS, включая заполненные умолчаниями при load()
(строка 386). Поэтому любое сохранение настроек делает умолчание явным, а
edition.declared_edition() (src/ragraf/edition.py:641) читает файл, чтобы
отличить «владелец выбрал community» от «ничего не выбрано», — и понижает
действующую лицензию pro/enterprise до community. Замер: три свойства
tests/test_editions.py и восемь tests/test_external_access.py красные.

Скрипт удаляет ТОЛЬКО ключ `edition` (значение равно изданию по умолчанию,
поэтому поведение продукта не меняется) и не трогает остальные настройки.
Песочница обязательна: сначала --sandbox, затем боевой прогон.

Запуск: python fix_settings_edition.py [--sandbox | --apply] [<путь>]
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

DEFAULT = r"C:\AutoClaw\RAGRAF\catalog\settings.json"


def edit(path: Path) -> dict:
    raw = json.loads(path.read_text(encoding="utf-8"))
    settings = raw.get("settings")
    if not isinstance(settings, dict):
        raise SystemExit(f"{path}: нет раздела settings — правится не тот файл")
    if "edition" not in settings:
        print(f"{path}: ключа edition нет — править нечего")
        return raw
    print(f"{path}: edition={settings['edition']!r} будет снят")
    settings.pop("edition")
    return raw


def main(argv: list[str]) -> int:
    mode = "sandbox" if "--sandbox" in argv else ("apply" if "--apply" in argv else "")
    paths = [item for item in argv if not item.startswith("--")]
    target = Path(paths[0]) if paths else Path(DEFAULT)
    if not mode:
        print("укажите --sandbox или --apply")
        return 2

    if mode == "sandbox":
        box = Path(__file__).with_name("sandbox-settings.json")
        shutil.copy2(target, box)
        data = edit(box)
        box.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8", newline="\n")
        json.loads(box.read_text(encoding="utf-8"))
        print(f"песочница: {box} — JSON разобран, ключей в settings {len(data['settings'])}")
        return 0

    backup = target.with_name(target.name + ".bak-i31-edition")
    if not backup.exists():
        shutil.copy2(target, backup)
        print(f"резервная копия: {backup}")
    data = edit(target)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8", newline="\n")
    check = json.loads(target.read_text(encoding="utf-8"))
    print(f"записано: {target} — JSON разобран, ключей в settings {len(check['settings'])}, "
          f"edition {'есть' if 'edition' in check['settings'] else 'нет'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
