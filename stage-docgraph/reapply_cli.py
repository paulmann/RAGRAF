# -*- coding: utf-8 -*-
"""Переложить правку `cli.py`: функции — в конец файла, разбор — перед `return p`.

Причина переделки измерена: вставка `cmd_docgraph` в середину файла сдвинула
номера строк, на которые ссылаются документы и копии навыка
(`tools/check_line_refs.py` держит ссылки `src/ragraf/cli.py:1117`, `:988-989`,
`:906`, `:444-447`, `:328-337`, `:809`). Сдвиг на сто строк сделал бы все шесть
ссылок неверными — то есть «мелкая правка» сломала бы проверяемость документа.

Поэтому: две функции команды стоят В КОНЦЕ файла (после `main`), а блок разбора
аргументов — в конце `build_parser`, перед `return p`. Тогда выше правки номера
строк не меняются вовсе.
"""

from __future__ import annotations

import ast
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch  # noqa: E402

LIVE = Path(r"C:\AutoClaw\RAGRAF")
CLI = LIVE / "src" / "ragraf" / "cli.py"

ANCHOR_USAGE = "def cmd_usage(args: argparse.Namespace, cfg: ProjectConfig) -> int:"
ANCHOR_DB = "    pdb.set_defaults(func=cmd_db, needs_config=True)"
ANCHOR_RETURN = "    ped.set_defaults(func=cmd_edition, needs_config=False)\n\n    return p\n"
ANCHOR_MAIN_GUARD = '\n\nif __name__ == "__main__":\n    raise SystemExit(main())\n'


def once(text: str, what: str, needle: str, *, allow_absent: bool = False) -> bool:
    count = text.count(needle)
    if count == 1:
        return True
    if count == 0 and allow_absent:
        return False
    raise SystemExit(f"{what}: вхождений {count}, а должно быть одно")


def main() -> int:
    text = CLI.read_text(encoding="utf-8")
    shutil.copy2(CLI, CLI.with_suffix(".py.bak-reapply"))

    # 1. Снять прежнюю вставку (функции стояли перед `cmd_usage`).
    #    Блок разбора мог и не попасть в файл: резервная копия снималась перед
    #    каждой записью, и копия второго шага содержит только первый. Поэтому
    #    снятие разбора допускает отсутствие, а снятие функций — нет.
    if once(text, "снятие функции", patch.CLI_FUNC + ANCHOR_USAGE):
        text = text.replace(patch.CLI_FUNC + ANCHOR_USAGE, ANCHOR_USAGE, 1)
    if once(text, "снятие разбора", ANCHOR_DB + patch.CLI_PARSER,
             allow_absent=True):
        text = text.replace(ANCHOR_DB + patch.CLI_PARSER, ANCHOR_DB, 1)
    if "cmd_docgraph" in text or "docgraph_action" in text:
        raise SystemExit("откат неполный: упоминания docgraph остались")

    # 3. Функции — в конец файла, перед точкой входа.
    once(text, "точка входа", ANCHOR_MAIN_GUARD)
    functions = (
        "\n\n# ---------------------------------------------------------------------------\n"
        "# Документный граф: команда стоит В КОНЦЕ файла намеренно. Вставка в\n"
        "# середину сдвинула бы номера строк, на которые ссылаются документы и две\n"
        "# копии навыка (`tools/check_line_refs.py` держит шесть таких ссылок).\n"
        "# ---------------------------------------------------------------------------\n"
        + patch.CLI_FUNC.rstrip("\n") + "\n"
    )
    text = text.replace(ANCHOR_MAIN_GUARD, functions + ANCHOR_MAIN_GUARD, 1)

    # 4. Разбор аргументов — в конце build_parser, перед `return p`.
    once(text, "конец build_parser", ANCHOR_RETURN)
    text = text.replace(ANCHOR_RETURN,
                        "    ped.set_defaults(func=cmd_edition, needs_config=False)\n"
                        + patch.CLI_PARSER + "\n    return p\n", 1)

    ast.parse(text)
    CLI.write_text(text, encoding="utf-8", newline="\n")
    lines = len(text.splitlines())
    print(f"cli.py переложен: строк {lines}, разбирается")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
