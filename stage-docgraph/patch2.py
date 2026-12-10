# -*- coding: utf-8 -*-
"""Разложить этап 2 (извлечение фактов) по живому дереву C:/AutoClaw/RAGRAF.

Что делает:
  * копирует новый модуль `docgraph_extract.py` и обновлённый `docgraph.py`
    (у `add_entity`/`add_relation`/`add_theme` появился параметр `commit`);
  * проводит `--doc-graph` через разбор аргументов и через `cmd_index`/`cmd_reindex`;
  * делает `ragraf docgraph build` исполняющим проход, а не отказывающим;
  * добавляет стадию `docgraph` в индексатор.

Каждая вставка — по точному тексту с проверкой «ровно одно вхождение». Ноль или
два — отказ целиком: «примерно там» и есть способ разложить правку не туда.

Запуск: python patch2.py [--check]
"""

from __future__ import annotations

import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_PATCH_ROOT") or r"C:\AutoClaw\RAGRAF")
STAGE = Path(__file__).resolve().parent
CHECK_ONLY = "--check" in sys.argv
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage2"

TOUCHED: list[str] = []


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def backup(path: Path) -> None:
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / path.name)


def replace(path: Path, old: str, new: str, *, label: str) -> None:
    text = read(path)
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: вхождений {count}, а должно быть одно:\n{old[:160]}")
    if CHECK_ONLY:
        print(f"  якорь один: {label}")
        return
    backup(path)
    write(path, text.replace(old, new, 1))
    TOUCHED.append(label)
    print(f"  {label}")


# --- cmd_index: передать флаг в индексатор ---------------------------------
INDEX_OLD = """    idx = Indexer(cfg)
    try:
        report = idx.run(with_vectors=not args.no_vectors, limit_files=args.limit_files)
    finally:
        idx.close()
    data = report.to_dict()
"""

INDEX_NEW = """    idx = Indexer(cfg)
    try:
        report = idx.run(with_vectors=not args.no_vectors,
                         limit_files=args.limit_files,
                         doc_graph=bool(getattr(args, "doc_graph", False)))
    finally:
        idx.close()
    data = report.to_dict()
"""

REINDEX_OLD = """    idx = Indexer(cfg)
    try:
        report = idx.run(with_vectors=not args.no_vectors, limit_files=args.limit_files)
    finally:
        idx.close()
    if report.ok:
"""

REINDEX_NEW = """    idx = Indexer(cfg)
    try:
        report = idx.run(with_vectors=not args.no_vectors,
                         limit_files=args.limit_files,
                         doc_graph=bool(getattr(args, "doc_graph", False)))
    finally:
        idx.close()
    if report.ok:
"""

PARSER_INDEX_OLD = """    pi.add_argument("--limit-files", type=int, default=None, help="ограничить число файлов (пилотная ревизия)")
    pi.set_defaults(func=cmd_index)
"""

PARSER_INDEX_NEW = """    pi.add_argument("--limit-files", type=int, default=None, help="ограничить число файлов (пилотная ревизия)")
    # Документный граф: проход по документам через LLM. Флаг выключен по
    # умолчанию, потому что это ПЛАТНЫЕ обращения и первая стадия, которая
    # ходит в сеть. Без флага поведение индексации не меняется ни на байт.
    pi.add_argument("--doc-graph", dest="doc_graph", action="store_true",
                    help="собрать документный граф (извлечение фактов через LLM)")
    pi.set_defaults(func=cmd_index)
"""

PARSER_REINDEX_OLD = """    pr.add_argument("--limit-files", type=int, default=None)
    pr.set_defaults(func=cmd_reindex)
"""

PARSER_REINDEX_NEW = """    pr.add_argument("--limit-files", type=int, default=None)
    pr.add_argument("--doc-graph", dest="doc_graph", action="store_true",
                    help="собрать документный граф (извлечение фактов через LLM)")
    pr.set_defaults(func=cmd_reindex)
"""

BUILD_OLD = """    action = str(getattr(args, "docgraph_action", "") or "status")
    if action == "build" and not getattr(args, "dry_run", False):
        print("docgraph build: извлечение сущностей и отношений появится этапом 2 "
              "плана «Агентские интеграции и документный граф». Сейчас доступен "
              "только сухой прогон:\\n"
              "  python tools/ragraf.py -p <config> docgraph build --dry-run",
              file=sys.stderr)
        return EXIT_USAGE
    try:
        if action == "status":
            data = docgraph_mod.build_status(cfg)
        else:
            data = docgraph_mod.build_plan(cfg, limit=getattr(args, "limit", None))
"""

BUILD_NEW = """    action = str(getattr(args, "docgraph_action", "") or "status")
    try:
        if action == "status":
            data = docgraph_mod.build_status(cfg)
        elif getattr(args, "dry_run", False):
            data = docgraph_mod.build_plan(cfg, limit=getattr(args, "limit", None))
        else:
            data = _run_docgraph_build(cfg, limit=getattr(args, "limit", None))
"""

RETURN_OLD = """    if args.json:
        _print(data, True)
        return EXIT_OK
    _print_docgraph(data)
    return EXIT_OK
"""

RETURN_NEW = """    if args.json:
        _print(data, True)
    else:
        _print_docgraph(data)
    # Код возврата называет ФАКТ, и только у сборки. У `status` и сухого
    # прогона он всегда успешный: это отчёты, а не работа. Молчаливый ноль при
    # отказе провайдера означал бы «всё хорошо» там, где не собрано ничего.
    if action == "build" and not getattr(args, "dry_run", False):
        return EXIT_OK if data.get("collected") else EXIT_ERROR
    return EXIT_OK
"""

HELPER_ANCHOR = """def cmd_docgraph(args: argparse.Namespace, cfg: ProjectConfig) -> int:
"""

HELPER_NEW = '''def _run_docgraph_build(cfg: ProjectConfig, limit: int | None = None) -> dict:
    """Выполнить проход извлечения по активной ревизии.

    Ревизия берётся из паспорта (`rev.json`) — той же, по которой отвечают
    операции чтения. Проход пишет слой В АКТИВНУЮ ревизию: так же поступает
    живой слой баз (`cmd_db`), и второй ревизии ради фактов никто не заводит.
    """
    from . import docgraph as docgraph_mod
    from . import docgraph_extract as extract_mod
    from .facade import Facade

    facade = Facade(cfg, tool="cli", telemetry=False, watch=False)
    try:
        rev = facade.current_rev()
    finally:
        facade.close()
    if not rev:
        return {
            "op": "docgraph_build", "index_rev": "", "collected": False,
            "skipped": False, "code": "no_revision",
            "reason": "в корпусе нет активной ревизии: сначала `ragraf index`",
            "llm": {"state": "unknown", "configured": False,
                    "reason": "проверка не выполнялась"},
            "stats": {"chunks": 0, "calls": 0, "cache_hits": 0, "entities": 0,
                      "mentions": 0, "relations": 0,
                      "would_write": {"entities": 0, "mentions": 0, "relations": 0},
                      "rejected": {}},
            "notes": [], "seconds": 0.0,
            "fingerprint": docgraph_mod.current_fingerprint(),
        }
    return extract_mod.run(cfg, str(rev), limit=limit)


def cmd_docgraph(args: argparse.Namespace, cfg: ProjectConfig) -> int:
'''

PRINTER_OLD = """    plan = data.get("plan") or {}
    if plan:
"""

PRINTER_NEW = """    stats = data.get("stats") or {}
    if stats:
        would = stats.get("would_write") or {}
        print(f"  проход: чанков {stats.get('chunks', 0)}, "
              f"отправлено {stats.get('chunks_sent', 0)}, "
              f"вызовов {stats.get('calls', 0)}, из кэша {stats.get('cache_hits', 0)}")
        print(f"  слой: сущностей {stats.get('entities', 0)}, "
              f"упоминаний {stats.get('mentions', 0)}, "
              f"отношений {stats.get('relations', 0)}"
              + ("" if not would.get("entities") else
                 f"; к записи было: сущностей {would.get('entities')}, "
                 f"упоминаний {would.get('mentions')}, "
                 f"отношений {would.get('relations')}")
              + (" (пропущено: вход не изменился)" if data.get("skipped") else ""))
        rejected = stats.get("rejected") or {}
        if rejected:
            print("  отказы разбора: " + ", ".join(
                f"{k}={v}" for k, v in sorted(rejected.items())))
    if (data.get("op") == "docgraph_build" and not data.get("collected")
            and data.get("reason")):
        print(f"  НЕ СОБРАНО ({data.get('code') or 'код не назван'}): {data['reason']}")
    plan = data.get("plan") or {}
    if plan:
"""

INDEXER_SIG_OLD = """    def run(self, *, with_vectors: bool = True, limit_files: int | None = None,
            budget_seconds: float | None = None) -> IndexReport:
"""

INDEXER_SIG_NEW = """    def run(self, *, with_vectors: bool = True, limit_files: int | None = None,
            budget_seconds: float | None = None,
            doc_graph: bool = False) -> IndexReport:
        \"\"\"Полный прогон. `doc_graph` включает проход извлечения фактов.

        Флаг, а не настройка: это единственная стадия, которая ходит в сеть и
        стоит денег. Умолчание `False` означает, что без явного согласия
        индексация ведёт себя ровно как прежде.
        \"\"\"
"""

INDEXER_STAGE_OLD = """            return self.report
        if budget_over("lexvec"):
            return self.report
        t0 = time.perf_counter()
        lex = self._build_lexvec(rev_id, built["chunks"], with_vectors)
"""

INDEXER_STAGE_NEW = """            return self.report
        # --- стадия 6б: документный граф (этап 2, только с флагом) ---
        # Стоит ПОСЛЕ записи документных чанков (иначе адресовать упоминания
        # некуда) и ДО лексики (там уже нечего ждать). Отказ прохода не
        # прерывает прогон: кодовый слой от него не зависит, а причина попадает
        # в заметки и в запись стадии — «не собрано» остаётся отличимым от
        # «собрано и пусто».
        if doc_graph:
            t_graph = time.perf_counter()
            from . import docgraph_extract as extract_mod

            graph_info = extract_mod.run(self.cfg, rev_id, limit=limit_files)
            graph_note = extract_mod.describe(graph_info)
            self._stage(rev_id, "docgraph",
                        round(time.perf_counter() - t_graph, 3),
                        int((graph_info.get("stats") or {}).get("entities") or 0),
                        note=graph_note)
            self.report.notes.append(graph_note)
            self.report.docgraph = graph_info
        if budget_over("lexvec"):
            return self.report
        t0 = time.perf_counter()
        lex = self._build_lexvec(rev_id, built["chunks"], with_vectors)
"""


def main() -> int:
    if not LIVE.is_dir():
        raise SystemExit(f"нет живого дерева {LIVE}")

    # 1. Модули.
    for name in ("docgraph.py", "docgraph_extract.py"):
        target = LIVE / "src" / "ragraf" / name
        if CHECK_ONLY:
            print(f"  модуль: {target.name} "
                  f"({'уже есть, будет заменён' if target.exists() else 'новый'})")
            continue
        if target.exists():
            backup(target)
        shutil.copyfile(STAGE / name, target)
        print(f"  модуль: {target.name}")

    cli = LIVE / "src" / "ragraf" / "cli.py"
    indexer = LIVE / "src" / "ragraf" / "indexer.py"

    print("cli.py:")
    replace(cli, INDEX_OLD, INDEX_NEW, label="cmd_index: флаг doc_graph")
    replace(cli, REINDEX_OLD, REINDEX_NEW, label="cmd_reindex: флаг doc_graph")
    replace(cli, PARSER_INDEX_OLD, PARSER_INDEX_NEW, label="разбор: index --doc-graph")
    replace(cli, PARSER_REINDEX_OLD, PARSER_REINDEX_NEW,
            label="разбор: reindex --doc-graph")
    replace(cli, BUILD_OLD, BUILD_NEW, label="cmd_docgraph: build исполняет проход")
    replace(cli, RETURN_OLD, RETURN_NEW, label="cmd_docgraph: код возврата по факту")
    replace(cli, HELPER_ANCHOR, HELPER_NEW, label="cmd_docgraph: помощник сборки")
    replace(cli, PRINTER_OLD, PRINTER_NEW, label="_print_docgraph: числа прохода")

    print("indexer.py:")
    replace(indexer, INDEXER_SIG_OLD, INDEXER_SIG_NEW, label="run: параметр doc_graph")
    replace(indexer, INDEXER_STAGE_OLD, INDEXER_STAGE_NEW, label="стадия docgraph")

    print(f"\nвсего правок: {len(TOUCHED)}; резервные копии — {BACKUP}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
