"""Выпуск 0.3.1: версия в двух местах и раздел в CHANGELOG.

Почему выпуск, а не тихая публикация. Дерево ушло вперёд против 0.3.0: появились
И15/И16, поставка сведена к одной, поправлены числа. Публиковать это под прежним
номером значит отдать разным покупателям разные байты под одним именем — ровно
тот класс, который проект ловит проверками.

Версия объявлена один раз (`src/ragraf/__init__.py`); `pyproject.toml` читает её
атрибутом; `community/CITATION.cff` повторяет значение, потому что формат CFF
требует поля, и это сверяет проверка лицензионных метаданных.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
ENTRY = """## [0.3.1] — 2026-10-26

### Changed — одна закрытая поставка вместо двух
- Решение владельца: переход с Pro на Enterprise не требует установки. Поставка
  одна — Enterprise; Pro остаётся **уровнем лицензии** внутри неё. Активация
  лицензии открывает написанные возможности, ничего не устанавливая.
- Манифест один: `tools/release/manifest-enterprise.toml` наследует Community
  (`inherit_chain = 1`), объявляет закрытые модули и папку `enterprise/`.
  `tools/release/manifest-pro.toml` и папка `pro/` сняты по §8.23 и лежат в
  `archive/20261026-195355-i15-single-delivery` с sha256 каждого файла.
- Инвентарь прав один (`enterprise/inventory.toml`): девять возможностей, у
  каждой поле `edition` — уровень лицензии, а не отдельный пакет.
- `enterprise/PRO-TIER.md` — документ уровня Pro (бывший `pro/PRO-DELIVERY.md`).

### Fixed — числа и адреса, разошедшиеся с фактом
- README называл размеры индекса прошлой ревизии и числа реестра от 25.10.
  Теперь числа индекса сверяются с активной записью ревизии, а реестр — с
  `catalog/catalog.json` (число корпусов, проиндексированных и дата обновления).
- `EDITIONS-PRO.md` держал `shared-index` в статусе `declared` («ничего в сборке»)
  при `shipped` в базовой линии и называл 10 и 6 возможностей при фактических 11
  и 7; раздел проверок называл 73 и 83 свойства при 95 и 154.
- `AGENTS.md` занимал 64 711 Б при бюджете 65 536 (запас 825 вместо ≥ 2 000):
  три места, дублировавшие другие файлы, сжаты; бюджет не поднимался.
- Проверка адресов документов: ссылка `AGENTS.md → pyproject.toml:64` объявлена
  парой «утверждение → объект» вместо непроверенной.

## [0.3.0] — 2026-10-25"""


def main() -> int:
    init = ROOT / "src/ragraf/__init__.py"
    text = init.read_text(encoding="utf-8")
    old = '__version__ = "0.3.0"'
    if text.count(old) != 1:
        print(f"ОТКАЗ __init__.py: версия встречается {text.count(old)} раз")
        return 1
    init.write_bytes(text.replace(old, '__version__ = "0.3.1"').encode("utf-8"))

    citation = ROOT / "community/CITATION.cff"
    ctext = citation.read_text(encoding="utf-8")
    for old, new in (('version: "0.3.0"', 'version: "0.3.1"'),
                     ('date-released: "2026-10-25"', 'date-released: "2026-10-26"')):
        if ctext.count(old) != 1:
            print(f"ОТКАЗ CITATION.cff: {old} встречается {ctext.count(old)} раз")
            return 1
        ctext = ctext.replace(old, new)
    citation.write_bytes(ctext.encode("utf-8"))

    changelog = ROOT / "community/CHANGELOG.md"
    cl = changelog.read_text(encoding="utf-8")
    anchor = "## [0.3.0] — 2026-10-25"
    if cl.count(anchor) != 1:
        print(f"ОТКАЗ CHANGELOG: якорь выпуска встречается {cl.count(anchor)} раз")
        return 1
    changelog.write_bytes(cl.replace(anchor, ENTRY).encode("utf-8"))

    print("  версия 0.3.1: __init__.py, community/CITATION.cff, community/CHANGELOG.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
