"""Переводы README возвращаются в живое дерево.

Найдено разведкой публикации: в репозитории `paulmann/RAGRAF` (f58da22,
«six-language README set») лежат README.de.md, README.es.md, README.hi.md,
README.zh.md, а в живом дереве их НЕТ и в манифесте для них нет включения.
Публикация «как собрано» удалила бы четыре файла владельца — прямое нарушение
§10.9 и потеря работы.

Файлы переносятся БАЙТАМИ из клона публикации (сверка sha256 до и после), в
манифест добавляются четыре включения, в таблицу источников — четыре строки,
в список чистки — четыре имени.
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
CLONE = Path(__import__("tempfile").gettempdir()) / "i15-pub-survey"
NAMES = ["README.de.md", "README.es.md", "README.hi.md", "README.zh.md"]
COMMIT = "59ec2618a6225fa83bebed20fc6c0d190f62512d"

MANIFEST = ROOT / "tools/release/manifest.toml"
SOURCES = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"
BOM = ROOT / "tools/check_bom_crlf.py"

ANCHOR = '''[[include]]
from = "community/README.ru.md"
to = "README.ru.md"'''

NEW_INCLUDES = '''# Переводы README (четыре языка): публикуются с 26.10.2026 и в живом дереве, и в
# поставке. До этого они существовали ТОЛЬКО в публикации, и сборка «как собрано»
# удаляла бы их из репозитория — найдено разведкой публикации (§10.9).

[[include]]
from = "community/README.de.md"
to = "README.de.md"

[[include]]
from = "community/README.es.md"
to = "README.es.md"

[[include]]
from = "community/README.hi.md"
to = "README.hi.md"

[[include]]
from = "community/README.zh.md"
to = "README.zh.md"

[[include]]
from = "community/README.ru.md"
to = "README.ru.md"'''

SOURCES_ANCHOR = "| community/README.ru.md |"
BOM_ANCHOR = '    "community/README.ru.md",'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    if not CLONE.is_dir():
        print(f"ОТКАЗ: нет клона публикации {CLONE}")
        return 1

    # 1. Перенос байтов
    for name in NAMES:
        source = CLONE / name
        target = ROOT / "community" / name
        if not source.is_file():
            print(f"ОТКАЗ: в клоне нет {name}")
            return 1
        if target.exists():
            print(f"  {name}: уже в живом дереве, пропуск")
            continue
        shutil.copy2(source, target)
        if sha(source) != sha(target):
            print(f"ОТКАЗ: {name} перенесён с расхождением байтов")
            return 1
        print(f"  community/{name}: {target.stat().st_size} Б, sha256 совпал")

    # 2. Включения в манифест
    text = MANIFEST.read_text(encoding="utf-8")
    if text.count(ANCHOR) != 1:
        print(f"ОТКАЗ манифест: якорь встречается {text.count(ANCHOR)} раз")
        return 1
    if 'from = "community/README.de.md"' not in text:
        text = text.replace(ANCHOR, NEW_INCLUDES)
        old_count = "Обвязка поставки: 18 файлов из community/**"
        if text.count(old_count) == 1:
            text = text.replace(old_count, "Обвязка поставки: 22 файла из community/**")
        MANIFEST.write_bytes(text.encode("utf-8"))
        print("  манифест: 4 включения переводов, счёт обвязки 18 → 22")

    # 3. Строки таблицы источников
    text = SOURCES.read_text(encoding="utf-8")
    rows = []
    for name in NAMES:
        digest = sha(ROOT / "community" / name)
        rows.append(f"| community/{name} | https://github.com/paulmann/RAGRAF/blob/{COMMIT}/{name} "
                    f"| {digest} | {digest} | да | {name} |")
    for name, row in zip(NAMES, rows):
        if f"| community/{name} " in text:
            print(f"  таблица: строка для {name} уже есть")
            continue
        if text.count(SOURCES_ANCHOR) != 1:
            print("ОТКАЗ таблица: якорь встречается не один раз")
            return 1
        text = text.replace(SOURCES_ANCHOR, row + "\n" + SOURCES_ANCHOR)
        print(f"  таблица источников: строка для {name}")

    # 4. Список штатной чистки
    bom = BOM.read_text(encoding="utf-8")
    if BOM_ANCHOR not in bom:
        print("ОТКАЗ check_bom_crlf: якорь не найден")
        return 1
    if '"community/README.de.md"' not in bom:
        additions = "".join(f'    "community/{name}",\n' for name in NAMES)
        bom = bom.replace(BOM_ANCHOR, additions + BOM_ANCHOR)
        print("  check_bom_crlf: 4 перевода добавлены в штатную чистку")

    SOURCES.write_bytes(text.encode("utf-8"))
    BOM.write_bytes(bom.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
