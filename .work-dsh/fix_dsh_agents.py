"""Точечная правка ~/.dsh/AGENTS.md: пароль — в хранилище, «YAML Edits» — на плагин.

Зачем отдельный скрипт: файл лежит ВНЕ рабочего каталога, инструменты правки его
не видят, а `-replace` в PowerShell молча ничего не меняет, если строка не
совпала. Здесь каждая замена проверяется по числу срабатываний, а результат
сверяется до подмены живого файла.

Значение пароля в скрипт НЕ вписано намеренно: старая строка находится
шаблоном (`root`/<любое>`), иначе секрет попал бы ещё и в журнал вызовов.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

LIVE = Path(sys.argv[1])

ENV_OLD = re.compile(r"(?m)^- \*\*Env:\*\* MySQL 9\.7\.2 \(`root`/[^)]*\)[^\n]*$")
ENV_NEW = ("- **Env:** MySQL 9.7.2 (local, user `root`; the password lives in the RAGRAF "
           "vault — `ragraf.py secrets show \"MySQL root @127.0.0.1:3306\"` — never print "
           "it), PHP 8.5.0 (`C:\\\\tools\\\\php85\\\\php.exe`), IIS running.")

YAML_OLD = re.compile(r"(?m)^- \*\*YAML Edits:\*\*[^\n]*$")
YAML_NEW = (
    "- **HARNESS wiring (RAGRAF):** it is the plugin `ragraf-dsh`, not a hand-edited YAML block:\n"
    "  `python tools\\\\install_dsh_plugin.py install --profile desktop` in `C:\\\\AutoClaw\\\\RAGRAF`\n"
    "  (verify with `... check --profile desktop`). The old `mcp-ragraf` / `hooks-shared`\n"
    "  profile entries are gone — do not add them back.\n"
    "- **YAML Edits (other plugins):** `cordis.patch.yml` needs `insert` with a mandatory `id`.\n"
    "  Hook config and plugin layers are read once at start-up: restart the app after changing\n"
    "  either. Details: `C:\\\\AutoClaw\\\\RAGRAF\\\\docs\\\\03_implementation\\\\DSH-PLUGIN.md`."
)


def main() -> int:
    text = LIVE.read_text(encoding="utf-8")
    checks: list[tuple[str, bool]] = []

    env_hits = len(ENV_OLD.findall(text))
    checks.append(("строка Env с паролем найдена ровно один раз", env_hits == 1))
    text = ENV_OLD.sub(ENV_NEW, text)

    yaml_hits = len(YAML_OLD.findall(text))
    checks.append(("строка «YAML Edits» найдена ровно один раз", yaml_hits == 1))
    text = YAML_OLD.sub(YAML_NEW, text)

    checks.append(("пароля в файле больше нет", re.search(r"`root`/\S", text) is None))
    checks.append(("указатель на хранилище появился", "ragraf.py secrets show" in text))
    checks.append(("плагин назван в правилах", "ragraf-dsh" in text))
    checks.append(("старая формулировка ушла", "cordis.patch.yml` requires" not in text))
    checks.append(("структура не изменилась (1 H1 + 7 H2)",
                   len(re.findall(r"(?m)^## ", text)) == 7
                   and len(re.findall(r"(?m)^# ", text)) == 1))

    ok = all(flag for _, flag in checks)
    for title, flag in checks:
        print(f"  [{'OK ' if flag else 'FAIL'}] {title}")
    if not ok:
        return 1
    sandbox = LIVE.with_name(LIVE.name + ".sandbox-fix")
    sandbox.write_text(text, encoding="utf-8", newline="\n")
    print(f"  песочница записана: {sandbox} ({len(text.encode('utf-8'))} байт)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
