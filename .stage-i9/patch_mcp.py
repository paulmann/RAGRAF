"""Инструмент MCP `ragraf_compact` (этап 9).

Определение и обработчик дописываются рядом с `ragraf_index_status`: тот же
раздел «состояние и доверие», та же пара «что показывает / что меняет».
"""

from __future__ import annotations

import pathlib
import sys

PATH = pathlib.Path(r"C:\AutoClaw\RAGRAF\src\ragraf\mcp_server.py")

TOOL_ANCHOR = '''    {
        "name": "ragraf_context",
'''

TOOL_NEW = '''    {
        "name": "ragraf_compact",
        "description": (
            "Политика хранения .ragraf: сколько занимают граф, лексика, хранилище "
            "управления и каталог cpg, что удаляется вместе с ревизией и где нужен "
            "VACUUM. По умолчанию только ПЛАН (ничего не меняется). apply=true "
            "удаляет хвост ротации, артефакты CPG вне хранения и временные файлы, "
            "затем VACUUM там, где это оправдано. Меняющая диск операция: "
            "вызывать после плана и бэкапа."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "apply": {
                    "type": "boolean",
                    "default": False,
                    "description": "выполнить очистку (по умолчанию только план)",
                },
                "vacuum": {
                    "type": "boolean",
                    "description": "VACUUM: true — выполнить, false — не выполнять, "
                                   "не задано — по порогу свободных страниц",
                },
                "retain": {
                    "type": "integer",
                    "description": "сколько последних ревизий хранить (по умолчанию retain_revs)",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_context",
'''

HANDLER_ANCHOR = '''            "ragraf_index_status": lambda a: f().op_index_status(),
'''

HANDLER_NEW = '''            "ragraf_index_status": lambda a: f().op_index_status(),
            # Политика хранения: план по умолчанию, выполнение — только по явному
            # apply=true. Инструмент добавлен после замера 30.10.2026, когда
            # `.ragraf` занимал 26,8 ГБ при 8,8 ГБ данных индекса.
            "ragraf_compact": lambda a: f().op_compact(
                apply=bool(a.get("apply")),
                vacuum=(None if a.get("vacuum") is None else bool(a.get("vacuum"))),
                retain=(int(a["retain"]) if a.get("retain") not in (None, "") else None),
            ),
'''


def main() -> int:
    text = PATH.read_text(encoding="utf-8")
    if "ragraf_compact" in text:
        print("mcp_server.py: уже применено")
        return 0
    for label, anchor, replacement in (
        ("TOOLS", TOOL_ANCHOR, TOOL_NEW),
        ("handlers", HANDLER_ANCHOR, HANDLER_NEW),
    ):
        if text.count(anchor) != 1:
            print(f"СТОП: {label}: вхождений {text.count(anchor)}, ожидалось 1")
            return 1
        text = text.replace(anchor, replacement, 1)
    PATH.write_text(text, encoding="utf-8", newline="\n")
    print(f"mcp_server.py обновлён ({len(text)} байт)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
