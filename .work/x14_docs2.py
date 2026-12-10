# -*- coding: utf-8 -*-
"""X14: §6 «Чего пин НЕ видит» — поведение больше не слепое, граница названа точнее."""
import pathlib

path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = path.read_text(encoding="utf-8")
old = """- **Поведение.** Хеш описывает объявление, а не то, что операция делает. Ответ
  может измениться при том же объявлении — это не ловится и не обещается."""
new = """- **Поведение — теперь частично.** Пин по-прежнему описывает объявление, а не
  то, что операция делает; за это отвечает проба (§5.5). Но проба берётся на
  КОРОТКОМ списке операций и фиксированных аргументах: изменение поведения на
  других аргументах, на другом корпусе или в ветке, которая требует индекса,
  остаётся невидимым. `not_sampled` — честное «не пробовалось», а не «совпало»."""
if text.count(old) != 1:
    raise SystemExit("якорь §6 не найден один раз")
text = text.replace(old, new)
text = text.replace("| набор `test_contract_pin.py` | 154 проверки, 0 провалов |",
                    "| набор `test_contract_pin.py` | 173 проверки, 0 провалов |")
text = text.replace("Проверки: `python tests\\test_contract_pin.py` (154 проверки).",
                    "Проверки: `python tests\\test_contract_pin.py` (173 проверки).")
path.write_text(text, encoding="utf-8", newline="\n")
print("§6 переписан")

# EDITIONS-PRO и DELIVERY-MAP: имена и число проверок.
path = pathlib.Path("docs/03_implementation/EDITIONS-PRO.md")
text = path.read_text(encoding="utf-8")
old = ("`ragraf_contract_pin_status`, `ragraf_contract_pin_approve`, "
       "`ragraf_contract_pin_history`, `ragraf_contract_diff`")
new = ("`ragraf_contract_pin_status`, `ragraf_contract_pin_approve`, "
       "`ragraf_contract_pin_history`, `ragraf_contract_pin_sample`, "
       "`ragraf_contract_diff`")
if text.count(old) != 1:
    raise SystemExit(f"якорь EDITIONS не найден один раз ({text.count(old)})")
text = text.replace(old, new)
text = text.replace("проверка `tests/test_contract_pin.py` (154 проверки)",
                    "проверка `tests/test_contract_pin.py` (173 проверки)")
text = text.replace("сводка изменений между выпусками — `contract_diff`;",
                    "сводка изменений между выпусками — `contract_diff`, проба "
                    "поведения (ответ вызывается и сравнивается без изменчивых "
                    "полей) — `contract_pin_sample`;")
path.write_text(text, encoding="utf-8", newline="\n")
print("EDITIONS ok")

path = pathlib.Path("docs/03_implementation/DELIVERY-MAP.md")
text = path.read_text(encoding="utf-8")
old = "| `contract_pin_status`, `contract_pin_approve`, `contract_pin_history`, `contract_diff` |"
new = ("| `contract_pin_status`, `contract_pin_approve`, `contract_pin_history`, "
       "`contract_pin_sample`, `contract_diff` |")
if text.count(old) != 1:
    raise SystemExit("якорь DELIVERY не найден один раз")
text = text.replace(old, new)
text = text.replace("`tests/test_contract_pin.py` (154 проверки)",
                    "`tests/test_contract_pin.py` (173 проверки)")
path.write_text(text, encoding="utf-8", newline="\n")
print("DELIVERY ok")

# План: блок X14.
path = pathlib.Path("docs/plans/PLAN-PRO-ENTERPRISE-2026-11-09.md")
text = path.read_text(encoding="utf-8")
add = """
## X14. Проба поведения: что пин не видит (10.11.2026)

Пин видит форму. Правка тела — сдвинутая граница, другой порядок, убранная
ветка — проходила молча; это было названо в §6 документа и ничем не проверялось.

Сделано:

1. `pin.sample/take/compare/sample_state`: проба вызывает операцию на
   фиксированных аргументах и хеширует ответ без изменчивых полей; изменчивые
   читаются при вызове, поэтому свойство проверяется подсадкой.
2. `pin.normalise`: вырезаются ревизия, свежесть, длительности, номера сеансов,
   пределы и служебные пометки; данные, имена и пути остаются.
3. Операция `contract_pin_sample` (CLI и MCP), режимы `take` и `compare`;
   `not_sampled` — с причиной, `no_baseline` — «сравнивать не с чем».
4. Таблица `pin_sample`; ворота печатают итог последней сверки как
   предупреждение и проб не запускают.
5. §6 документа переписан: что теперь видно, а что остаётся слепым.

Чего этап не делает: не блокирует выпуск по поведению, не пробует операции,
требующие индекса, не сравнивает значения во времени (только «изменилось или
нет»).
"""
path.write_text(text.rstrip("\n") + "\n" + add, encoding="utf-8", newline="\n")
print("план дополнен")
