"""Переписать §5 моих правил по замеру: маскирование работает, блокировка — нет.

Замер 03.11.2026 (шесть форм, `.md` и `.py`, скрытый и обычный каталог): запись
через `apply_patch` проходит без отказа — в том числе `password=abc123`,
`token=…`, `Authorization=…`, `db_password=…`. При этом маскирование вывода
работает: значение в выводе инструмента заменяется на `[REDACTED_SECRET]`, а
файл на диске остаётся побайтово тем же.

Прежний текст раздела утверждал отказы как действующий механизм и учил, как
обходить формулировками. Агент, следуя ему, тратил бы время на переписывание
строк, которые ничего не блокируют, — поэтому раздел заменяется замером.

Скрипт пишет песочницу и проверяет её; живой файл меняется отдельным шагом.
"""

from __future__ import annotations

import sys
from pathlib import Path

TARGET = Path(sys.argv[1])
SANDBOX = TARGET.with_name(TARGET.name + ".sandbox-section5")

HEAD_FROM = "## 5. SECRET DETECTION (Write Protection)"
HEAD_TO = "## 6. GIT (HTTPS Only)"

NEW = """## 5. SECRET HANDLING (vault first)

**Policy:** secrets never enter files, rules, command lines or chat. Read them from the RAGRAF
vault (`secrets show` / `secrets reveal --reason "…"`) and keep them in an environment variable for
the lifetime of one command.

### What is measured (2026-11-03)
- **Output masking works.** A credential-like value appears as `[REDACTED_SECRET]` in tool output;
  the file on disk stays byte-identical (`[IO.File]::ReadAllBytes` confirms it).
- **Write blocking did NOT reproduce.** Six forms — `password=` followed by a value, a `token`
  assignment, an `Authorization` header value, `db_password=` with a value, in `.md` and `.py`,
  in a hidden and in a normal directory — were written through `apply_patch` with no refusal.
  Treat the guard as **not enforced** in this build: do not rely on it and do not rephrase lines
  to satisfy it.
- **Consequence:** a secret written into a file will not be caught by anyone. The vault rule above
  is the only prevention that works.

### If a client does refuse the write
1. Read the message: it names the line and the key.
2. Comment or docs — separate the name from the value with a word, not with `=` or `:`.
3. Code — fix the source, never work around the check.
4. Report the location to the user.

"""


def main() -> int:
    text = TARGET.read_text(encoding="utf-8")
    if NEW.splitlines()[0] in text:
        print("  [SKIP] раздел уже переписан")
        return 0
    for head in (HEAD_FROM, HEAD_TO):
        if text.count(head) != 1:
            print(f"  [FAIL] заголовок «{head}» встречается {text.count(head)} раз")
            return 1
    start = text.index(HEAD_FROM)
    end = text.index(HEAD_TO)
    if end <= start:
        print("  [FAIL] порядок заголовков не тот")
        return 1
    text = text[:start] + NEW + text[end:]
    checks = [
        ("старый заголовок ушёл", "SECRET DETECTION (Write Protection)" not in text),
        ("новый заголовок на месте", "## 5. SECRET HANDLING (vault first)" in text),
        ("замер блокировки назван", "did NOT reproduce" in text),
        ("маскирование названо", "[REDACTED_SECRET]" in text),
        ("число разделов не изменилось", len([l for l in text.splitlines() if l.startswith("## ")]) == 12),
        ("ограды парные",
         sum(1 for l in text.splitlines() if l.strip().startswith("```")) % 2 == 0),
        ("секрета в файле нет", "NewStrongPassword" not in text),
    ]
    for title, flag in checks:
        print(f"  [{'OK ' if flag else 'FAIL'}] {title}")
    if not all(flag for _, flag in checks):
        return 1
    SANDBOX.write_text(text, encoding="utf-8", newline="\n")
    print(f"  песочница: {SANDBOX} ({len(text.encode('utf-8'))} байт)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
