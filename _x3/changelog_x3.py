"""Запись об X3 в CHANGELOG (раздел Unreleased).

Раздел 0.8.0 оставлен как есть: он описывает выпущенную версию, а не текущее
состояние. Новая запись идёт в [Unreleased] — иначе «замысел не в комментариях»
читалось бы как действующее правило.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\community\CHANGELOG.md")
text = p.read_text(encoding="utf-8")
anchor = "## [Unreleased]\n\n"
block = (
    "## [Unreleased]\n\n"
    "### Added — якоря замысла в коде (этап X3, 2026-11-09)\n"
    "- **Якоря как проверяемый вход.** `src/ragraf/anchors.py` разбирает\n"
    "  `START_MODULE_CONTRACT` (`PURPOSE`, `SCOPE`, `DEPENDS`, `LINKS`, `ROLE`,\n"
    "  `MAP_MODE`), `START_CONTRACT: имя` (`INPUTS`, `OUTPUTS`, `SIDE_EFFECTS`),\n"
    "  `MODULE_MAP` и парность `START_BLOCK_*`. Списки ключей закрыты, у каждой\n"
    "  находки адрес `путь:строка`.\n"
    "- **Операция `contract_drift` получила `source`** (`manifest` по умолчанию,\n"
    "  `anchors`, `both`). При `source=manifest` поведение не меняется ни на бит;\n"
    "  в ответ добавлены разделы `declared` и `anchors`.\n"
    "- **Пять новых видов расхождения** (`DRIFT_KINDS` 6 → 11):\n"
    "  `declared_edge_missing`, `computed_edge_unexpected`, `anchor_conflict`,\n"
    "  `markup_malformed`, `map_mismatch`. Список остаётся закрытым.\n"
    "- **Манифест главнее якоря:** расхождение даёт находку с двумя адресами,\n"
    "  действует манифест. Исходники не переписываются — sha256 до и после\n"
    "  вызова совпадают.\n"
    "- Проверки: `tests/test_contracts_anchors.py` (35 свойств), прежние 44\n"
    "  свойства `tests/test_contracts.py` остаются зелёными. Документ:\n"
    "  `docs/03_implementation/CONTRACT-ANCHORS.md`.\n\n"
)
assert text.count(anchor) >= 1
text = text.replace(anchor, block, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("changelog: запись X3 добавлена")
