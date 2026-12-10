# -*- coding: utf-8 -*-
"""Добавить `with_schema` в публичные писатели слоя.

Зачем: `ensure_schema` вызывает `executescript`, а тот в sqlite3 сначала
фиксирует текущую транзакцию. Внутри записи прохода это означало бы частичную
запись слоя при отказе — ровно тот дефект, ради которого проход пишет одной
транзакцией. Поэтому схема создаётся ОДИН раз вызывающим, а писатели умеют её
не трогать.

Правка адресуется по тексту ВОКРУГ вызова, а не по номеру строки: в
`check_integrity` тоже есть `ensure_schema(conn)`, и замена «по совпадению»
задела бы его.
"""

from __future__ import annotations

from pathlib import Path

PATH = Path(__file__).resolve().parent / "docgraph.py"

SIGNATURES = [
    ("def add_entity(conn: sqlite3.Connection, rev_id: str, *, name: str, kind: str,\n"
     "               mentions: Iterable[Mention], commit: bool = True) -> str:",
     "def add_entity(conn: sqlite3.Connection, rev_id: str, *, name: str, kind: str,\n"
     "               mentions: Iterable[Mention], commit: bool = True,\n"
     "               with_schema: bool = True) -> str:"),
    ("def add_relation(conn: sqlite3.Connection, rev_id: str, *, src_entity_id: str,\n"
     "                 dst_entity_id: str, kind: str, mention: Mention,\n"
     "                 weight: float = 1.0, commit: bool = True) -> str:",
     "def add_relation(conn: sqlite3.Connection, rev_id: str, *, src_entity_id: str,\n"
     "                 dst_entity_id: str, kind: str, mention: Mention,\n"
     "                 weight: float = 1.0, commit: bool = True,\n"
     "                 with_schema: bool = True) -> str:"),
    ("def add_theme(conn: sqlite3.Connection, rev_id: str, *, title: str,\n"
     "              seed_entity_id: str, members: dict[str, float] | None,\n"
     "              built_by: str = \"\", commit: bool = True) -> str:",
     "def add_theme(conn: sqlite3.Connection, rev_id: str, *, title: str,\n"
     "              seed_entity_id: str, members: dict[str, float] | None,\n"
     "              built_by: str = \"\", commit: bool = True,\n"
     "              with_schema: bool = True) -> str:"),
]

BODIES = [
    ('    items = _checked_mentions(mentions, what=clean_name)\n    ensure_schema(conn)\n',
     '    items = _checked_mentions(mentions, what=clean_name)\n'
     '    if with_schema:\n        ensure_schema(conn)\n'),
    ('    items = _checked_mentions([mention], what=f"{src_entity_id} → {dst_entity_id}")\n'
     '    ensure_schema(conn)\n',
     '    items = _checked_mentions([mention], what=f"{src_entity_id} → {dst_entity_id}")\n'
     '    if with_schema:\n        ensure_schema(conn)\n'),
    ('    ensure_schema(conn)\n    tid = theme_id(seed_entity_id, weights)\n',
     '    if with_schema:\n        ensure_schema(conn)\n'
     '    tid = theme_id(seed_entity_id, weights)\n'),
]


def main() -> int:
    text = PATH.read_text(encoding="utf-8")
    for old, new in SIGNATURES + BODIES:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"вхождений {count} (нужно одно): {old[:70]}")
        text = text.replace(old, new, 1)
    PATH.write_text(text, encoding="utf-8", newline="\n")
    print("docgraph.py: with_schema добавлен в три писателя слоя")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
