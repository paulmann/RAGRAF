import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\_x4\src\ragraf\mcp_server.py")
t = p.read_text(encoding="utf-8")

# 1. Схема инструмента: после блока ragraf_quality_diff (перед ragraf_quality_prune).
schema_anchor = '''    {
        "name": "ragraf_quality_prune",
'''
schema_new = '''    {
        "name": "ragraf_quality_pair",
        "description": (
            "ПАРНЫЙ ПРОГОН ПО ФИКСИРОВАННЫМ КЕЙСАМ: два прогона качества "
            "сравниваются по каждому кейсу (better/worse/not_sure). Кейс — "
            "ожидаемые пути, обязательные шаги и запрет обхода (файл "
            "quality-cases.yaml плюс задачи bench/tasks.yaml). Правило "
            "блокирующее: если хотя бы один ранее проходивший кейс упал, общий "
            "вердикт не может быть «не хуже» — находка regressions. Одинаковое "
            "состояние (та же ревизия и отпечаток) даёт все not_sure честно. "
            "От quality_diff отличается предметом: тот сравнивает показатели "
            "индекса и между ревизиями вердикт не выносит. Возможность издания "
            "pro (quality-loop)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_run": {"type": "integer", "description": "номер прогона «от»"},
                "to_run": {"type": "integer", "description": "номер прогона «до»"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_quality_prune",
'''
assert t.count(schema_anchor) == 1, ("schema", t.count(schema_anchor))
t = t.replace(schema_anchor, schema_new, 1)

# 2. Подсказки инструмента.
meta_anchor = '''    "ragraf_quality_prune": {
'''
meta_new = '''    "ragraf_quality_pair": {
        "title": "Парный прогон по фиксированным кейсам (регрессия видна сразу)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_quality_prune": {
'''
assert t.count(meta_anchor) == 1, ("meta", t.count(meta_anchor))
t = t.replace(meta_anchor, meta_new, 1)

# 3. Обработчик.
handler_anchor = '''            "ragraf_quality_prune": lambda a: f().op_quality_prune(
'''
handler_new = '''            "ragraf_quality_pair": lambda a: f().op_quality_pair(
                from_run=int(a.get("from_run") or 0),
                to_run=int(a.get("to_run") or 0),
            ),
            "ragraf_quality_prune": lambda a: f().op_quality_prune(
'''
assert t.count(handler_anchor) == 1, ("handler", t.count(handler_anchor))
t = t.replace(handler_anchor, handler_new, 1)

p.write_text(t, encoding="utf-8", newline="\n")
print("mcp_server: ragraf_quality_pair добавлен")
