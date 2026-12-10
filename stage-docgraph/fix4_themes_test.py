# -*- coding: utf-8 -*-
"""Закрепить свойство: `themes` не требует модели.

Измерено на живом корпусе до правки: `--mode themes` отвечал «LLM не настроен», хотя
темы читаются из слоя и модель им не нужна. Правка перенесла ветвь выше проверки
модели; теперь свойство проверяется набором, иначе оно вернётся молча.

Проверка ставится в раздел 4, где уже есть корпус с пустым слоем (`cfg2`) и вариант
базовой линии с разрешённой возможностью (`variant`): только там оба условия
одновременно выполнены, и отказ обязан назвать СЛОЙ, а не модель.
"""

from __future__ import annotations

import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
TEST = LIVE / "tests" / "test_docgraph_search.py"

OLD = '''    check(layer_block.get("code") == "layer_empty",
          "пустой слой назван своим кодом, а не «нет модели»", str(layer_block)[:160])
'''

NEW = '''    check(layer_block.get("code") == "layer_empty",
          "пустой слой назван своим кодом, а не «нет модели»", str(layer_block)[:160])

    # Темы читаются из слоя, и модель им не нужна. Значит и отказ обязан называть
    # слой, а не ненастроенный LLM: иначе читатель пойдёт настраивать ключи, которые
    # этому режиму не требуются (замер: до правки порядка проверок так и было).
    os.environ[edition.BASELINE_ENV] = str(variant)
    try:
        probe = Facade(cfg2, tool="selftest", telemetry=False, watch=False)
        try:
            themes_no_llm = probe.op_search("licence", limit=5, mode="themes")
        finally:
            probe.close()
    finally:
        os.environ.pop(edition.BASELINE_ENV, None)
    themes_block = themes_no_llm.get("degraded") or {}
    check(themes_block.get("code") == "layer_empty",
          "themes без модели называет слой, а не модель", str(themes_block)[:160])
'''


def main() -> int:
    text = TEST.read_text(encoding="utf-8")
    if "themes без модели называет слой" in text:
        print("  набор уже содержит проверку — пропуск")
        return 0
    if text.count(OLD) != 1:
        raise SystemExit(f"якорь: вхождений {text.count(OLD)} (нужно одно)")
    TEST.write_text(text.replace(OLD, NEW, 1), encoding="utf-8", newline="\n")
    print("  tests/test_docgraph_search.py: свойство «themes без модели» закреплено")
    return 0


if __name__ == "__main__":
    sys.exit(main())
