"""Проводка операции quality_trace: модуль трасс, фасад, CLI, MCP, издание."""

from __future__ import annotations

import pathlib
import shutil
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
STAGE = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\x7-stage")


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


# --- файлы модуля и набора -------------------------------------------------
shutil.copyfile(STAGE / "quality_traces.py", ROOT / "src" / "ragraf" / "quality_traces.py")
print("[ok ] src/ragraf/quality_traces.py")
shutil.copyfile(STAGE / "test_quality_traces.py", ROOT / "tests" / "test_quality_traces.py")
print("[ok ] tests/test_quality_traces.py")

patch("src/ragraf/quality_traces.py", [(
    '    status = str(result.get("status") or "")\n',
    '    if not str(rev or "").strip():\n'
    '        raise TraceRefusal("ревизия не названа: трасса без ревизии не "\n'
    '                           "воспроизводима — неизвестно, на каком индексе она снята")\n'
    '    status = str(result.get("status") or "")\n',
    "ревизия обязательна",
)])

# --- публичные помощники проверки кейсов ----------------------------------
patch("src/ragraf/quality_cases.py", [(
    "def evaluate_one(case: dict[str, Any], *, graph: Any, control: Any, rev: str,\n",
    "def session_ops(control: Any, session: str) -> list[str]:\n"
    '    """Шаги сеанса — для трассы сбоя. Обёртка над тем же чтением журнала."""\n'
    "    return _session_ops(control, session)\n"
    "\n"
    "\n"
    "def gate_decisions(gate_state: Any, session: str) -> list[dict[str, Any]]:\n"
    '    """Решения гейта сеанса — для трассы сбоя (тот же журнал, второй копии нет)."""\n'
    "    return _gate_rows(gate_state, session)\n"
    "\n"
    "\n"
    "def evaluate_one(case: dict[str, Any], *, graph: Any, control: Any, rev: str,\n",
    "публичные помощники",
)])

# --- операция фасада -------------------------------------------------------
OP = '''    def op_quality_trace(self, action: str = "list", case_id: str = "",
                         trace_id: int = 0, session: str = "",
                         label: str = "") -> dict:
        """Трасса подтверждённого сбоя: записать, показать, повторить.

        Зачем рядом с `quality_suite`. Прогон отвечает «падает или нет» и не
        хранит, ЧЕМ падал: журнал шагов живёт своей жизнью, объявление кейса
        правится. Здесь сбой сохраняется так, чтобы его можно было повторить
        через неделю: объявление кейса целиком, шаги, решения гейта, ревизия.

        Три вида вызова и один на вызов: `save` (нужны `case_id` и `session`),
        `list` (можно с `case_id`), `replay` (нужен `trace_id`). Вердикт повтора
        на другой ревизии называется `other_rev`, а не «исправлено».
        """
        env = self.make_env("quality_trace", provenance="journal")
        quality_mod, refusal = self._feature_module(
            "quality_trace", "quality_loop", "quality-loop")
        if refusal is not None:
            return refusal
        traces_mod, refusal = self._feature_module(
            "quality_trace", "quality_traces", "quality-loop")
        if refusal is not None:
            return refusal
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        chosen = str(action or "list").strip().lower()
        if chosen not in traces_mod.ACTIONS:
            advice = util.next_action("quality_trace", self._config_hint(),
                                      kind="bad_input",
                                      detail=f"вид вызова {action!r} вне списка")
            env.found = False
            env.error = ("QualityTraceRefusal: вид вызова "
                         f"{chosen!r} вне списка: "
                         + ", ".join(traces_mod.ACTIONS))
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["quality_suite", "quality_pair"]
            return env.to_dict()
        from . import quality_cases as cases_mod

        conn = self.control.conn
        if chosen == "list":
            data = traces_mod.traces(conn, case_id=str(case_id or ""), limit=50)
            env.result = data
            env.found = bool(data.get("traces"))
            if not env.found:
                env.limits.append(
                    "трасс нет: подтверждённых сбоев в журнале не записано "
                    "(это ответ, а не отсутствие данных)")
            env.extra["counts"] = {"traces": int(data.get("total") or 0)}
            return env.to_dict()

        from . import gate as gate_mod

        gate_state = None
        try:
            gate_state = gate_mod.state()
        except Exception:  # noqa: BLE001 — без журнала гейта трасса беднее, но жива
            gate_state = None

        if chosen == "replay":
            if not int(trace_id or 0):
                advice = util.next_action("quality_trace", self._config_hint(),
                                          kind="bad_input",
                                          detail="не назван trace_id")
                env.found = False
                env.error = "QualityTraceRefusal: для replay нужен trace_id"
                env.extra["next_action"] = advice
                env.extra["suggest"] = ["quality_trace --action list"]
                return env.to_dict()
            sources = quality_mod.Sources.from_facade(self)

            def evaluate(case: dict, stored_session: str) -> dict:
                return cases_mod.evaluate_one(
                    case, graph=sources.graph, control=sources.control.conn,
                    rev=rev, session=stored_session, gate_state=gate_state)

            data = traces_mod.replay(conn, int(trace_id), rev=rev,
                                     evaluator=evaluate)
            env.result = data
            env.found = bool(data.get("found"))
            if not env.found:
                env.error = ("QualityTraceRefusal: "
                             + str(data.get("reason") or "трассы нет"))
                env.extra["suggest"] = ["quality_trace --action list"]
            else:
                env.extra["verdict"] = data.get("verdict")
                if not data.get("same_rev"):
                    env.limits.append(
                        "трасса снята на другой ревизии: «прошло» называется "
                        "`other_rev`, а не исправлением")
            return env.to_dict()

        # save
        if not str(case_id or "").strip():
            advice = util.next_action("quality_trace", self._config_hint(),
                                      kind="bad_input",
                                      detail="не назван case_id")
            env.found = False
            env.error = "QualityTraceRefusal: для save нужен case_id"
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["quality_suite", "quality_trace --action list"]
            return env.to_dict()
        if not str(session or "").strip():
            advice = util.next_action("quality_trace", self._config_hint(),
                                      kind="bad_input",
                                      detail="не назван session")
            env.found = False
            env.error = ("QualityTraceRefusal: для save нужен session — без сеанса "
                         "шаги взять неоткуда")
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["quality_suite --session <id>"]
            return env.to_dict()
        root = str(getattr(self.cfg, "root", "") or "")
        declared = cases_mod.load_cases(root)
        bench = cases_mod.load_bench(root)
        pool = list(declared.get("cases") or []) + list(bench.get("cases") or [])
        case = next((item for item in pool
                     if str(item.get("id")) == str(case_id)), None)
        if case is None:
            advice = util.next_action("quality_trace", self._config_hint(),
                                      kind="bad_input",
                                      detail=f"кейса {case_id!r} нет в объявлениях")
            env.found = False
            env.error = ("QualityTraceRefusal: кейса с таким id нет ни в "
                         "quality-cases.yaml, ни в bench/tasks.yaml")
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["quality_suite"]
            return env.to_dict()
        sources = quality_mod.Sources.from_facade(self)
        result = cases_mod.evaluate_one(case, graph=sources.graph,
                                        control=sources.control.conn, rev=rev,
                                        session=session, gate_state=gate_state)
        steps = cases_mod.session_ops(sources.control.conn, session)
        rows = cases_mod.gate_decisions(gate_state, session)
        try:
            data = traces_mod.save(conn, case=case, result=result, steps=steps,
                                   gate_rows=rows, rev=rev, session=session,
                                   label=label,
                                   case_source=str(declared.get("path") or ""))
        except traces_mod.TraceRefusal as exc:
            advice = util.next_action("quality_trace", self._config_hint(),
                                      kind="bad_input", detail=str(exc))
            env.found = False
            env.error = f"QualityTraceRefusal: {exc}"
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["quality_suite", "quality_cases"]
            return env.to_dict()
        env.result = data
        env.found = bool(data.get("saved") or data.get("id"))
        if not data.get("saved"):
            env.limits.append(str(data.get("reason") or "тот же сбой уже записан"))
        env.extra["trace_id"] = int(data.get("id") or 0)
        env.extra["saved"] = bool(data.get("saved"))
        return env.to_dict()

'''

patch("src/ragraf/facade.py", [(
    "    def op_quality_suite(self, label: str = \"\", record: bool = True,\n",
    OP + "    def op_quality_suite(self, label: str = \"\", record: bool = True,\n",
    "op_quality_trace",
)])

# --- CLI ------------------------------------------------------------------
patch("src/ragraf/cli.py", [
    (
        '    "quality_pair",\n',
        '    "quality_pair",\n'
        '    # Трасса подтверждённого сбоя (X7): запись, список и повтор с вердиктом.\n'
        '    # Возможность `quality-loop` (Pro): журнал сбоев — часть контура.\n'
        '    "quality_trace",\n',
        "список операций",
    ),
    (
        "    if op == \"quality_prune\":\n",
        '    if op == "quality_trace":\n'
        '        return fc.op_quality_trace(\n'
        '            action=getattr(args, "trace_action", None) or "list",\n'
        '            case_id=getattr(args, "case_id", None) or "",\n'
        '            trace_id=int(getattr(args, "trace_id", 0) or 0),\n'
        '            session=getattr(args, "session", None) or "",\n'
        '            label=getattr(args, "label", None) or "")\n'
        "    if op == \"quality_prune\":\n",
        "разбор команды",
    ),
    (
        '    pq.add_argument("--session", default="",\n'
        '                    help="quality_suite: сеанс, чьи кейсы поведения проверяются")\n',
        '    pq.add_argument("--session", default="",\n'
        '                    help="quality_suite/quality_trace: сеанс, чьи кейсы '
        'поведения проверяются")\n'
        '    pq.add_argument("--trace-action", dest="trace_action", default="list",\n'
        '                    choices=["save", "list", "replay"],\n'
        '                    help="quality_trace: что сделать с трассой сбоя")\n'
        '    pq.add_argument("--case-id", dest="case_id", default="",\n'
        '                    help="quality_trace: кейс, чей сбой записывается")\n'
        '    pq.add_argument("--trace-id", dest="trace_id", type=int, default=0,\n'
        '                    help="quality_trace: трасса для повтора")\n',
        "флаги",
    ),
])

# --- MCP ------------------------------------------------------------------
patch("src/ragraf/mcp_server.py", [
    (
        '    {\n        "name": "ragraf_quality_prune",\n',
        '    {\n'
        '        "name": "ragraf_quality_trace",\n'
        '        "description": (\n'
        '            "ТРАССА ПОДТВЕРЖДЁННОГО СБОЯ: записать сбой кейса целиком "\n'
        '            "(объявление, шаги сеанса, решения гейта, ревизия индекса), "\n'
        '            "показать сохранённые и повторить трассу. Повтор называет "\n'
        '            "вердикт: still_failing, fixed (только на той же ревизии), "\n'
        '            "other_rev, not_reproducible. Пройденный кейс не пишется.\\n\\n"\n'
        '            "Тип: действие с журналом. Меняет: только журнал сбоев "\n'
        '            "(таблица quality_trace), индекс и документы не трогает.\\n"\n'
        '            "Не меняет: граф, чанки, базу.\\n"\n'
        '            "Возвращает: trace_id, digest, вердикт повтора и причину.\\n"\n'
        '            "Сначала: quality_suite --session, затем save с тем же session."\n'
        '        ),\n'
        '        "inputSchema": {\n'
        '            "type": "object",\n'
        '            "properties": {\n'
        '                "action": {"type": "string", "enum": ["save", "list", "replay"],\n'
        '                           "default": "list"},\n'
        '                "case_id": {"type": "string",\n'
        '                            "description": "кейс, чей сбой записывается"},\n'
        '                "trace_id": {"type": "integer", "default": 0},\n'
        '                "session": {"type": "string",\n'
        '                            "description": "сеанс, чьи шаги попадут в трассу"},\n'
        '                "label": {"type": "string", "default": ""},\n'
        '            },\n'
        '            "additionalProperties": False,\n'
        '        },\n'
        '    },\n'
        '    {\n        "name": "ragraf_quality_prune",\n',
        "описание инструмента",
    ),
    (
        '    "ragraf_quality_prune": {\n',
        '    "ragraf_quality_trace": {\n'
        '        "title": "Трасса подтверждённого сбоя: запись, список и повтор",\n'
        '        "readOnlyHint": False, "destructiveHint": False,\n'
        '        "idempotentHint": True, "openWorldHint": False,\n'
        '    },\n'
        '    "ragraf_quality_prune": {\n',
        "подсказки инструмента",
    ),
    (
        '            "ragraf_quality_prune": lambda a: f().op_quality_prune(\n',
        '            "ragraf_quality_trace": lambda a: f().op_quality_trace(\n'
        '                action=str(a.get("action") or "list"),\n'
        '                case_id=str(a.get("case_id") or ""),\n'
        '                trace_id=int(a.get("trace_id") or 0),\n'
        '                session=str(a.get("session") or ""),\n'
        '                label=str(a.get("label") or ""),\n'
        '            ),\n'
        '            "ragraf_quality_prune": lambda a: f().op_quality_prune(\n',
        "обработчик",
    ),
])

# --- базовая линия изданий -------------------------------------------------
patch("src/ragraf/edition_baseline.json", [(
    '        "quality_prune",\n        "quality_pair"\n      ]',
    '        "quality_prune",\n        "quality_pair",\n        "quality_trace"\n      ]',
    "возможность quality-loop",
)])

# --- набор проверок в ядро -------------------------------------------------
patch("tools/check_all.py", [(
    '    "test_contract_pin.py",\n',
    '    "test_contract_pin.py",\n'
    '    # X7: трассы подтверждённых сбоев. Набор песочный: свой журнал в %TEMP%,\n'
    '    # живой индекс не открывается.\n'
    '    "test_quality_traces.py",\n',
    "CORE",
)])

print("[done]")
