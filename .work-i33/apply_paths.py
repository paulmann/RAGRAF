"""И33, этап 7: единый путь состояния — применение к живому дереву.

Каждая замена проверяется на РОВНО одно вхождение, иначе скрипт падает и
ничего не пишет. Перед записью файл копируется в `.bak-20261030-stage7`.
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
HERE = Path(__file__).resolve().parent
STAMP = "bak-20261030-stage7"

PATCHES = [
    (
        "src/ragraf/settings.py",
        [("from . import util\n",
          "from . import paths\nfrom . import util\n")],
        [('        self.path = path or (Path(__file__).resolve().parents[2] / "catalog" / "settings.json")',
          '        # Путь состояния выбирает `paths`: иначе прогон в песочнице пишет в\n'
          '        # живой `catalog/settings.json` (измерено 30.10.2026, этап 7).\n'
          '        self.path = Path(path) if path else paths.settings_path()')],
    ),
    (
        "src/ragraf/catalog.py",
        [("from . import registry_facts\n",
          "from . import paths\nfrom . import registry_facts\n")],
        [("        self.path = path or (Path(__file__).resolve().parents[2] / \"catalog\" / \"catalog.json\")",
          "        # Реестр — файл состояния: путь выбирает `paths` (см. этап 7).\n"
          "        self.path = Path(path) if path else paths.state_file(\"catalog.json\")")],
    ),
    (
        "src/ragraf/sources.py",
        [("from . import util\n",
          "from . import paths\nfrom . import util\n")],
        [('CATALOG_DIR = REPO / "catalog"',
          'CATALOG_DIR = paths.catalog_dir()')],
    ),
]


def main() -> int:
    src_new = HERE / "paths.py"
    target = REPO / "src" / "ragraf" / "paths.py"
    text = src_new.read_text(encoding="utf-8")
    if target.exists() and target.read_text(encoding="utf-8") == text:
        print(f"без изменений: {target}")
    else:
        if target.exists():
            shutil.copy2(target, target.with_name(target.name + "." + STAMP))
        target.write_text(text, encoding="utf-8", newline="\n")
        print(f"записан: {target} ({len(text)} символов)")

    for rel, imports, edits in PATCHES:
        path = REPO / rel
        data = path.read_text(encoding="utf-8")
        before = data
        for old, new in edits:
            count = data.count(old)
            if count != 1:
                raise SystemExit(f"{rel}: ожидалось 1 вхождение, найдено {count}: {old[:70]!r}")
            data = data.replace(old, new)
        for old, new in imports:
            count = data.count(old)
            if count != 1:
                raise SystemExit(f"{rel}: импорт не единственный ({count}): {old[:50]!r}")
            data = data.replace(old, new)
        if data == before:
            print(f"без изменений: {path}")
            continue
        shutil.copy2(path, path.with_name(path.name + "." + STAMP))
        path.write_text(data, encoding="utf-8", newline="\n")
        digest = hashlib.sha256(data.encode("utf-8")).hexdigest()[:12]
        print(f"правлен: {rel}  sha256={digest}  резервная копия: {path.name}.{STAMP}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
