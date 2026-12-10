# -*- coding: utf-8 -*-
"""Этап 3: две операции чтения документного графа и гейт изданий.

Что делает:
  * кладёт `docgraph_ops.py` в пакет;
  * добавляет в фасад `op_entity_neighbors` и `op_doc_relations` — проверку
    издания делает общая обёртка фасада, потому что возможность объявлена в
    данных слоя изданий;
  * объявляет операции в `OPS`, в разборе CLI и в MCP (`TOOLS`, `_TOOL_META`,
    `_handlers`);
  * закрывает гейтом ПРОХОД извлечения: возможность `doc-graph` объявлена и в
    данных, и в двух путях запуска — `index --doc-graph` и `docgraph build`.
    Половина гейта (чтение закрыто, построение открыто) была бы дырой;
  * добавляет запись `doc-graph` в базовую линию изданий.

Каждая вставка — по точному тексту с проверкой «ровно одно вхождение».

Запуск: python patch3.py [--check]
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_PATCH_ROOT") or r"C:\AutoClaw\RAGRAF")
STAGE = Path(__file__).resolve().parent
CHECK_ONLY = "--check" in sys.argv
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage3"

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


# --- фасад: две операции ---------------------------------------------------
FACADE_ANCHOR = '    def op_doc_ocr(self, path: str = "") -> dict:\n'

FACADE_CODE = '''    def _docgraph_layer(self, env: "Envelope"):
        """Соединение слоя документного графа либо готовый конверт отказа.

        Три состояния названы раздельно: индекса нет, таблиц слоя нет, таблицы
        есть и пусты. Это не педантизм: «слой не собран» требует прохода, «слой
        пуст» — проверки настройки LLM, и один текст на оба случая увёл бы не
        туда.
        """
        rev = self.current_rev()
        if not rev:
            return None, self._no_index(env)
        if self._doc_conn() is None:
            env.found = False
            env.error = ("слой документного графа не построен в этой ревизии: таблиц "
                         "`entity`/`entity_mention` нет. Выполните `docgraph build` "
                         "или `index --doc-graph`")
            return None, env.to_dict()
        from . import docgraph_ops

        state = docgraph_ops.layer_state(self.lexvec.conn, rev)
        if not state.get("built"):
            env.found = False
            env.error = str(state.get("reason") or "слой документного графа пуст")
            env.extra["layer"] = state
            return None, env.to_dict()
        env.extra["layer"] = state
        return self.lexvec.conn, None

    def op_entity_neighbors(self, entity: str, depth: int = 1, kind: str = "entity",
                            limit: int = 50) -> dict:
        """Соседи сущности по документному графу: каждый с адресом цитаты.

        Возможность объявлена изданием Pro (`doc-graph`), поэтому на Community
        вызов получает отказ слоя изданий с названием нужного издания — ДО
        чтения слоя. Проверку делает общая обёртка фасада: она одна на все
        операции, и забыть её в новой операции невозможно.
        """
        env = self.make_env("entity_neighbors")
        conn, refusal = self._docgraph_layer(env)
        if refusal is not None:
            return refusal
        from . import docgraph_ops

        rev = str(self.current_rev())
        data = docgraph_ops.entity_neighbors(conn, rev, entity, depth=depth,
                                            kind=kind, limit=limit)
        env.result = data
        env.found = bool(data.get("neighbors"))
        if not env.found:
            env.limits.append(str(data.get("reason") or "соседей не найдено"))
        env.extra["limits_declared"] = {
            "depth": [1, docgraph_ops.MAX_DEPTH],
            "limit": [1, docgraph_ops.MAX_LIMIT],
            "citations_per_fact": docgraph_ops.MAX_CITATIONS,
        }
        return env.to_dict()

    def op_doc_relations(self, doc: str | None = None, entity: str | None = None,
                         limit: int = 50) -> dict:
        """Связи документов через общие сущности: адреса с обеих сторон.

        Нужен ровно один вход (`doc` или `entity`). Оба сразу — ошибка вызова, а
        не «взяли первый»: у двух входов разный смысл ответа.
        """
        env = self.make_env("doc_relations")
        conn, refusal = self._docgraph_layer(env)
        if refusal is not None:
            return refusal
        from . import docgraph_ops

        rev = str(self.current_rev())
        data = docgraph_ops.doc_relations(conn, rev, doc=doc, entity=entity,
                                         limit=limit)
        env.result = data
        env.found = bool(data.get("pairs"))
        if not env.found:
            env.limits.append(str(data.get("reason") or "связей не найдено"))
        env.extra["limits_declared"] = {
            "limit": [1, docgraph_ops.MAX_LIMIT],
            "citations_per_fact": docgraph_ops.MAX_CITATIONS,
        }
        return env.to_dict()

'''

# --- CLI: объявление и разбор ---------------------------------------------
OPS_OLD = '''    # Документный слой (этап «документы», фаза A): адрес, структура, статус.
    "doc_search", "doc_get", "doc_status", "doc_validate", "doc_ocr",
]'''

OPS_NEW = '''    # Документный слой (этап «документы», фаза A): адрес, структура, статус.
    "doc_search", "doc_get", "doc_status", "doc_validate", "doc_ocr",
    # Документный граф (этап 3 плана «Агентские интеграции»): две операции
    # чтения. Обе объявлены возможностью `doc-graph` (издание Pro), поэтому на
    # Community отвечают отказом с причиной, а не отсутствуют: «не положено» и
    # «не написано» — разные ответы.
    "entity_neighbors", "doc_relations",
]'''

DISPATCH_ANCHOR = '''    if op == "doc_ocr":
        return fc.op_doc_ocr(getattr(args, "path", None)
                             or getattr(args, "doc", None) or "")
'''

DISPATCH_NEW = '''    if op == "doc_ocr":
        return fc.op_doc_ocr(getattr(args, "path", None)
                             or getattr(args, "doc", None) or "")
    if op == "entity_neighbors":
        return fc.op_entity_neighbors(getattr(args, "name", None) or args.text or "",
                                      depth=int(getattr(args, "depth", 1) or 1),
                                      kind=str(getattr(args, "kind", None) or "entity"),
                                      limit=int(args.limit or 50))
    if op == "doc_relations":
        return fc.op_doc_relations(doc=getattr(args, "doc", None),
                                   entity=getattr(args, "name", None),
                                   limit=int(args.limit or 50))
'''

BUILD_OLD = '''def _run_docgraph_build(cfg: ProjectConfig, limit: int | None = None) -> dict:
    """Выполнить проход извлечения по активной ревизии.
'''

BUILD_NEW = '''def _run_docgraph_build(cfg: ProjectConfig, limit: int | None = None) -> dict:
    """Выполнить проход извлечения по активной ревизии.

    Проход — платная часть продукта, поэтому здесь стоит ТА ЖЕ проверка издания,
    что и у операций чтения. Без неё гейт закрывал бы чтение и открывал запись:
    `docgraph build` строил бы слой под Community, а `entity_neighbors` его не
    показывал.
'''

GATE_OLD = '''    facade = Facade(cfg, tool="cli", telemetry=False, watch=False)
    try:
        rev = facade.current_rev()
    finally:
        facade.close()
    if not rev:
        return {
            "op": "docgraph_build", "index_rev": "", "collected": False,
'''

GATE_NEW = '''    denial = _docgraph_denial()
    if denial:
        return {
            "op": "docgraph_build", "index_rev": "", "collected": False,
            "skipped": False, "code": "edition_refused", "reason": denial,
            "llm": {"state": "unknown", "configured": False,
                    "reason": "проверка не выполнялась: проход не разрешён изданием"},
            "stats": {"chunks": 0, "calls": 0, "cache_hits": 0, "entities": 0,
                      "mentions": 0, "relations": 0,
                      "would_write": {"entities": 0, "mentions": 0, "relations": 0},
                      "rejected": {}},
            "notes": [denial], "seconds": 0.0,
            "fingerprint": {"current": "", "recorded": "", "matches": False},
        }

    facade = Facade(cfg, tool="cli", telemetry=False, watch=False)
    try:
        rev = facade.current_rev()
    finally:
        facade.close()
    if not rev:
        return {
            "op": "docgraph_build", "index_rev": "", "collected": False,
'''

HELPER_OLD = '''def _run_docgraph_build(cfg: ProjectConfig, limit: int | None = None) -> dict:
'''

HELPER_NEW = '''def _docgraph_denial() -> str:
    """Причина отказа по возможности `doc-graph` или пустая строка.

    Общая для двух путей запуска прохода (`docgraph build` и `index --doc-graph`):
    гейт, реализованный в одном из них, был бы половиной гейта.
    """
    from . import edition as edition_mod

    return edition_mod.feature_denial("doc-graph")


def _run_docgraph_build(cfg: ProjectConfig, limit: int | None = None) -> dict:
'''

# --- индексатор: тот же гейт на пути `index --doc-graph` -------------------
INDEXER_OLD = '''        if doc_graph:
            t_graph = time.perf_counter()
            from . import docgraph_extract as extract_mod

            graph_info = extract_mod.run(self.cfg, rev_id, limit=limit_files)'''

INDEXER_NEW = '''        if doc_graph:
            t_graph = time.perf_counter()
            from . import docgraph_extract as extract_mod
            from . import edition as edition_mod

            denial = edition_mod.feature_denial("doc-graph")
            if denial:
                self._stage(rev_id, "docgraph",
                            round(time.perf_counter() - t_graph, 3), 0, note=denial)
                self.report.notes.append(denial)
                self.report.docgraph = {"collected": False, "code": "edition_refused",
                                        "reason": denial, "stats": {}}
                graph_info = None
            else:
                graph_info = extract_mod.run(self.cfg, rev_id, limit=limit_files)'''

INDEXER_TAIL_OLD = '''            graph_note = extract_mod.describe(graph_info)
            self._stage(rev_id, "docgraph",
                        round(time.perf_counter() - t_graph, 3),
                        int((graph_info.get("stats") or {}).get("entities") or 0),
                        note=graph_note)
            self.report.notes.append(graph_note)
            self.report.docgraph = graph_info'''

INDEXER_TAIL_NEW = '''            if graph_info is not None:
                graph_note = extract_mod.describe(graph_info)
                self._stage(rev_id, "docgraph",
                            round(time.perf_counter() - t_graph, 3),
                            int((graph_info.get("stats") or {}).get("entities") or 0),
                            note=graph_note)
                self.report.notes.append(graph_note)
                self.report.docgraph = graph_info'''

# --- издание: причина отказа по возможности -------------------------------
EDITION_OLD = '''def resolve(*, declared: str | None = None,'''

EDITION_NEW = '''def feature_denial(feature: str) -> str:
    """Причина отказа по ВОЗМОЖНОСТИ или пустая строка.

    Нужна там, где действие запускается не операцией фасада: проход извлечения
    стартует командой `docgraph build` и флагом `index --doc-graph`, и `op_*`,
    который обернула бы общая проверка изданий, у него нет. Проверка та же по
    смыслу («возможность объявлена в данных, действует издание»), поэтому и
    текст причины берётся из тех же данных, а не пишется заново.
    """
    name = str(feature or "").strip()
    if not name:
        return ""
    try:
        state = resolve()
    except Exception as exc:  # noqa: BLE001 — причина называется, а не глотается
        return f"состояние изданий не разрешено ({type(exc).__name__}: {exc})"
    if not state.resolved:
        return ("состояние изданий не разрешено: "
                + "; ".join(state.notes or ["причина не названа"]))
    if name in state.features:
        return ""
    required = ""
    for item in (getattr(state, "_baseline", None) or {}).get("features") or []:
        if str(item.get("name")) == name:
            required = str(item.get("edition") or "")
            break
    return (f"возможность «{name}» появляется в издании {required or 'старшем'}, "
            f"действует {state.effective}: действие не выполняется")


def resolve(*, declared: str | None = None,'''

# --- MCP: объявление инструментов, мета, обработчики ----------------------
MCP_TOOLS_OLD = '''    {
        "name": "ragraf_doc_get",'''

MCP_TOOLS_NEW = '''    {
        "name": "ragraf_entity_neighbors",
        "description": (
            "Соседи сущности по документному графу: кто связан и через какую "
            "связь. У каждого соседа — адрес цитаты (path:start_line[-end_line]), "
            "поэтому утверждение можно открыть. Вид «theme» отвечает темами, "
            "когда слой тем собран (этап 5)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entity": {"type": "string",
                           "description": "имя сущности или её entity_id"},
                "depth": {"type": "integer", "minimum": 1, "maximum": 3, "default": 1,
                          "description": "шагов обхода: 1..3; вне диапазона — отказ"},
                "kind": {"type": "string", "enum": ["entity", "theme"], "default": "entity"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
            },
            "required": ["entity"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_doc_relations",
        "description": (
            "Связи документов через общие сущности: пары «документ ↔ документ» с "
            "адресами упоминания связующей сущности с ОБЕИХ сторон. Нужен ровно "
            "один вход: doc (путь) либо entity (имя или id)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc": {"type": "string", "description": "путь документа"},
                "entity": {"type": "string", "description": "имя сущности или entity_id"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_doc_get",'''

MCP_META_OLD = '''    "ragraf_doc_get": {
        "title": "Текст документа по адресу (индекс или диск)",'''

MCP_META_NEW = '''    "ragraf_entity_neighbors": {
        "title": "Соседи сущности по документному графу, с адресами цитат",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_doc_relations": {
        "title": "Связи документов через общие сущности, с адресами с двух сторон",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_doc_get": {
        "title": "Текст документа по адресу (индекс или диск)",'''

MCP_HANDLERS_OLD = '''            "ragraf_doc_get": lambda a: f().op_doc_get(
'''

MCP_HANDLERS_NEW = '''            "ragraf_entity_neighbors": lambda a: f().op_entity_neighbors(
                a.get("entity", ""), depth=int(a.get("depth") or 1),
                kind=str(a.get("kind") or "entity"),
                limit=int(a.get("limit") or 50),
            ),
            "ragraf_doc_relations": lambda a: f().op_doc_relations(
                doc=a.get("doc"), entity=a.get("entity"),
                limit=int(a.get("limit") or 50),
            ),
            "ragraf_doc_get": lambda a: f().op_doc_get(
'''

# --- издание: запись возможности -----------------------------------------
BASELINE_ANCHOR = '''  "features": ['''


def baseline_insert(path: Path) -> None:
    """Добавить запись `doc-graph` в базовую линию изданий.

    Делается разбором JSON, а не текстом: файл — данные, и порядок ключей в нём
    проверяется собственной проверкой базовой линии. Порядок записей сохраняется:
    новая идёт сразу после `documents`, чтобы родственные возможности стояли
    рядом.
    """
    import json

    data = json.loads(read(path))
    names = [str(item.get("name")) for item in data.get("features") or []]
    if "doc-graph" in names:
        print("  базовая линия: запись doc-graph уже есть")
        return
    entry = {
        "name": "doc-graph",
        "title": ("документный граф: извлечение сущностей и отношений из документов "
                  "через LLM, соседи сущности и связи документов с адресами"),
        "edition": "pro",
        "status": "shipped",
        "operations": ["entity_neighbors", "doc_relations"],
    }
    features = data.get("features") or []
    position = names.index("documents") + 1 if "documents" in names else len(features)
    features.insert(position, entry)
    data["features"] = features
    if CHECK_ONLY:
        print("  базовая линия: вставка возможна")
        return
    backup(path)
    write(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print("  базовая линия: запись doc-graph (pro, shipped)")


def main() -> int:
    if not LIVE.is_dir():
        raise SystemExit(f"нет живого дерева {LIVE}")

    module = LIVE / "src" / "ragraf" / "docgraph_ops.py"
    if CHECK_ONLY:
        print(f"  модуль: {module.name} "
              f"({'уже есть, будет заменён' if module.exists() else 'новый'})")
    else:
        if module.exists():
            backup(module)
        shutil.copyfile(STAGE / "docgraph_ops.py", module)
        print(f"  модуль: {module.name}")

    facade = LIVE / "src" / "ragraf" / "facade.py"
    cli = LIVE / "src" / "ragraf" / "cli.py"
    indexer = LIVE / "src" / "ragraf" / "indexer.py"
    mcp = LIVE / "src" / "ragraf" / "mcp_server.py"
    edition = LIVE / "src" / "ragraf" / "edition.py"
    baseline = LIVE / "src" / "ragraf" / "edition_baseline.json"

    print("facade.py:")
    replace(facade, FACADE_ANCHOR, FACADE_CODE + FACADE_ANCHOR,
            label="две операции чтения документного графа")

    print("cli.py:")
    replace(cli, OPS_OLD, OPS_NEW, label="OPS: две операции")
    replace(cli, DISPATCH_ANCHOR, DISPATCH_NEW, label="разбор: ветви операций")
    replace(cli, HELPER_OLD, HELPER_NEW, label="помощник отказа по изданию")
    replace(cli, BUILD_OLD, BUILD_NEW, label="сборка: гейт издания в описании")
    replace(cli, GATE_OLD, GATE_NEW, label="сборка: гейт издания")

    print("indexer.py:")
    replace(indexer, INDEXER_OLD, INDEXER_NEW, label="стадия: гейт издания")
    replace(indexer, INDEXER_TAIL_OLD, INDEXER_TAIL_NEW, label="стадия: запись при отказе")

    print("edition.py:")
    replace(edition, EDITION_OLD, EDITION_NEW, label="feature_denial")

    print("mcp_server.py:")
    replace(mcp, MCP_TOOLS_OLD, MCP_TOOLS_NEW, label="TOOLS: два инструмента")
    replace(mcp, MCP_META_OLD, MCP_META_NEW, label="_TOOL_META: две записи")
    replace(mcp, MCP_HANDLERS_OLD, MCP_HANDLERS_NEW, label="_handlers: две ветви")

    print("edition_baseline.json:")
    baseline_insert(baseline)

    print(f"\nвсего правок: {len(TOUCHED)}; резервные копии — {BACKUP}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
