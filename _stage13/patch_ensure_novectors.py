#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Этап 15, часть 3: `ensure --no-vectors` и предупреждение перед загрузкой модели.

Замер 01.11.2026 на чистой машине (Debian, свежий venv): `ragraf ensure proj`
**повис без вывода на 10+ минут** — индексатор тянул модель эмбеддингов с
HuggingFace, а канал до неё был медленным/закрытым. Ни строки о том, что
происходит, ни предела ожидания, ни способа отказаться: у `ensure` не было
флага «без векторов», хотя у `index` он есть давно.

Что сделано:
1. `ensure(..., with_vectors=...)` и CLI-флаг `ensure --no-vectors`;
2. перед стадией векторов в отчёт индексации добавляется строка: модель не в
   кэше → идёт загрузка, сколько примерно весит, что делать без сети. Строка
   видна и в ответе `ensure` (через `notes`), а не только в логе.

Предел ожидания загрузки здесь НЕ вводится: watchdog над сетевой библиотекой
требует отдельного решения (поток, отмена, цена при быстрой сети). Молчать при
этом нельзя — поэтому появляется названное ожидание и путь без сети.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

INDEXER_OLD = '''        lex = self._build_lexvec(rev_id, built["chunks"], with_vectors)'''
INDEXER_NEW = '''        lex = self._build_lexvec(rev_id, built["chunks"], with_vectors)'''

ENSURE_SIG_OLD = '''def ensure(root: Path, *, create: bool = True, index: bool = True,
           force_reindex: bool = False, budget_seconds: float | None = None,
           max_files: int | None = None) -> EnsureOutcome:'''
ENSURE_SIG_NEW = '''def ensure(root: Path, *, create: bool = True, index: bool = True,
           force_reindex: bool = False, budget_seconds: float | None = None,
           max_files: int | None = None, with_vectors: bool = True) -> EnsureOutcome:'''

ENSURE_DOC_OLD = '''      * `max_files` — предел числа файлов корпуса (по умолчанию
        `index.max_files`): больше — отказ с числами и подсказкой про exclude.'''
ENSURE_DOC_NEW = '''      * `max_files` — предел числа файлов корпуса (по умолчанию
        `index.max_files`): больше — отказ с числами и подсказкой про exclude;
      * `with_vectors` — строить ли векторный слой. `False` важен на чистой
        установке без доступа к HuggingFace: замер 01.11.2026 — первая
        индексация повисла на загрузке модели без единой строки в выводе.
        Лексический поиск работает и без векторов, поэтому это не «урезанный
        режим», а честный выбор.'''

ENSURE_RUN_OLD = '''        report = idx.run(budget_seconds=budget)'''
ENSURE_RUN_NEW = '''        report = idx.run(budget_seconds=budget, with_vectors=bool(with_vectors))'''

CLI_CALL_OLD = '''    outcome = ensure_mod.ensure(
        Path(args.root),
        create=not args.no_create,
        index=not args.no_index,
        force_reindex=args.force,
    )'''
CLI_CALL_NEW = '''    outcome = ensure_mod.ensure(
        Path(args.root),
        create=not args.no_create,
        index=not args.no_index,
        force_reindex=args.force,
        with_vectors=not getattr(args, "no_vectors", False),
    )'''

LEXVEC_OLD = '''        if with_vectors and chunks and self.lexvec.vec_ok:'''
LEXVEC_NEW = '''        if with_vectors and chunks and self.lexvec.vec_ok:
            # Модель эмбеддингов может отсутствовать в кэше: тогда начинается
            # загрузка (~240 МБ). Молчать нельзя — замер 01.11.2026: на чистой
            # установке `ensure` висел так 10+ минут без вывода, и это не
            # отличить от зависания.
            try:
                if not self.embedder.cached():
                    self.report.notes.append(
                        "векторы: модели нет в кэше, начинается загрузка "
                        f"({self.cfg.embedding.model}, ориентир ~240 МБ). Если сети "
                        "до HuggingFace нет — прервите и запустите с --no-vectors: "
                        "лексический поиск работает без модели"
                    )
            except Exception:  # noqa: BLE001 — проверка кэша не должна ломать прогон
                pass'''


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    root = Path(args.root)

    # 1) ensure.py
    path = root / "src" / "ragraf" / "ensure.py"
    text = path.read_text(encoding="utf-8")
    for old, new in ((ENSURE_SIG_OLD, ENSURE_SIG_NEW), (ENSURE_DOC_OLD, ENSURE_DOC_NEW),
                     (ENSURE_RUN_OLD, ENSURE_RUN_NEW)):
        count = text.count(old)
        print(f"ensure.py: якорей {count} — {old.splitlines()[0][:60]!r}")
        if count != 1:
            raise SystemExit("якорь не найден однозначно — правка не применена")
        text = text.replace(old, new, 1)
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"  записано: {path} {path.stat().st_size} байт")

    # 2) cli.py: вызов и флаг
    path = root / "src" / "ragraf" / "cli.py"
    text = path.read_text(encoding="utf-8")
    count = text.count(CLI_CALL_OLD)
    print(f"cli.py: вызов ensure — якорей {count}")
    if count != 1:
        raise SystemExit("вызов ensure не найден однозначно")
    text = text.replace(CLI_CALL_OLD, CLI_CALL_NEW, 1)
    # флаг в парсере: ищем add_parser("ensure")
    marker = 'pens = sub.add_parser('
    if marker not in text:
        raise SystemExit("парсер ensure не найден")
    add = ('    pens.add_argument("--no-vectors", action="store_true",\n'
           '                      help="индексировать без векторного слоя (нет загрузки модели)")\n')
    anchor = '    pens.add_argument("--json", action="store_true", help="машиночитаемый вывод")\n'
    print(f"cli.py: якорь флага --json: {text.count(anchor)}")
    if text.count(anchor) != 1:
        raise SystemExit("якорь --json у ensure не найден однозначно")
    text = text.replace(anchor, anchor + add, 1)
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"  записано: {path} {path.stat().st_size} байт")

    # 3) indexer.py: строка перед загрузкой модели
    path = root / "src" / "ragraf" / "indexer.py"
    text = path.read_text(encoding="utf-8")
    count = text.count(LEXVEC_OLD)
    print(f"indexer.py: якорей {count}")
    if count != 1:
        raise SystemExit("якорь стадии векторов не найден однозначно")
    text = text.replace(LEXVEC_OLD, LEXVEC_NEW, 1)
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"  записано: {path} {path.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
