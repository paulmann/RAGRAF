# -*- coding: utf-8 -*-
"""CHANGELOG, карта поставки и план: блок X11."""
import pathlib

# 1) CHANGELOG: новый раздел в [Unreleased].
path = pathlib.Path("CHANGELOG.md")
text = path.read_text(encoding="utf-8")
old = "## [Unreleased]\n\n### Added — контракт инструментов MCP и сводка изменений (X10)"
new = """## [Unreleased]

### Added — история пинов и совместимость по версии (X11)

- **`pin_history`** — история смен набора (`op`, `kind`, `hash`, `approved_at`,
  `approved_by`, `note`, `previous_hash`); строка пишется только при смене хеша,
  повторное подтверждение журнал не растит.
- **`contract_pin_status`** отдаёт `history`, `changed_at` и
  `changed_age_seconds`: «принято давно, менялось вчера» отделено от «принято
  вчера, с тех пор не менялось».
- **Ворота выпуска получили `--previous`** (`gate_release.check_contract_diff`):
  сводка с прошлым выпуском, и решение по версии — ломающее разрешено только
  при смене мажорной версии, иначе публикация останавливается с именами
  объектов и причиной; без `--previous` — предупреждение, а не отказ.
- `tests/test_contract_pin.py` — 106 → **118 проверок**.

### Added — контракт инструментов MCP и сводка изменений (X10)"""
count = text.count(old)
print("CHANGELOG:", count)
if count != 1:
    raise SystemExit("правка остановлена: якорь CHANGELOG не найден один раз")
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")

# 2) Карта поставки: число проверок.
for rel, expected in (("docs/03_implementation/DELIVERY-MAP.md", 1),
                      ("tools/check_line_refs.py", 3)):
    path = pathlib.Path(rel)
    text = path.read_text(encoding="utf-8")
    old = "`tests/test_contract_pin.py` (106 проверок)"
    new = "`tests/test_contract_pin.py` (118 проверок)"
    count = text.count(old)
    print(rel, count)
    if count != expected:
        raise SystemExit(f"{rel}: ожидалось {expected}")
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")

# 3) План: блок X11.
path = pathlib.Path("docs/plans/PLAN-PRO-ENTERPRISE-2026-11-09.md")
text = path.read_text(encoding="utf-8")
add = """
## X11. История пинов и совместимость по версии (10.11.2026)

Пин отвечал на вопрос «что принято сейчас». История смен и связь с версией
выпуска оставались за кадром.

Сделано:

1. `pin_history`: каждая смена хеша — отдельная строка с автором, отметкой и
   `previous_hash`; повтор без изменений журнал не растит.
2. `contract_pin_status` называет последнюю смену и её возраст отдельно от
   возраста самого пина.
3. Ворота выпуска с `--previous` вызывают `contract_diff` против прошлого
   манифеста: `breaking` разрешён только при смене мажорной версии, иначе отказ
   с именами объектов и причиной; без `--previous` — предупреждение.

Чего этап не делает: версию не правит и правки не откатывает, пин автоматически
не подтверждает, поведение не сравнивает.
"""
path.write_text(text.rstrip("\n") + "\n" + add, encoding="utf-8", newline="\n")
print("план дополнен")
