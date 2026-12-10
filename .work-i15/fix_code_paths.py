"""Код и тесты под одну поставку: пути манифеста и документа уровня Pro.

Снимать ссылки нельзя — их читают прогоны. Что меняется:
  * `tests/test_shared_index.py` грузил `manifest-pro.toml` (файла больше нет) →
    `manifest-enterprise.toml`;
  * `tools/check_bom_crlf.py` осматривал `pro/README.md` → `enterprise/PRO-TIER.md`;
  * комментарии и сообщения, называвшие `pro/PRO-DELIVERY.md` и
    `manifest-pro.toml`, указывают на новые файлы;
  * `tools/release/manifest.toml` объяснял возврат закрытого модуля через
    `manifest-pro.toml` — теперь это `manifest-enterprise.toml`;
  * инвентарь: две ссылки в комментариях.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

# Точечные замены: (файл, что, на что). Каждая обязана встретиться.
PAIRS = [
    # 1. тест общего индекса
    ("tests/test_shared_index.py",
     'REPO / "tools/release/manifest-pro.toml"',
     'REPO / "tools/release/manifest-enterprise.toml"'),
    # 2. список файлов штатной очистки
    ("tools/check_bom_crlf.py", '    "pro/README.md",', '    "enterprise/PRO-TIER.md",'),
    # 3. список файлов штатной очистки: документы поставки Enterprise уже в списке?
    ("tools/check_bom_crlf.py", '    "enterprise/inventory.toml",',
     '    "enterprise/inventory.toml",\n    "enterprise/ENTERPRISE-DELIVERY.md",\n    "enterprise/README.md",'),
    # 4. комментарии и сообщения в коде
    ("src/ragraf/shared_index.py", "`pro_only` в `manifest-pro.toml`), а операции фасада",
     "`pro_only` в `manifest-enterprise.toml`), а операции фасада"),
    ("src/ragraf/facade.py", "Дефект назван в `pro/PRO-DELIVERY.md` §5 и закрыт здесь: отказ",
     "Дефект назван в `enterprise/PRO-TIER.md` §5 и закрыт здесь: отказ"),
    ("tests/test_editions.py", "Дефект назван в `pro/PRO-DELIVERY.md` §5: импорт платного модуля",
     "Дефект назван в `enterprise/PRO-TIER.md` §5: импорт платного модуля"),
    ("tests/test_editions.py", "154, а pro/PRO-DELIVERY.md дублировал строку `shared-index`. Класс тот же,",
     "154, а документ уровня Pro дублировал строку `shared-index`. Класс тот же,"),
    ("tests/test_editions.py", 'f"pro/PRO-DELIVERY.md называет {pro_count} возможностей Pro"',
     'f"enterprise/PRO-TIER.md называет {pro_count} возможностей Pro"'),
    ("tests/test_editions.py", '"в pro/PRO-DELIVERY.md ровно одна строка shared-index"',
     '"в enterprise/PRO-TIER.md ровно одна строка shared-index"'),
    # 5. манифест Community: объяснение возврата закрытого модуля
    ("tools/release/manifest.toml",
     "# Возврат в Pro объявлен в `tools/release/manifest-pro.toml` полем `pro_only` —",
     "# Возврат в закрытую поставку объявлен в `tools/release/manifest-enterprise.toml`\n# полем `pro_only` —"),
    ("tools/release/manifest.toml",
     'why = "закрытый модуль Pro: общий индекс команды. В Pro возвращается объявлением pro_only в manifest-pro.toml"',
     'why = "закрытый модуль закрытой поставки: общий индекс команды. Возвращается объявлением pro_only в manifest-enterprise.toml"'),
    # 6. инвентарь: комментарии
    ("enterprise/inventory.toml", "и `tools/release/manifest-pro.toml` (`pro_only`), а",
     "и `tools/release/manifest-enterprise.toml` (`pro_only`), а"),
    ("enterprise/inventory.toml", "# принадлежат изданию Pro и описаны в `pro/inventory.toml`.",
     "# принадлежат уровню Pro и описаны здесь же, блоком ниже."),
]


def main() -> int:
    changed = 0
    for name, old, new in PAIRS:
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ {name}: фрагмент встречается {count} раз: {old[:60]!r}")
            return 1
        path.write_bytes(text.replace(old, new).encode("utf-8"))
        changed += 1
        print(f"  {name}: {old[:48]}…")
    print(f"правок: {changed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
