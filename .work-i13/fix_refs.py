"""Правка ссылок «файл:строка» в документах текущего состояния (ПРОМТ-И13, п.3).

Каждая замена проверяется на существование И на уникальность: если исходного
текста нет — скрипт падает, а не «правит похожее». Файлы пишутся LF без BOM.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

# (файл, что заменить, на что заменить) — простая форма: подстрока уникальна.
SIMPLE = [
    # AGENTS.md §1: адреса «как устроено в коде».
    ("AGENTS.md", "(`src/ragraf/config.py:580` — `ragraf_dir`)",
     "(`src/ragraf/config.py:821` — `ragraf_dir`)"),
    ("AGENTS.md", "(`src/ragraf/mcp_server.py:1556-1594`)",
     "(`src/ragraf/mcp_server.py:2326-2410`)"),
    ("AGENTS.md", "(`src/ragraf/mcp_server.py:871`)",
     "(`src/ragraf/mcp_server.py:1582-1595`)"),
    ("AGENTS.md", "(`src/ragraf/cpg.py:82-93`)", "(`src/ragraf/cpg.py:117-128`)"),
    ("AGENTS.md", "(`src/ragraf/edition.py:585`)", "(`src/ragraf/edition.py:713-775`)"),
    ("AGENTS.md", "`src/ragraf/joern_server.py:58-59`", "`src/ragraf/joern_server.py:60-64`"),
    ("AGENTS.md", "(`tools/ragraf.py:15-19`)", "(`tools/ragraf.py:27-33`)"),
    # AGENTS.md §3: контракт ответа.
    ("AGENTS.md", "`src/ragraf/cli.py:336-356`", "`src/ragraf/cli.py:443`"),
    # AGENTS.md §4: инварианты.
    ("AGENTS.md", "(`src/ragraf/config.py:707` — `list(DEFAULT_EXCLUDES) + <из конфига>`)",
     "(`src/ragraf/config.py:986` — `list(DEFAULT_EXCLUDES) + <из конфига>`)"),
    ("AGENTS.md", "(`src/ragraf/util.py:72-158`; обоснование в",
     "(`src/ragraf/util.py:162-197`; обоснование в"),
    ("AGENTS.md", "(`src/ragraf/dedupe.py:165-223`)", "(`src/ragraf/dedupe.py:191-225`)"),
    ("AGENTS.md", "(`src/ragraf/store.py:33-38`)", "(`src/ragraf/store.py:54-66`)"),
    ("AGENTS.md", "(`src/ragraf/watch.py:173`, `:539`)", "(`src/ragraf/watch.py:189`, `:623`)"),
    ("AGENTS.md", "(`src/ragraf/store.py:290`; удаления",
     "(`src/ragraf/store.py:416-431`; удаления"),
    ("AGENTS.md", "(`src/ragraf/revisions.py:173-197`)",
     "(`src/ragraf/revisions.py:240-254`)"),
    ("AGENTS.md", "(`src/ragraf/revisions.py:48`)", "(`src/ragraf/revisions.py:65`)"),
    ("AGENTS.md", "(`src/ragraf/config.py:789` бросает при другом значении)",
     "(`src/ragraf/config.py:1094-1097` бросает при другом значении)"),
    ("AGENTS.md", "(`src/ragraf/store.py:412-413`)", "(`src/ragraf/store.py:586`)"),
    # AGENTS.md §10: версия и токен панели.
    ("AGENTS.md", "(`pyproject.toml:7`, `src/ragraf/__init__.py:6`, `CITATION.cff:35`)",
     "(`pyproject.toml:7`, `src/ragraf/__init__.py:9`, `community/CITATION.cff:35`)"),
    ("AGENTS.md", "(`src/ragraf/admin_server.py:56`, `:459`)",
     "(`src/ragraf/admin_server.py:77`, `:2629`)"),
    ("AGENTS.md", "(`tools/Invoke-ProjectDoctrine.ps1:2386`)",
     "(`tools/Invoke-ProjectDoctrine.ps1:2426`)"),
    # AGENTS-TRAPS.md: ссылка без каталога не адресует файл; DDL таблицы node.
    ("AGENTS-TRAPS.md", "(`store.py:122-131`)", "(`src/ragraf/store.py:223-240`)"),
    # docs/AGENTS-context.md: то же число проверок.
    ("docs/AGENTS-context.md", "(`tools/Invoke-ProjectDoctrine.ps1:2386`)",
     "(`tools/Invoke-ProjectDoctrine.ps1:2426`)"),
]

# (файл, ожидаемая первая строка, старые строки, новые строки) — для блоков.
BLOCKS = [
    (
        "AGENTS.md",
        "4. **Контрольная сумма корпуса считается после схлопывания дублей, и оба",
        [
            "4. **Контрольная сумма корпуса считается после схлопывания дублей, и оба",
            "   потребителя берут файлы только из `corpus.scan`** (`src/ragraf/corpus.py:59-70`,",
            "   `:242-253`). Схлопывание обязано вызываться там же: перенос в индексатор или",
        ],
        [
            "4. **Контрольная сумма корпуса считается после схлопывания дублей, и оба",
            "   потребителя берут файлы только из `corpus.scan`** (`src/ragraf/corpus.py:74`,",
            "   `:138`; `src/ragraf/indexer.py:576`, `src/ragraf/watch.py:163`). Схлопывание",
            "   обязано вызываться там же: перенос в индексатор или",
        ],
    ),
    (
        "AGENTS.md",
        "11. **Реестр пишется из трёх мест** (`src/ragraf/cli.py:247`,",
        [
            "11. **Реестр пишется из трёх мест** (`src/ragraf/cli.py:247`,",
            "    `src/ragraf/watch.py:554`, `:614`). Любой новый путь, запускающий",
            "    индексатор, обязан записать результат через `catalog.record_run`",
            "    (`src/ragraf/catalog.py:235`) — иначе реестр покажет пустую ревизию и нули",
        ],
        [
            "11. **Реестр пишется из всех путей, запускающих индексатор** (`src/ragraf/cli.py:302`,",
            "    `src/ragraf/ensure.py:544`, `src/ragraf/admin_server.py:765`, сторож —",
            "    `src/ragraf/watch.py:648`); общая точка записи — `watch.record_index_run`",
            "    (`src/ragraf/watch.py:797`), дальше `catalog.record_run` (`src/ragraf/catalog.py:260`).",
        ],
    ),
]


def main() -> int:
    changed = 0
    for name, old, new in SIMPLE:
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ {name}: «{old[:60]}» встречается {count} раз")
            return 1
        text = text.replace(old, new)
        path.write_bytes(text.encode("utf-8"))
        changed += 1
        print(f"  {name}: {old[:52]}… → {new[:52]}…")

    for name, expected_first, old_lines, new_lines in BLOCKS:
        path = ROOT / name
        lines = path.read_text(encoding="utf-8").splitlines()
        hits = [i for i, line in enumerate(lines) if line == expected_first]
        if len(hits) != 1:
            print(f"ОТКАЗ {name}: якорь блока найден {len(hits)} раз")
            return 1
        start = hits[0]
        actual = lines[start:start + len(old_lines)]
        if actual != old_lines:
            print(f"ОТКАЗ {name}: блок не совпал\n  ожидалось: {old_lines}\n  факт:      {actual}")
            return 1
        lines[start:start + len(old_lines)] = new_lines
        path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
        changed += 1
        print(f"  {name}: блок {expected_first[:40]}… переписан ({len(old_lines)} → {len(new_lines)} строк)")

    print(f"замен: {changed}")
    for name in ("AGENTS.md", "AGENTS-TRAPS.md", "docs/AGENTS-context.md"):
        print(f"  {name}: {(ROOT / name).stat().st_size} байт")
    return 0


if __name__ == "__main__":
    sys.exit(main())
