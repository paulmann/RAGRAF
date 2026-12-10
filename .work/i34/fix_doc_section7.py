"""Заменить §7 документа (открытый вопрос теперь снят замером)."""
from __future__ import annotations

from pathlib import Path

DOC = Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\HARNESS-44.7-BRIDGE.md")

OLD_START = "## 7. Открытый вопрос (честно)"
OLD_END = "## 8. Откат"

NEW = """## 7. Вопрос, который был открыт и снят замером

Разрешает ли загрузчик клиента peer-зависимости моста (`@deepseek-ai/dsh-llm`,
`dsh-agent`, `dsh-session`, `cordis`) из собственной сборки — **да**. Пробный
плагин в профиле импортировал `dsh-llm` (66 экспортов) и сам мост (4 экспорта);
подробности и остальные замеры второй итерации — в §9.

"""


def main() -> int:
    body = DOC.read_text(encoding="utf-8")
    start = body.index(OLD_START)
    end = body.index(OLD_END)
    DOC.write_text(body[:start] + NEW + body[end:], encoding="utf-8", newline="\n")
    print("§7 заменён")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
