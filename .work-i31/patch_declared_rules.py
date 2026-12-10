#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Объявить копии файла настроек машины узкой нормой и поправить адрес реестра.

Замер 27.10.2026: в `catalog/` лежит `settings.json.bak-20261027-190520` — копия
состояния, а не исходник продукта (её сделала миграция настроек). Проверка
«резервные копии исходников не разрослись» называет такую копию новой и даёт
предупреждение, потому что норма объявлена только для `config/*.yaml.bak-*`.

Норма добавляется узкой: каталог `catalog` ПЛЮС образец имени файла настроек.
Затем пересчитывается строка реестра проверок и адрес `:3850` в двух документах.

Запуск: python patch_declared_rules.py <живое дерево> [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
CHECK_ONLY = "--check" in sys.argv
DOCTRINE = ROOT / "tools/Invoke-ProjectDoctrine.ps1"

OLD = """    $declaredRules = @(
        @{ Dir = 'config'; Pattern = '\\.yaml\\.bak\\.\\d{8}-\\d{6}-[a-z]+$';
           Reason = 'копии настроек корпусов: их пишет панель, это состояние, а не исходник продукта' }
    )"""

NEW = """    # Замер 27.10.2026 (этап И31): в `catalog/` появилась копия файла настроек
    # машины (`settings.json.bak-20261027-190520`) — её сделала миграция
    # настроек, а не человек и не правка исходника. Норма объявлена узко: каталог
    # и образец имени ровно одного файла состояния.
    $declaredRules = @(
        @{ Dir = 'config'; Pattern = '\\.yaml\\.bak\\.\\d{8}-\\d{6}-[a-z]+$';
           Reason = 'копии настроек корпусов: их пишет панель, это состояние, а не исходник продукта' }
        @{ Dir = 'catalog'; Pattern = '^settings\\.json\\.bak-[^/\\\\]+$';
           Reason = 'копии файла настроек машины: состояние, а не исходник продукта; их делает миграция настроек' }
    )"""


def main() -> int:
    text = DOCTRINE.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    if text.count(OLD) != 1:
        raise SystemExit(f"блок объявленных норм найден {text.count(OLD)} раз (ожидалось 1)")
    old_line = next(index for index, line in enumerate(text.splitlines(), 1)
                    if line.startswith("$script:CheckFunctions = @("))
    updated = text.replace(OLD, NEW, 1)
    new_line = next(index for index, line in enumerate(updated.splitlines(), 1)
                    if line.startswith("$script:CheckFunctions = @("))
    print(f"реестр проверок: строка {old_line} → {new_line}")

    docs: list[tuple[Path, str]] = []
    for relative in ("AGENTS.md", "docs/AGENTS-context.md"):
        path = ROOT / relative
        body = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        old_ref = f"tools/Invoke-ProjectDoctrine.ps1:{old_line}"
        if body.count(old_ref) != 1:
            raise SystemExit(f"{relative}: адрес {old_ref} найден {body.count(old_ref)} раз")
        docs.append((path, body.replace(old_ref, f"tools/Invoke-ProjectDoctrine.ps1:{new_line}", 1)))
        print(f"{relative}: адрес приведён к {new_line}")

    if CHECK_ONLY:
        print("режим проверки: файлы не записаны")
        return 0
    for path, body in [(DOCTRINE, updated)] + docs:
        path.write_text(body, encoding="utf-8", newline="\n")
        data = path.read_bytes()
        print(f"{path.name}: {len(data)} байт, BOM={data[:3] == b'\xef\xbb\xbf'}, "
              f"CRLF={b'\r\n' in data}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
