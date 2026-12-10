# -*- coding: utf-8 -*-
"""X20: заполнить `changes` в состоянии, короткая сводка и отчёт из того же state."""
import pathlib

path = pathlib.Path("tools/release/gate_release.py")
text = path.read_text(encoding="utf-8")

# 1. Состояние получает пустой блок изменений.
OLD_STATE = '''    state: dict = {"blocks": [], "warnings": [], "actions": [],
                   "version": safe_version(source),
                   "ops": "", "tools": "", "behaviour": "", "behaviour_note": ""}'''
NEW_STATE = '''    state: dict = {"blocks": [], "warnings": [], "actions": [],
                   "version": safe_version(source),
                   "ops": "", "tools": "", "behaviour": "", "behaviour_note": "",
                   # Перечни изменений заполняются, когда есть прошлый выпуск;
                   # ключи есть ВСЕГДА — клиенту не надо гадать, «пусто или не считали».
                   "changes": {"ops_changed": [], "tools_changed": [],
                               "samples_changed": [], "history_since": {"total": 0,
                                                                        "authors": {}}}}'''
if text.count(OLD_STATE) != 1:
    raise SystemExit("якорь состояния не найден один раз")
text = text.replace(OLD_STATE, NEW_STATE)

# 2. Заполнение перечней после проверок сводки и проб.
ANCHOR = '''    if samples_message.startswith("WARN"):
        state["warnings"].append(samples_message.replace("WARN: ", ""))'''
FILL = '''    if samples_message.startswith("WARN"):
        state["warnings"].append(samples_message.replace("WARN: ", ""))
    # Перечни изменений считаются по тем же двум манифестам, что и проверки выше:
    # третьего источника «что изменилось» не заводится.
    previous_path = Path(args.previous).resolve() if args.previous else None
    if previous_path is not None:
        names = diff_names(previous_path, tree / builder.PINS_ARTIFACT)
        state["changes"]["ops_changed"] = names["ops_changed"]
        state["changes"]["tools_changed"] = names["tools_changed"]
        state["changes"]["samples_changed"] = samples_changes(previous_path,
                                                             tree / builder.PINS_ARTIFACT)
        state["changes"]["history_since"] = history_since(tree, previous_path)'''
if text.count(ANCHOR) != 1:
    raise SystemExit("якорь заполнения не найден один раз")
text = text.replace(ANCHOR, FILL)

# 3. Краткость: строка про изменения и предел длины сводки.
OLD_ACTIONS = '''    actions = list(state.get("actions") or [])
    if actions:
        lines.append("действие: " + "; ".join(actions[:4]))'''
NEW_ACTIONS = '''    actions = list(state.get("actions") or [])
    if actions:
        lines.append("действие: " + "; ".join(actions[:4]))
    changes = state.get("changes") or {}
    ops_changed = list(changes.get("ops_changed") or []) + list(changes.get("tools_changed") or [])
    sample_items = list(changes.get("samples_changed") or [])
    history = changes.get("history_since") or {}
    if ops_changed or sample_items or history.get("total"):
        parts = []
        if ops_changed:
            parts.append(f"описания: {_short_list(ops_changed)}")
        if sample_items:
            places = [f"{item.get('op')}: {', '.join(item.get('paths') or []) or 'место не названо'}"
                      for item in sample_items]
            parts.append(f"поведение: {_short_list(places)}")
        if history.get("total"):
            authors = ", ".join(f"{name}: {number}"
                                for name, number in sorted((history.get("authors") or {}).items(),
                                                           key=lambda pair: (-pair[1], pair[0]))[:3])
            parts.append(f"смен набора: {history['total']}" + (f" ({authors})" if authors else ""))
        lines.append("с прошлого выпуска: " + "; ".join(parts))'''
if text.count(OLD_ACTIONS) != 1:
    raise SystemExit("якорь действий не найден один раз")
text = text.replace(OLD_ACTIONS, NEW_ACTIONS)

# 4. Предел длины сводки и короткий перечень.
OLD_RETURN = '''    lines.append("вердикт: " + verdict)
    return code, lines'''
NEW_RETURN = '''    lines.append("вердикт: " + verdict)
    # Сводка не длиннее 15 строк: это отчёт для человека, который смотрит на
    # конец прогона. Перечни уже сокращены через «и ещё N».
    if len(lines) > 15:
        lines = lines[:14] + [lines[-1]]
    return code, lines'''
if text.count(OLD_RETURN) != 1:
    raise SystemExit("якорь возврата не найден один раз")
text = text.replace(OLD_RETURN, NEW_RETURN)

HELPER_ANCHOR = "def safe_version(source: Path) -> str:"
HELPER = '''def _short_list(items: list[str], limit: int = 3) -> str:
    """Перечень без длинного хвоста: «a, b, c и ещё 4»."""
    names = [str(item) for item in items]
    if len(names) <= limit:
        return ", ".join(names)
    return ", ".join(names[:limit]) + f" и ещё {len(names) - limit}"


def safe_version(source: Path) -> str:'''
if text.count(HELPER_ANCHOR) != 1:
    raise SystemExit("якорь helper не найден один раз")
text = text.replace(HELPER_ANCHOR, HELPER)

path.write_text(text, encoding="utf-8", newline="\n")
print("gate обновлён")
