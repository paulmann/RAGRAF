# -*- coding: utf-8 -*-
"""X16: документы этапа — CHANGELOG, §5.5, RELEASE-SOURCES, план."""
import pathlib

# 1. CHANGELOG.
path = pathlib.Path("CHANGELOG.md")
text = path.read_text(encoding="utf-8")
old = "## [Unreleased]\n\n### Added — пробы в выпуске, условия и приём поведения (X15)"
new = """## [Unreleased]

### Added — пробы без индекса, пути в манифесте, приём из сборки (X16)

- **Деградированная проба** (`sampled_degraded`): когда условие не выполнено,
  вызов всё равно делается, и хешируется **ответ-отказ**. «Нет индекса» больше
  не белое пятно: видно, что именно операция отвечает. `not_sampled` остаётся
  только там, где вызов невозможен (нет вызывающего, вызов бросил исключение).
- **Пути в манифесте**: `samples.probes.<операция>.paths` — короткий список мест
  расхождения без значений; детерминирован, два прогона сборки дают одинаковые
  байты (замерено).
- **Ворота называют место**: `поведение с выпуска 0.10.0: изменилось у 1
  (catalog: corpora (длина 1 → 2))` — без вывода значений.
- **`build_release.py --accept-samples --approved-by "<кто>"`**: принять снятые
  пробы как поведение выпуска; без имени — код 2 и причина. Строка истории
  `sample` хранит автора, пометку и прежний хеш.
- `tests/test_contract_pin.py` — 192 → **208 проверок**.

### Added — пробы в выпуске, условия и приём поведения (X15)"""
if text.count(old) != 1:
    raise SystemExit("якорь CHANGELOG не найден один раз")
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("CHANGELOG ok")

# 2. CONTRACT-PIN §5.5.
path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = path.read_text(encoding="utf-8")
old_row = "| условие применимости | `needs`: `config` (выбран корпус), `index` (есть ревизия), `journal` (журнал открыт); не готово — `not_sampled` с названным условием |"
new_row = "| условие применимости | `needs`: `config` (выбран корпус), `index` (есть ревизия), `journal` (журнал открыт); не готово — вызов всё равно делается и записывается как `sampled_degraded` с хешем **ответа-отказа** |"
if text.count(old_row) != 1:
    raise SystemExit("строка условий не найдена один раз")
text = text.replace(old_row, new_row)

old_tail = "| в манифесте | `ops_pins.json` (схема 3) хранит `samples.probes` — хеши и статусы, без значений и времени; ворота с `--previous` сравнивают два выпуска |"
new_tail = """| в манифесте | `ops_pins.json` (схема 3) хранит `samples.probes` — хеши, статусы и `paths` (места расхождения), без значений и времени; два прогона сборки дают одинаковые байты |
| приём в сборке | `build_release.py --accept-samples --approved-by "<кто>" --sample-note "<почему>"`: принимает уже снятые пробы, пишет историю вида `sample`; без имени — код 2 |
| когда `not_sampled` | только если вызов невозможен: не передан фасад или вызов бросил исключение; ответ-отказ — это `sampled_degraded`, а не пустота |"""
if text.count(old_tail) != 1:
    raise SystemExit("строка манифеста не найдена один раз")
text = text.replace(old_tail, new_tail)
text = text.replace("| набор `test_contract_pin.py` | 192 проверки, 0 провалов |",
                    "| набор `test_contract_pin.py` | 208 проверок, 0 провалов |")
text = text.replace("Проверки: `python tests\\test_contract_pin.py` (192 проверки).",
                    "Проверки: `python tests\\test_contract_pin.py` (208 проверок).")
path.write_text(text, encoding="utf-8", newline="\n")
print("CONTRACT-PIN §5.5 дополнен")

# 3. Состав поставки.
path = pathlib.Path("docs/03_implementation/RELEASE-SOURCES.md")
text = path.read_text(encoding="utf-8")
if "paths" not in text.split("**X15.**")[-1]:
    text = text.rstrip("\n") + ("\n\n**X16.** В `samples.probes.<операция>` добавлено поле `paths` — "
                                "короткий список мест расхождения (`corpora (длина 1 → 2)`), без "
                                "значений. Пути берутся из последней сверки, поэтому два прогона "
                                "сборки на неизменном дереве дают одинаковые байты файла. Сам приём "
                                "проб — шаг сборки `--accept-samples --approved-by`, а не побочный "
                                "эффект: без имени он не выполняется.\n")
    path.write_text(text, encoding="utf-8", newline="\n")
    print("RELEASE-SOURCES дополнен")
else:
    print("RELEASE-SOURCES уже упоминает пути")

# 4. План.
path = pathlib.Path("docs/plans/PLAN-PRO-ENTERPRISE-2026-11-09.md")
text = path.read_text(encoding="utf-8")
add = """
## X16. Пробы без индекса, пути в манифесте, приём из сборки (10.11.2026)

Половина проб на корпусе без индекса давала `not_sampled` — то есть про
поведение этих операций не было известно ничего. Место расхождения между
выпусками не называлось, а приём нового поведения жил только в интерактивном
режиме.

Сделано:

1. `sampled_degraded`: при невыполненном условии вызов делается, хешируется
   ответ-отказ; `not_sampled` остаётся только для невозможного вызова.
2. `paths` в манифесте и в отчёте ворот: `catalog: corpora (длина 1 → 2)`, без
   значений; детерминизм файла проверен двумя прогонами.
3. `build_release.py --accept-samples --approved-by`: приём уже снятых проб с
   записью истории вида `sample`; без имени — отказ.
4. Отчёт не печатает значения проб: только пути и длину.

Чего этап не делает: не блокирует выпуск по поведению, не хранит историю
значений, не сравнивает «стало лучше или хуже».
"""
path.write_text(text.rstrip("\n") + "\n" + add, encoding="utf-8", newline="\n")
print("план дополнен")
