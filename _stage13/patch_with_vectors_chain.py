#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Этап 15: провести `with_vectors` насквозь — ensure → check → run_reindex → Indexer.

Замер 01.11.2026 на чистой установке: `ragraf ensure --no-vectors proj` ответил
`ОШИБКА … NameError: name 'with_vectors' is not defined`. Причина: флаг был
добавлен в сигнатуру `ensure` и в один вызов `idx.run` (в ветви создания
корпуса), но не проведён через ветви «корпус известен» и «свежесть»:
`watch.check`/`run_reindex` о нём не знали.

Правка: параметр `with_vectors` получают `_ensure_existing`, `_ensure_new`,
`watch.check`, `watch.run_reindex`; в ветви «корпус известен» он передаётся в
`check`. Значение по умолчанию — True (как было), поэтому поведение без флага
не меняется.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

ENSURE_OLD_DISPATCH = '''    if category:
        return _ensure_existing(catalog, category, resolved, start,
                                index=index, force_reindex=force_reindex,
                                budget_seconds=budget_seconds, max_files=max_files)

    return _ensure_new(catalog, resolved, start, create=create, index=index,
                        budget_seconds=budget_seconds, max_files=max_files)'''

ENSURE_NEW_DISPATCH = '''    if category:
        return _ensure_existing(catalog, category, resolved, start,
                                index=index, force_reindex=force_reindex,
                                budget_seconds=budget_seconds, max_files=max_files,
                                with_vectors=with_vectors)

    return _ensure_new(catalog, resolved, start, create=create, index=index,
                        budget_seconds=budget_seconds, max_files=max_files,
                        with_vectors=with_vectors)'''

EXISTING_SIG_OLD = '''def _ensure_existing(catalog: Catalog, category: str, root: Path, start: float, *,
                     index: bool, force_reindex: bool,
                     budget_seconds: float | None = None,
                     max_files: int | None = None) -> EnsureOutcome:'''
EXISTING_SIG_NEW = '''def _ensure_existing(catalog: Catalog, category: str, root: Path, start: float, *,
                     index: bool, force_reindex: bool,
                     budget_seconds: float | None = None,
                     max_files: int | None = None,
                     with_vectors: bool = True) -> EnsureOutcome:'''

NEW_SIG_OLD = '''def _ensure_new(catalog: Catalog, root: Path, start: float, *, create: bool,
                index: bool, budget_seconds: float | None = None,
                max_files: int | None = None) -> EnsureOutcome:'''
NEW_SIG_NEW = '''def _ensure_new(catalog: Catalog, root: Path, start: float, *, create: bool,
                index: bool, budget_seconds: float | None = None,
                max_files: int | None = None, with_vectors: bool = True) -> EnsureOutcome:'''

CHECK_CALL_OLD = '''    fresh = watch_mod.check(cfg, category, auto_reindex=True,
                            force=force_reindex, use_cache=not force_reindex,'''

CHECK_CALL_NEW = '''    fresh = watch_mod.check(cfg, category, auto_reindex=True,
                            force=force_reindex, use_cache=not force_reindex,
                            with_vectors=with_vectors,'''

WATCH_SIG_OLD = '''def check(
    cfg: ProjectConfig,
    category: str | None = None,
    *,
    auto_reindex: bool = True,
    force: bool = False,
    use_cache: bool = True,
    budget_seconds: float | None = None,
) -> Freshness:'''
WATCH_SIG_NEW = '''def check(
    cfg: ProjectConfig,
    category: str | None = None,
    *,
    auto_reindex: bool = True,
    force: bool = False,
    use_cache: bool = True,
    budget_seconds: float | None = None,
    with_vectors: bool = True,
) -> Freshness:'''

REINDEX_SIG_OLD = '''def run_reindex(
    cfg: ProjectConfig, category: str, *, trigger: str = "guard", mode: str = "full",
    budget_seconds: float | None = None,
    state: "CorpusState | None" = None,
    recorded: dict[str, Any] | None = None,
) -> tuple[bool, str, float, str]:'''
REINDEX_SIG_NEW = '''def run_reindex(
    cfg: ProjectConfig, category: str, *, trigger: str = "guard", mode: str = "full",
    budget_seconds: float | None = None,
    state: "CorpusState | None" = None,
    recorded: dict[str, Any] | None = None,
    with_vectors: bool = True,
) -> tuple[bool, str, float, str]:'''


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    root = Path(args.root)

    def patch(rel: str, pairs: list[tuple[str, str]]) -> None:
        path = root / rel
        text = path.read_text(encoding="utf-8")
        for old, new in pairs:
            count = text.count(old)
            print(f"{rel}: якорей {count} — {old.splitlines()[0][:64]!r}")
            if count != 1:
                raise SystemExit(f"{rel}: якорь не найден однозначно — правка не применена")
            text = text.replace(old, new, 1)
        out = path.with_name(path.name + ".new")
        out.write_text(text, encoding="utf-8", newline="\n")
        os.replace(out, path)
        print(f"  записано: {path} {path.stat().st_size} байт")

    patch("src/ragraf/ensure.py", [
        (ENSURE_OLD_DISPATCH, ENSURE_NEW_DISPATCH),
        (EXISTING_SIG_OLD, EXISTING_SIG_NEW),
        (NEW_SIG_OLD, NEW_SIG_NEW),
        (CHECK_CALL_OLD, CHECK_CALL_NEW),
    ])
    patch("src/ragraf/watch.py", [
        (WATCH_SIG_OLD, WATCH_SIG_NEW),
        (REINDEX_SIG_OLD, REINDEX_SIG_NEW),
    ])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
