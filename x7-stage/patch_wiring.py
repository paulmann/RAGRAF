"""Проводка операции stale_cascade: фасад, CLI, MCP, базовая линия, индексатор."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")


def patch(rel: str, pairs: list[tuple[str, str, str]]) -> None:
    target = ROOT / rel
    text = target.read_bytes().decode("utf-8")
    for old, new, label in pairs:
        count = text.count(old)
        if count != 1:
            print(f"[FAIL] {rel}: {label}: вхождений {count}, нужно 1")
            sys.exit(1)
        text = text.replace(old, new)
        print(f"[ok ] {rel}: {label}")
    target.write_bytes(text.encode("utf-8"))


OP = '''    def op_stale_cascade(self, changed: str = "", depth: int = 3,
                         apply: bool = False, clear: bool = False,
                         limit: int = 50) -> dict:
        """Что пересчитать после изменения входов: каскад по рёбрам факт → факт.

        Отличие от `dependents` — в вопросе, а не в обходе: там «что зависит от
        одного факта», здесь «что пересчитать, если изменился этот набор», с
        пометками и закрытием. Видов вызова три и на вызов — один: `apply` пишет
        пометки, `clear` закрывает их после пересчёта, пустой `changed` без них
        читает уже поставленное.

        Пометка относится к ревизии: после переиндексации она не «висит вечно»
        и не выдаётся за текущее состояние. Факт без адреса не выдаётся.
        """
        env = self.make_env("stale_cascade", provenance="document")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        conn = self._doc_conn()
        if conn is None:
            return self._doc_not_built(env)
        from . import provenance

        if not provenance.tables_present(conn):
            env.found = False
            env.error = (
                "слой провенанса не построен в этой ревизии: таблиц "
                "`fact_assertion` нет. Выполните reindex — слой строится вместе "
                "с документным слоем, отдельной настройки нет")
            env.extra["suggest"] = ["ensure", "index_status"]
            return env.to_dict()
        try:
            data = provenance.cascade(conn, rev, changed, depth=depth,
                                      apply=bool(apply), clear=bool(clear),
                                      reason="cascade", limit=limit)
        except ValueError as exc:
            advice = util.next_action("stale_cascade", self._config_hint(),
                                      kind="bad_input", detail=str(exc))
            env.found = False
            env.error = f"StaleCascadeRefusal: {exc}"
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["dependents", "doc_asof"]
            return env.to_dict()
        env.result = data
        plan = list(data.get("plan") or [])
        env.found = bool(plan or data.get("cleared") or data.get("seeds"))
        if data.get("reason"):
            env.limits.append(str(data["reason"]))
        if not plan and not data.get("reason"):
            env.limits.append(
                "пересчитывать нечего: от изменённых входов ни один вывод не "
                "зависит (это ответ, а не отсутствие данных)")
        if data.get("unresolved"):
            env.limits.append("ссылки не разрешены: "
                              + ", ".join(str(item) for item in data["unresolved"]))
        env.extra["counts"] = dict(data.get("counts") or {})
        return env.to_dict()

'''

patch("src/ragraf/facade.py", [(
    "    def op_doc_get(self, locator: str, with_provenance: bool = True,\n",
    OP + "    def op_doc_get(self, locator: str, with_provenance: bool = True,\n",
    "op_stale_cascade",
)])

patch("src/ragraf/cli.py", [
    (
        '    "doc_asof", "dependents",\n',
        '    "doc_asof", "dependents",\n'
        '    # Каскад устаревания (X7): что пересчитать, если изменился набор\n'
        '    # входов. Возможность `provenance` (Pro): отчёт и пометки идут парой.\n'
        '    "stale_cascade",\n',
        "список операций",
    ),
    (
        '    if op == "doc_get":\n',
        '    if op == "stale_cascade":\n'
        '        return fc.op_stale_cascade(changed=getattr(args, "changed", None)\n'
        '                                   or args.text or "",\n'
        '                                   depth=int(getattr(args, "depth", 3) or 3),\n'
        '                                   apply=bool(getattr(args, "apply",\n'
        '                                                      False)),\n'
        '                                   clear=bool(getattr(args, "clear",\n'
        '                                                      False)),\n'
        '                                   limit=int(getattr(args, "limit", 50) or 50))\n'
        '    if op == "doc_get":\n',
        "разбор команды",
    ),
    (
        '    pq.add_argument("--fact", default=None, help="dependents: идентификатор факта")\n',
        '    pq.add_argument("--fact", default=None, help="dependents: идентификатор факта")\n'
        '    pq.add_argument("--changed", default=None,\n'
        '                    help="stale_cascade: что изменилось — факты или адреса "\n'
        '                         "через запятую")\n'
        '    pq.add_argument("--apply", action="store_true",\n'
        '                    help="stale_cascade: поставить пометки "\n'
        '                         "(по умолчанию только отчёт)")\n'
        '    pq.add_argument("--clear", action="store_true",\n'
        '                    help="stale_cascade: закрыть пометки после пересчёта")\n',
        "флаги",
    ),
])

patch("src/ragraf/mcp_server.py", [
    (
        '    {\n        "name": "ragraf_entity_neighbors",\n',
        '    {\n'
        '        "name": "ragraf_stale_cascade",\n'
        '        "description": (\n'
        '            "Что пересчитать после изменения входов: обход рёбер деривации "\n'
        '            "от изменённых фактов до depth шагов, с адресами и расстоянием. "\n'
        '            "По умолчанию только отчёт; apply ставит пометки, clear их "\n'
        '            "закрывает. За пределом глубины факты считаются в outside_cap."\n'
        '        ),\n'
        '        "inputSchema": {\n'
        '            "type": "object",\n'
        '            "properties": {\n'
        '                "changed": {"type": "string",\n'
        '                            "description": "факты или адреса через запятую"},\n'
        '                "depth": {"type": "integer", "default": 3},\n'
        '                "apply": {"type": "boolean", "default": False},\n'
        '                "clear": {"type": "boolean", "default": False},\n'
        '                "limit": {"type": "integer", "default": 50},\n'
        '            },\n'
        '            "additionalProperties": False,\n'
        '        },\n'
        '    },\n'
        '    {\n        "name": "ragraf_entity_neighbors",\n',
        "описание инструмента",
    ),
    (
        '    "ragraf_entity_neighbors": {\n        "title": "Соседи сущности по документному графу, с адресами цитат",\n',
        '    "ragraf_stale_cascade": {\n'
        '        "title": "Что пересчитать после изменения входов: каскад по рёбрам "\n'
        '                 "факт → факт",\n'
        '        "readOnlyHint": False, "destructiveHint": False,\n'
        '        "idempotentHint": True, "openWorldHint": False,\n'
        '    },\n'
        '    "ragraf_entity_neighbors": {\n        "title": "Соседи сущности по документному графу, с адресами цитат",\n',
        "подсказки инструмента",
    ),
    (
        '            "ragraf_entity_neighbors": lambda a: f().op_entity_neighbors(\n',
        '            "ragraf_stale_cascade": lambda a: f().op_stale_cascade(\n'
        '                changed=str(a.get("changed") or ""),\n'
        '                depth=int(a.get("depth") or 3),\n'
        '                apply=bool(a.get("apply", False)),\n'
        '                clear=bool(a.get("clear", False)),\n'
        '                limit=int(a.get("limit") or 50),\n'
        '            ),\n'
        '            "ragraf_entity_neighbors": lambda a: f().op_entity_neighbors(\n',
        "обработчик",
    ),
])

patch("src/ragraf/edition_baseline.json", [(
    '      "operations": [\n        "doc_asof",\n        "dependents"\n      ]',
    '      "operations": [\n        "doc_asof",\n        "dependents",\n'
    '        "stale_cascade"\n      ]',
    "возможность provenance",
)])

patch("src/ragraf/indexer.py", [(
    "            self.report.provenance = prov_stats\n",
    "            self.report.provenance = prov_stats\n"
    "            # Каскад устаревания (X7): изменение входа доказывается sha256\n"
    "            # версии документа в предыдущей ревизии, а не догадкой о правке.\n"
    "            cascade_stats = provenance_mod.auto_cascade(self.lexvec.conn, rev_id)\n"
    "            if cascade_stats.get(\"marked\") or cascade_stats.get(\n"
    "                    \"changed_documents\"):\n"
    "                self.report.notes.append(\n"
    "                    \"устаревание: изменённых документов \"\n"
    "                    f\"{cascade_stats['changed_documents']}, помечено выводов \"\n"
    "                    f\"{cascade_stats['marked']}\"\n"
    "                    + (f\" ({cascade_stats['reason']})\"\n"
    "                       if cascade_stats.get(\"reason\") else \"\"))\n",
    "хук индексатора",
)])

patch("src/ragraf/docgraph_extract.py", [(
    "            derived = provenance_mod.build_derived(conn, rev_id)\n",
    "            derived = provenance_mod.build_derived(conn, rev_id)\n"
    "            # Каскад устаревания (X7) — там же, где появились рёбра: у\n"
    "            # пометки и у вывода один и тот же вход.\n"
    "            cascade = provenance_mod.auto_cascade(conn, rev_id)\n",
    "хук docgraph",
), (
    '                    "derivation_edges": derived["edges"]}\n',
    '                    "derivation_edges": derived["edges"],\n'
    '                    "stale_marked": cascade.get("marked", 0)}\n',
    "поле ответа docgraph",
)])

print("[done]")
