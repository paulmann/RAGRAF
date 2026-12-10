"""Уложить AGENTS.md в бюджет: запас не меньше 2 000 байт при бюджете 65 536.

Замер: до правок 63 721 байт (запас 1 815) — то есть проверка бюджета была
нарушена УЖЕ до этапа 9; моё дополнение про `compact` добавило 140 байт.
Поэтому правка не «убирает своё», а возвращает файл в бюджет: команда про
хранилище остаётся одной строкой, а датированный снимок 25.10.2026 сжимается
без потери фактов и даты.
"""

from __future__ import annotations

import pathlib
import sys

PATH = pathlib.Path(r"C:\AutoClaw\RAGRAF\AGENTS.md")
BUDGET = 65536
SPARE = 2000

OLD_BLOCK = """# политика хранения: объём, хвост ротации, VACUUM (по умолчанию — только план)
python tools/ragraf.py -p config/ragraf.yaml compact --plan

"""

NEW_BLOCK = """python tools/ragraf.py -p config/ragraf.yaml compact --plan   # хранение: план

"""

OLD_SNAPSHOT = """    (свойство 11 той же 25-й проверки): замер 25.10.2026 после этапа И8 — 45 770 файлов, из них
    665 публикуется, 109 удержано правилами, 77 папкой издания, 9 — дубли обвязки,
    44 910 машино-локальные, файлов без места 0. Число машино-локальных растёт
    вместе с индексом (`.ragraf`), поэтому это снимок с датой, а не постоянная
    величина. Закрытые части изданий живут в
    `enterprise/` и в публикацию не входят никогда."""

NEW_SNAPSHOT = """    (свойство 11 той же 25-й проверки): замер 25.10.2026 — 45 770 файлов, из них
    665 публикуется, 109 удержано правилами, 77 папкой издания, 9 дублей обвязки,
    44 910 машино-локальные, файлов без места 0; число машино-локальных растёт с
    индексом, поэтому это снимок, а не постоянная величина. Закрытые части
    изданий — `enterprise/`, в публикацию не входят никогда."""

OLD_ADMIN = """python tests/check_admin_agents.py      # живые проверки API админ-панели (панель должна быть запущена)"""

NEW_ADMIN = """python tests/check_admin_agents.py      # живые проверки API админ-панели (панель запущена)"""


def main() -> int:
    text = PATH.read_text(encoding="utf-8")
    for label, old, new in (("block", OLD_BLOCK, NEW_BLOCK),
                            ("snapshot", OLD_SNAPSHOT, NEW_SNAPSHOT),
                            ("admin", OLD_ADMIN, NEW_ADMIN)):
        if text.count(old) != 1:
            print(f"СТОП: {label}: вхождений {text.count(old)}, ожидалось 1")
            return 1
        text = text.replace(old, new, 1)
    PATH.write_text(text, encoding="utf-8", newline="\n")
    size = PATH.stat().st_size
    print(f"AGENTS.md: {size} байт, запас {BUDGET - size} (нужно ≥ {SPARE})")
    if BUDGET - size < SPARE:
        print(f"СТОП: запас {BUDGET - size} меньше {SPARE} — сократить ещё")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
