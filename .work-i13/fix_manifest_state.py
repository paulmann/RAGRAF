"""Пометка правила поставки соответствует факту после снятия копий.

Проверка `tools/check_release_manifest.py` (правило 6) требует: `active` —
правило обязано отсекать хотя бы один файл, `guard` — не отсекать ни одного
(страховка на будущее). После снятия копий 25.10.2026 (ПРОМТ-И13) правило
`**/*.bak-*` перестало отсекать файлы, и честная пометка теперь `guard`:
правило остаётся, но оно страховка, а не действующее исключение.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
MANIFEST = ROOT / "tools/release/manifest.toml"

OLD = ('[[exclude]]\npattern = "**/*.bak-*"\nstate = "active"\n'
       'why = "резервная копия с меткой задачи в имени: имя вида file.md.bak-20261024-stage3"')
NEW = ('[[exclude]]\npattern = "**/*.bak-*"\nstate = "guard"\n'
       'why = "резервная копия с меткой задачи в имени (file.md.bak-20261024-stage3). Копий в дереве '\
       'больше нет — раз все сняты по §8.23, правило работает страховкой на будущее"')


def main() -> int:
    text = MANIFEST.read_text(encoding="utf-8")
    if text.count(OLD) != 1:
        print(f"ОТКАЗ: правило встречается {text.count(OLD)} раз")
        return 1
    MANIFEST.write_bytes(text.replace(OLD, NEW).encode("utf-8"))
    print("  tools/release/manifest.toml: **/*.bak-* → guard (копий в дереве нет)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
