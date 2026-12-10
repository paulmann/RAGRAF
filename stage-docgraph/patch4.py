# -*- coding: utf-8 -*-
"""Этап 4: dual-level поиск — `mode` у `search`, уровень «тема» рядом с лексикой.

Что делает:
  * кладёт `duallevel.py` в пакет;
  * у `op_search` появляется `mode` (`auto` по умолчанию — поведение не меняется,
    `code` — фильтр по материалу, `docs`/`themes` — dual-level);
  * уровень «тема» собирается из слоя документного графа: сущности по ключам,
    их упоминания дают адреса; деградация названа полем `degraded`, а не скрыта;
  * `mode` проведён в CLI (`--mode`) и в MCP (`ragraf_search.mode`).

Почему отдельный метод `_apply_levels`, а не правка существующего цикла: лексическую
выдачу нельзя трогать — на ней держатся меры проекта (`search` — базовая операция
Community). Уровень «тема» ДОБАВЛЯЕТ хиты и помечает, откуда они, но не меняет
порядок и оценки того, что нашла лексика.

Запуск: python patch4.py [--check]
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_PATCH_ROOT") or r"C:\AutoClaw\RAGRAF")
STAGE = Path(__file__).resolve().parent
CHECK_ONLY = "--check" in sys.argv
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage4"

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


# --- 1. Фасад: параметр mode ----------------------------------------------
SIG_OLD = '''    def op_search(self, query: str, limit: int = 20, kinds: list[str] | None = None,
                  with_text: bool = False, text_width: int = 160,
                  answer: bool = False) -> dict:
'''

SIG_NEW = '''    def op_search(self, query: str, limit: int = 20, kinds: list[str] | None = None,
                  with_text: bool = False, text_width: int = 160,
                  answer: bool = False, mode: str = "auto") -> dict:
'''

CHOICE_OLD = '''        env = self.make_env("search")
        if not _require_choice(env, "search", "kinds", kinds, many=True):
            return env.to_dict()
'''

CHOICE_NEW = '''        env = self.make_env("search")
        if not _require_choice(env, "search", "kinds", kinds, many=True):
            return env.to_dict()
        # Режим объявлен закрытым перечнем: значения `docs`/`themes` включают
        # уровень «тема», `code` фильтрует материал, `auto` оставляет прежнее
        # поведение. Опечатка в режиме — отказ вызова, а не тихая подмена `auto`.
        if not _require_choice(env, "search", "mode", (mode or "auto")):
            return env.to_dict()
        mode = str(mode or "auto")
'''

LEVELS_OLD = '''        env.result = out
        env.found = bool(out)
        if with_text and out:
'''

LEVELS_NEW = '''        if mode == "code":
            # Материал хитов уже посчитан выше; фильтр стоит ДО обрезки ответом,
            # иначе `limit` съедался бы документами, а код не попадал вовсе.
            kept = [item for item in out if item.get("material") == "code"]
            dropped = len(out) - len(kept)
            out = kept
            if dropped:
                env.limits.append(
                    f"режим code: скрыто хитов другого материала — {dropped}")
        if mode in ("docs", "themes"):
            self._apply_levels(env, rev, query, out, mode=mode, limit=int(limit))
        env.result = out
        env.found = bool(out)
        if with_text and out:
'''

METHOD_ANCHOR = '''    def _answer_mode(self, env, title: str, items: list[dict],
'''

METHOD_CODE = '''    # ------------------------------------------------------------------
    # Dual-level поиск (этап 4)
    # ------------------------------------------------------------------

    def _apply_levels(self, env, rev: str, query: str, out: list[dict], *,
                      mode: str, limit: int) -> None:
        """Добавить уровень «тема» к лексической выдаче и назвать деградацию.

        Порядок проверок — от причины к следствию: издание, настройка модели, слой.
        Каждая проверка называет СВОЮ причину, потому что действия читателя разные:
        лицензия, настройка `llm_*`, проход извлечения.

        Чего метод не делает: не меняет порядок и оценки лексических хитов. Он
        добавляет недостающие хиты с пометкой `match_kind=entity` и дописывает
        `matched_entities` тем, что уже были найдены лексикой. Иначе `search`
        перестал бы быть сравним с прежними замерами.
        """
        from . import docgraph_ops, duallevel, edition as edition_mod

        for item in out:
            item.setdefault("match_kind", "lexical" if "лексика" in str(item.get("why")) else "vector")
            item.setdefault("match_channels", ["лексика"] if "лексика" in str(item.get("why")) else ["вектор"])

        def degrade(code: str, reason: str) -> None:
            text = duallevel.describe_degraded(code, reason)
            env.extra["degraded"] = {"code": code, "reason": reason, "text": text}
            env.limits.append(text)

        # 1. Издание: уровень «тема» объявлен возможностью `doc-graph` (pro).
        denial = edition_mod.feature_denial("doc-graph")
        if denial:
            degrade(duallevel.DEGRADE_EDITION, denial)
            return

        # 2. Настройка модели: без неё ключи запроса не извлечь.
        from . import llm as llm_mod
        from . import settings as settings_mod

        try:
            values = dict(settings_mod.SettingsStore().load())
        except Exception:  # noqa: BLE001 — настройки не имеют права ронять поиск
            values = dict(settings_mod.DEFAULTS)
        client = llm_mod.LLMClient(self.cfg, config=llm_mod.config_from_settings(values))
        state = client.status()
        if not state.get("configured"):
            degrade(duallevel.DEGRADE_NO_LLM,
                    str(state.get("reason") or state.get("code") or "LLM не настроен"))
            return

        # 3. Слой: уровень «тема» читает сущности и их упоминания.
        conn = duallevel.open_layer(self.cfg)
        try:
            ready, reason = duallevel.layer_ready(conn, rev)
            if not ready:
                degrade(duallevel.DEGRADE_LAYER, reason)
                return

            if mode == "themes":
                themes = duallevel.themes_of(conn, rev, limit=limit)
                env.extra["themes"] = themes
                if not themes:
                    degrade("themes_not_built",
                            "слой тем не собран: темы и сводки появляются этапом 5 "
                            "плана «Агентские интеграции и документный граф»")
                return

            keys = duallevel.extract_keys(client, query)
            env.extra["levels"] = {
                "mode": mode,
                "high_level": keys.get("high_level") or [],
                "low_level": keys.get("low_level") or [],
                "keys_cached": bool(keys.get("cached")),
                "llm_calls": int(keys.get("calls") or 0),
                "entities": [],
                "entity_hits": 0,
            }
            if keys.get("code"):
                degrade(str(keys["code"]), str(keys.get("reason") or ""))
                return
            all_keys = list(keys.get("high_level") or []) + list(keys.get("low_level") or [])
            matched = duallevel.match_entities(conn, rev, all_keys, limit=max(10, limit))
            env.extra["levels"]["entities"] = matched
            if not matched:
                env.limits.append(
                    "уровень «тема»: сущностей по ключам не найдено — выдача только "
                    "лексическая (ключи названы в levels)")
                return

            chunks = duallevel.entity_chunks(
                conn, rev, [m["entity_id"] for m in matched],
                per_entity=docgraph_ops.MAX_CITATIONS)
            by_chunk: dict[str, list[dict]] = {}
            for chunk in chunks:
                by_chunk.setdefault(chunk["chunk_id"], []).append(chunk)

            by_name = {m["entity_id"]: m for m in matched}
            # Хиты лексики, у которых есть упоминание сущности, получают её молча:
            # это тот же факт, и второй раз он в выдачу не добавляется.
            positions = {str(item.get("chunk_id")): item for item in out}
            added = 0
            for chunk_id, items in by_chunk.items():
                present = positions.get(chunk_id)
                entity_marks = [{
                    "entity_id": chunk["entity_id"],
                    "name": by_name.get(chunk["entity_id"], {}).get("name", ""),
                    "matched_on": by_name.get(chunk["entity_id"], {}).get("matched_on", ""),
                    "matched_key": by_name.get(chunk["entity_id"], {}).get("matched_key", ""),
                    "locator": chunk["locator"],
                } for chunk in items]
                if present is not None:
                    present.setdefault("matched_entities", []).extend(entity_marks)
                    continue
                if added >= limit:
                    continue
                first = items[0]
                hit = {
                    "chunk_id": chunk_id,
                    "path": first["path"],
                    "node_id": None,
                    "start_line": first["start_line"],
                    "end_line": first["end_line"],
                    "source_kind": "doc",
                    "score": round(0.3 + 0.02 * len(entity_marks), 4),
                    "why": "совпало по: тема (" + ", ".join(
                        mark["name"] for mark in entity_marks if mark["name"]) + ")",
                    "match_kind": "entity",
                    "match_channels": ["тема"],
                    "matched_entities": entity_marks,
                    "locator": first["locator"],
                }
                out.append(hit)
                added += 1
            env.extra["levels"]["entity_hits"] = added
            if added:
                env.limits.append(
                    f"уровень «тема» добавил хитов: {added} (match_kind=entity); "
                    "порядок лексической выдачи не менялся")
        finally:
            if conn is not None:
                conn.close()

'''

# --- 2. Кэш выбора режима в фасаде ---------------------------------------
FACADE_CHOICES_OLD = '''    ("search", "kinds"): ("symbol", "file", "doc", "db-structure", "db-sample"),
'''

FACADE_CHOICES_NEW = '''    ("search", "kinds"): ("symbol", "file", "doc", "db-structure", "db-sample"),
    # Режимы поиска (этап 4). `auto` — прежнее поведение; `docs`/`themes` включают
    # уровень «тема» (возможность doc-graph, издание pro); `code` фильтрует материал.
    ("search", "mode"): ("auto", "code", "docs", "themes"),
'''

# --- 3. CLI: значение --mode для search ----------------------------------
CLI_CHOICES_OLD = '''MODE_CHOICES: dict[str, tuple[str, ...]] = {
    "impact": ("full", "hard", "all"),
'''

CLI_CHOICES_NEW = '''MODE_CHOICES: dict[str, tuple[str, ...]] = {
    "impact": ("full", "hard", "all"),
    # Этап 4: режим поиска. `auto` — прежнее поведение (лексика+вектор), `code` —
    # только материал кода, `docs`/`themes` — dual-level (уровень «тема»).
    "search": ("auto", "code", "docs", "themes"),
'''

CLI_DEFAULT_OLD = '''MODE_DEFAULT_BY_OP: dict[str, str] = {
    "impact": "full",
'''

CLI_DEFAULT_NEW = '''MODE_DEFAULT_BY_OP: dict[str, str] = {
    "impact": "full",
    "search": "auto",
'''

CLI_DISPATCH_OLD = '''    if op == "search":
        return fc.op_search(args.text or "", limit=args.limit,
                            kinds=([str(args.kind)] if getattr(args, "kind", None) else None),
                            with_text=bool(getattr(args, "with_text", False)),
                            text_width=int(getattr(args, "text_width", 160)),
                            answer=answer)
'''

CLI_DISPATCH_NEW = '''    if op == "search":
        return fc.op_search(args.text or "", limit=args.limit,
                            kinds=([str(args.kind)] if getattr(args, "kind", None) else None),
                            with_text=bool(getattr(args, "with_text", False)),
                            text_width=int(getattr(args, "text_width", 160)),
                            answer=answer, mode=resolve_mode(op, args.mode))
'''

# --- 4. MCP: параметр mode у инструмента ---------------------------------
MCP_SCHEMA_OLD = '''                "answer": {
                    "type": "boolean", "default": False,
                    "description": ("вернуть сформулированный ответ со ссылками вместо "
                                    "структурного результата (P2-2): ≤ 1–2 КБ"),
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
'''

MCP_SCHEMA_NEW = '''                "answer": {
                    "type": "boolean", "default": False,
                    "description": ("вернуть сформулированный ответ со ссылками вместо "
                                    "структурного результата (P2-2): ≤ 1–2 КБ"),
                },
                "mode": {
                    "type": "string",
                    "enum": ["auto", "code", "docs", "themes"],
                    "default": "auto",
                    "description": ("режим поиска: auto — прежнее поведение; code — "
                                    "только код; docs — dual-level (уровень «тема» из "
                                    "документного графа, издание pro); themes — темы"),
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
'''

MCP_HANDLER_OLD = '''            "ragraf_search": lambda a: f().op_search(
                a.get("query", ""), limit=a.get("limit", 20),
                with_text=bool(a.get("with_text")),
                text_width=int(a.get("text_width", 160)),
                answer=bool(a.get("answer")),
            ),
'''

MCP_HANDLER_NEW = '''            "ragraf_search": lambda a: f().op_search(
                a.get("query", ""), limit=a.get("limit", 20),
                with_text=bool(a.get("with_text")),
                text_width=int(a.get("text_width", 160)),
                answer=bool(a.get("answer")),
                mode=str(a.get("mode") or "auto"),
            ),
'''


def main() -> int:
    if not LIVE.is_dir():
        raise SystemExit(f"нет живого дерева {LIVE}")

    module = LIVE / "src" / "ragraf" / "duallevel.py"
    if CHECK_ONLY:
        print(f"  модуль: {module.name} "
              f"({'уже есть, будет заменён' if module.exists() else 'новый'})")
    else:
        if module.exists():
            backup(module)
        shutil.copyfile(STAGE / "duallevel.py", module)
        print(f"  модуль: {module.name}")

    facade = LIVE / "src" / "ragraf" / "facade.py"
    cli = LIVE / "src" / "ragraf" / "cli.py"
    mcp = LIVE / "src" / "ragraf" / "mcp_server.py"

    print("facade.py:")
    replace(facade, SIG_OLD, SIG_NEW, label="op_search: параметр mode")
    replace(facade, CHOICE_OLD, CHOICE_NEW, label="op_search: проверка режима")
    replace(facade, LEVELS_OLD, LEVELS_NEW, label="op_search: ветви режимов")
    replace(facade, METHOD_ANCHOR, METHOD_CODE + METHOD_ANCHOR,
            label="_apply_levels: уровень «тема»")
    replace(facade, FACADE_CHOICES_OLD, FACADE_CHOICES_NEW,
            label="OP_CHOICES: режимы поиска")

    print("cli.py:")
    replace(cli, CLI_CHOICES_OLD, CLI_CHOICES_NEW, label="MODE_CHOICES: search")
    replace(cli, CLI_DEFAULT_OLD, CLI_DEFAULT_NEW, label="MODE_DEFAULT_BY_OP: search")
    replace(cli, CLI_DISPATCH_OLD, CLI_DISPATCH_NEW, label="разбор: mode у search")

    print("mcp_server.py:")
    replace(mcp, MCP_SCHEMA_OLD, MCP_SCHEMA_NEW, label="ragraf_search: mode в схеме")
    replace(mcp, MCP_HANDLER_OLD, MCP_HANDLER_NEW, label="ragraf_search: mode в вызове")

    print(f"\nвсего правок: {len(TOUCHED)}; резервные копии — {BACKUP}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
