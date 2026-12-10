"""Сборка новой редакции правил AutoClaw (~/.pi/agent/AGENTS.md) из присланной.

Присланный файл — сжатая редакция, но в нескольких местах он несёт устаревшее
или секретное. Каждое место правится по замеру, а не по вкусу:

1. **Пароль MySQL** — два места с открытым значением. Замер 03.11.2026: это
   значение локальному MySQL уже НЕ подходит (отказ доступа), а подходит запись
   хранилища `MySQL root @127.0.0.1:3306`. Правило, ведущее к неверному паролю,
   хуже отсутствия правила — заменяем указателем на хранилище.
2. **`scripts/check-version-consist.sh`** — такого файла нет; в `Clean_BOM_Senior`
   лежит `check-version-consistency.sh` (замер Test-Path).
3. **«Missing: pwsh, shellcheck» на Debian** — shellcheck там есть, 0.9.0
   (`/usr/bin/shellcheck`, замер по ssh); отсутствует только `pwsh`.
4. **Правило про порты 21/22/7777** — «только 192.168.31.0/24 и один внешний
   адрес» неверно: в цепочке `RESTRICT-FTP-SSH` 48 ACCEPT и 3 DROP, то есть
   именованный список сетей на каждый порт.
5. **Подключение DSH** — добавлен раздел про плагин `ragraf-dsh`: ручная правка
   `cordis.patch.yml` для RAGRAF больше не способ установки, а бюджет
   инструкций `~/.dsh/AGENTS.md` ограничен 65 536 байт.

Скрипт НЕ пишет в живой файл: он собирает песочницу и проверяет её. Подмена
живого файла — отдельным шагом, после проверки.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SOURCE = Path(sys.argv[1])
TARGET = Path(sys.argv[2])
SANDBOX = TARGET.with_name(TARGET.name + ".sandbox-new")

VAULT = "MySQL root @127.0.0.1:3306"

CREDENTIALS_NEW = f"""**Credentials:** host `127.0.0.1`, user `root`, password — in the **RAGRAF vault only**:
record `{VAULT}`. Never put it into a file, a rule, a command line or a chat message.
(Measured 2026-11-03: the value that used to sit in these rules no longer authenticates; the
vault record does.)"""

USAGE_NEW = ('$env:MYSQL_PWD = (python C:\\AutoClaw\\RAGRAF\\tools\\ragraf.py secrets reveal '
             f'"{VAULT}" --reason "local MySQL check")')

QUICKREF_NEW = (f"- **Password:** RAGRAF vault record `{VAULT}`, into `MYSQL_PWD` only "
                "(never into a file)")

DSH_BLOCK = """### DSH / HARNESS wiring (measured 2026-11-03)
Wiring is the plugin `ragraf-dsh`, **not** a hand-edited profile YAML block:
```powershell
cd C:\\AutoClaw\\RAGRAF
.\\.venv\\Scripts\\python.exe tools\\install_dsh_plugin.py check --profile desktop   # install / remove likewise
```
- Hook config (`$DSH_HOME\\ragraf\\hooks.json`) and plugin layers are read **once at start-up**:
  restart the app after changing either.
- `~/.dsh/AGENTS.md` must stay under 64 KiB: the preset's `agent-instructions` budget is 65536 and
  an oversized file is dropped whole. `install_dsh_plugin.py check` reports the effective budget.
- The old `mcp-ragraf` / `hooks-shared` profile entries are obsolete — do not add them back.
  Details: `C:\\AutoClaw\\RAGRAF\\docs\\03_implementation\\DSH-PLUGIN.md`.

"""

STEPS = [
    (r"\*\*Credentials:\*\*\n```\n[^`]*?```", CREDENTIALS_NEW, "блок Credentials с паролем"),
    (r"^\$env:MYSQL_PWD = '[^']*'$", USAGE_NEW, "строка MYSQL_PWD"),
    (r"^- \*\*Password[:=].*$", QUICKREF_NEW, "пароль в Quick Reference"),
    (r"scripts/check-version-consist\.sh", "scripts/check-version-consistency.sh",
     "имя гейта shellcheck"),
    (r"^\*\*Missing:\*\* `pwsh`, `shellcheck`$",
     "**Missing:** `pwsh`. `shellcheck` 0.9.0 is installed on the host "
     "(`/usr/bin/shellcheck`, measured 2026-11-03); the 0.11.0 gate runs on Windows.",
     "«Missing: pwsh, shellcheck»"),
    (r"^\*\*Firewall:\*\* Ports 21/22/7777 accept only.*$",
     "**Firewall:** ports 21/22/7777 accept a named list of networks and then `DROP` "
     "(measured 2026-11-03: 48 ACCEPT + 3 DROP). The live list is the source of truth: "
     "`iptables -L RESTRICT-FTP-SSH -n`.",
     "описание firewall"),
    (r"^### \.gitignore \(Mandatory\)$", DSH_BLOCK + "### .gitignore (Mandatory)",
     "вставка раздела DSH"),
]


def strip_wrapper(text: str) -> str:
    text = text.replace("\r\n", "\n").strip("\n")
    if text.startswith("```markdown"):
        text = text[len("```markdown"):].lstrip("\n")
    if text.endswith("```"):
        text = text[:-3].rstrip("\n")
    while text.endswith("---"):
        text = text[:-3].rstrip("\n")
    return text + "\n"


def main() -> int:
    text = strip_wrapper(SOURCE.read_text(encoding="utf-8"))
    report = []
    for pattern, replacement, title in STEPS:
        hits = len(re.findall(pattern, text, re.M))
        if hits != 1:
            raise SystemExit(f"правка «{title}»: вхождений {hits}, ожидалось 1 — сборка остановлена")
        text = re.sub(pattern, lambda _m, r=replacement: r, text, flags=re.M)
        report.append(f"  [OK ] {title}")
    size = len(text.encode("utf-8"))
    checks = [
        ("прежнего значения пароля нет", "NewStrongPassword" not in text),
        ("указатель на хранилище в трёх местах", text.count(VAULT) == 3),
        ("плагин DSH назван и перезапуск назван", "ragraf-dsh" in text and "restart the app" in text),
        ("имя гейта shellcheck верное",
         "check-version-consistency.sh" in text and "check-version-consist.sh" not in text),
        ("shellcheck на хосте — 0.9.0", "0.9.0 is installed" in text),
        ("firewall описан проверяемой командой", "RESTRICT-FTP-SSH" in text),
        ("12 разделов верхнего уровня", len(re.findall(r"(?m)^## ", text)) == 12),
        ("объём < 25 КБ", size < 25000),
    ]
    for line in report:
        print(line)
    for title, flag in checks:
        print(f"  [{'OK ' if flag else 'FAIL'}] {title}")
    if not all(flag for _, flag in checks):
        return 1
    SANDBOX.write_text(text, encoding="utf-8", newline="\n")
    print(f"  песочница: {SANDBOX} ({size} байт, строк {text.count(chr(10))})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
