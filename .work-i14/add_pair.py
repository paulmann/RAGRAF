"""Объявление пары для ссылки AGENTS.md → pyproject.toml:64.

Измерено чекером: `undeclared_ref` — ссылка есть, пары нет, попадание в объект
не проверяется и не объявлено. Пара формулируется через утверждение, а не через
номер строки: «необязательный набор `secrets`» обязан вести в строку, где этот
набор объявлен.
"""
from __future__ import annotations

import sys
from pathlib import Path

PATH = Path(r"C:\AutoClaw\RAGRAF\tools\check_line_refs.py")

ANCHOR = """    dict(doc="AGENTS.md", anchor="**Деградация вместо падения.**", path="src/ragraf/joern_server.py",
         marker="class JoernServerUnavailable"),
)"""

NEW = """    dict(doc="AGENTS.md", anchor="**Деградация вместо падения.**", path="src/ragraf/joern_server.py",
         marker="class JoernServerUnavailable"),
    # §6: необязательный набор `secrets` — строка, где он объявлен.
    dict(doc="AGENTS.md", anchor="необязательным набором `secrets`", path="pyproject.toml",
         marker='secrets = ["PyNaCl'),
)"""


def main() -> int:
    text = PATH.read_text(encoding="utf-8")
    if text.count(ANCHOR) != 1:
        print(f"ОТКАЗ: конец PAIRS не совпал ({text.count(ANCHOR)} совпадений)")
        return 1
    PATH.write_bytes(text.replace(ANCHOR, NEW).encode("utf-8"))
    print("  tools/check_line_refs.py: пара для pyproject.toml:64 объявлена")
    return 0


if __name__ == "__main__":
    sys.exit(main())
