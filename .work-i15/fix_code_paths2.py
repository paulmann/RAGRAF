"""Доводка кода и тестов под одну поставку (продолжение после отказа по счёту).

Скрипт идемпотентен: каждая замена объявляет ОЖИДАЕМОЕ число вхождений, поэтому
повторный прогон не «правит похожее» молча.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

PAIRS = [
    ("tests/test_shared_index.py",
     'REPO / "tools/release/manifest-pro.toml"',
     'REPO / "tools/release/manifest-enterprise.toml"', 2),
    ("tools/check_bom_crlf.py", '    "pro/README.md",', '    "enterprise/PRO-TIER.md",', 1),
    ("tools/check_bom_crlf.py", '    "enterprise/inventory.toml",',
     '    "enterprise/inventory.toml",\n    "enterprise/PRO-TIER.md",\n'
     '    "enterprise/ENTERPRISE-DELIVERY.md",\n    "enterprise/README.md",', 1),
    ("src/ragraf/shared_index.py", "`pro_only` в `manifest-pro.toml`), а операции фасада",
     "`pro_only` в `manifest-enterprise.toml`), а операции фасада", 1),
    ("src/ragraf/facade.py", "Дефект назван в `pro/PRO-DELIVERY.md` §5 и закрыт здесь: отказ",
     "Дефект назван в `enterprise/PRO-TIER.md` §5 и закрыт здесь: отказ", 1),
    ("tests/test_editions.py", "Дефект назван в `pro/PRO-DELIVERY.md` §5: импорт платного модуля",
     "Дефект назван в `enterprise/PRO-TIER.md` §5: импорт платного модуля", 1),
    ("tests/test_editions.py",
     "154, а pro/PRO-DELIVERY.md дублировал строку `shared-index`. Класс тот же,",
     "154, а документ уровня Pro дублировал строку `shared-index`. Класс тот же,", 1),
    ("tests/test_editions.py", 'f"pro/PRO-DELIVERY.md называет {pro_count} возможностей Pro"',
     'f"enterprise/PRO-TIER.md называет {pro_count} возможностей Pro"', 1),
    ("tests/test_editions.py", '"в pro/PRO-DELIVERY.md ровно одна строка shared-index"',
     '"в enterprise/PRO-TIER.md ровно одна строка shared-index"', 1),
    ("tools/release/manifest.toml",
     "# Возврат в Pro объявлен в `tools/release/manifest-pro.toml` полем `pro_only` —",
     "# Возврат в закрытую поставку объявлен в `tools/release/manifest-enterprise.toml`\n"
     "# полем `pro_only` —", 1),
    ("tools/release/manifest.toml",
     'why = "закрытый модуль Pro: общий индекс команды. В Pro возвращается объявлением '
     'pro_only в manifest-pro.toml"',
     'why = "закрытый модуль закрытой поставки: общий индекс команды. Возвращается '
     'объявлением pro_only в manifest-enterprise.toml"', 1),
    ("enterprise/inventory.toml", "и `tools/release/manifest-pro.toml` (`pro_only`), а",
     "и `tools/release/manifest-enterprise.toml` (`pro_only`), а", 1),
    ("enterprise/inventory.toml", "# принадлежат изданию Pro и описаны в `pro/inventory.toml`.",
     "# принадлежат уровню Pro и описаны здесь же, блоком ниже.", 1),
]


def main() -> int:
    changed = 0
    for name, old, new, expected in PAIRS:
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        count = text.count(old)
        if count == 0 and text.count(new):
            print(f"  {name}: уже исправлено ({old[:40]}…)")
            continue
        if count != expected:
            print(f"ОТКАЗ {name}: ожидалось {expected}, найдено {count}: {old[:60]!r}")
            return 1
        path.write_bytes(text.replace(old, new).encode("utf-8"))
        changed += 1
        print(f"  {name}: {old[:46]}…")
    print(f"правок: {changed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
