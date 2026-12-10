"""Три правки по находкам чекера: путь в STORAGE.md, число операций, правило lexvec."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

STORAGE = ROOT / "docs/03_implementation/STORAGE.md"
STORAGE_OLD = "robocopy .ragraf → C:\\AutoClaw\\RAGRAF-storage-backup-20261030\\.ragraf"
STORAGE_NEW = "robocopy .ragraf → <резервный каталог вне дерева>\\.ragraf"

EDITIONS = ROOT / "tests/test_editions.py"
EDITIONS_OLD = 'check(len(BUILD_OPS) == 60, "операций в сборке — 60 (как в документах текущего состояния)",'
EDITIONS_NEW = 'check(len(BUILD_OPS) == 61, "операций в сборке — 61 (как в документах текущего состояния)",'

CHECKER = ROOT / "tools/Invoke-ProjectDoctrine.ps1"
CHECKER_OLD = """    $revisionsPath = Join-Path $script:ProjectRoot 'src/ragraf/revisions.py'
    if (Test-Path -LiteralPath $revisionsPath) {
        $examined++
        $revText = Get-ProjectText $revisionsPath
        if ($revText -notmatch 'chunk_text') {
            $problems.Add('ротация ревизий не удаляет chunk_text: текст копится по ревизиям и не освобождается')
        }
    }"""

CHECKER_NEW = """    $revisionsPath = Join-Path $script:ProjectRoot 'src/ragraf/revisions.py'
    if (Test-Path -LiteralPath $revisionsPath) {
        $examined++
        $revText = Get-ProjectText $revisionsPath
        # Правило проверяет СМЫСЛ, а не имя таблицы в тексте. До этапа 9 ротация
        # несла рукописный список таблиц, и проверка искала в нём слово
        # `chunk_text`. Список стал ВЫЧИСЛЯТЬСЯ по схеме (`storage.tables_with_rev`),
        # и поиск по имени перестал что-либо доказывать: он находил бы имя в
        # комментарии. Поэтому принимаются оба способа, и вычисляемый назван
        # первым: он покрывает любую таблицу с колонкой `rev_id`, включая ту,
        # которой сегодня ещё нет.
        if ($revText -notmatch 'tables_with_rev' -and $revText -notmatch 'chunk_text') {
            $problems.Add('ротация ревизий не удаляет текст чанков: ни вычисляемого списка таблиц (storage.tables_with_rev), ни таблицы chunk_text в коде нет')
        }
    }"""


def main() -> int:
    problems: list[str] = []
    for path, old, new, label in (
        (STORAGE, STORAGE_OLD, STORAGE_NEW, "STORAGE.md: путь бэкапа"),
        (EDITIONS, EDITIONS_OLD, EDITIONS_NEW, "test_editions.py: число операций"),
        (CHECKER, CHECKER_OLD, CHECKER_NEW, "чекер: правило lexvec"),
    ):
        text = path.read_text(encoding="utf-8")
        if text.count(old) != 1:
            problems.append(f"{label}: вхождений {text.count(old)}, ожидалось 1")
            continue
        path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
        print(f"исправлено: {label}")
    for problem in problems:
        print(f"СТОП: {problem}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
