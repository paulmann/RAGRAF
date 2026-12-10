"""MCP: два инструмента пина и инвентарь поставки для новой возможности."""

import pathlib

root = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\_x6")
p = root / "src" / "ragraf" / "mcp_server.py"
text = p.read_text(encoding="utf-8")

anchor = '''    {
        "name": "ragraf_preflight",
'''
tools = '''    {
        "name": "ragraf_contract_pin_status",
        "description": (
            "ПИННИНГ ПОДПИСИ ОПЕРАЦИЙ: что подтверждено человеком, что разошлось "
            "с текущим описанием. Хеш считается по каноническому описанию "
            "операции (имя, параметры с умолчаниями, ключи ответа) через "
            "surface — второго описания поверхности нет. В ответе: пины с "
            "возрастом, расхождения (оба хеша и возраст пина), неподтверждённые "
            "операции, устаревшие пины и события журнала (pin_mismatch — "
            "высокий уровень, pin_break — вызов, которого уже нет в описании). "
            "Ничего не меняет. Возможность издания enterprise (contract-pin)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "default": 50,
                          "description": "сколько последних событий журнала показать"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_contract_pin_approve",
        "description": (
            "ПОДТВЕРДИТЬ ТЕКУЩЕЕ ОПИСАНИЕ операции (или всех операций) — пин "
            "ставится на релиз, а не на каждый запуск. Автор обязателен: пин без "
            "автора неотличим от самоподписи. Автоматического подтверждения нет: "
            "при расхождении RAGRAF сообщает, а не «чинит» пин сам. Возможность "
            "издания enterprise (contract-pin)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {"type": "string", "description": "какую операцию подтвердить"},
                "everything": {"type": "boolean", "default": False,
                               "description": "подтвердить описание всех операций"},
                "by": {"type": "string", "description": "кто подтверждает (обязательно)"},
                "note": {"type": "string", "description": "пометка к пину"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_preflight",
'''
assert text.count(anchor) == 1
text = text.replace(anchor, tools, 1)

anchor = '''    "ragraf_preflight": {
'''
meta = '''    "ragraf_contract_pin_status": {
        "title": "Пиннинг подписи операций: что подтверждено и что разошлось",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_contract_pin_approve": {
        "title": "Подтвердить текущее описание операции (пин на релиз)",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_preflight": {
'''
assert text.count(anchor) == 1
text = text.replace(anchor, meta, 1)

anchor = '''            "ragraf_preflight": lambda a: f().op_preflight(
'''
handlers = '''            "ragraf_contract_pin_status": lambda a: f().op_contract_pin_status(
                limit=int(a.get("limit") or 50),
            ),
            "ragraf_contract_pin_approve": lambda a: f().op_contract_pin_approve(
                op=str(a.get("op") or ""),
                everything=bool(a.get("everything") or False),
                by=str(a.get("by") or ""),
                note=str(a.get("note") or ""),
            ),
            "ragraf_preflight": lambda a: f().op_preflight(
'''
assert text.count(anchor) == 1
text = text.replace(anchor, handlers, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("mcp_server: два инструмента пина")

# --- Инвентарь поставки -----------------------------------------------------
p = pathlib.Path(r"C:\AutoClaw\RAGRAF\enterprise\inventory.toml")
text = p.read_text(encoding="utf-8")
if 'feature = "contract-pin"' not in text:
    anchor = '[[shipped]]\nfeature = "contract-drift"'
    block = '''[[shipped]]
feature = "contract-pin"
edition = "enterprise"
files = ["src/ragraf/pin.py"]
tests = ["tests/test_contract_pin.py"]
why = """
Пиннинг подписи операций: канонический хеш описания (имя, параметры с
умолчаниями, ключи ответа) подтверждается человеком, наблюдается на каждом
вызове (колонка `observed_hash` в журнале вызовов, догоняющей миграцией) и
сравнивается с пином. События живут в `control.sqlite`: `pin_mismatch` (описание
разошлось с пином; оба хеша и возраст пина) и `pin_break` (после расхождения
пришёл вызов, которого уже нет в описании; ссылка на событие расхождения).

Почему это платно. Платная часть — не хеш, а КОНТРАКТ: кто и когда принял
описание, чем оно отличается сейчас и что именно сломалось у клиента. Это
обязательство перед интегратором, а не удобство: без журнала событий расхождение
выглядит как «индекс врёт».

Границы названы прямо: пин описывает ОБЪЯВЛЕНИЕ, а не поведение; ключи ответа
видны только у операций, собранных литералом; автоматического подтверждения нет —
пин ставится на релиз человеком. Поведение проверяется
`tests/test_contract_pin.py`: расхождение умолчания, тишина после подтверждения,
связь `pin_break` с расхождением, молчание на нетронутых операциях, переживание
перезапуска и детерминизм хеша.
"""

'''
    assert text.count(anchor) == 1
    text = text.replace(anchor, block + anchor, 1)
    p.write_text(text, encoding="utf-8", newline="\n")
    print("inventory: contract-pin (enterprise)")
else:
    print("inventory: запись уже есть")
