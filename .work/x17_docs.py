# -*- coding: utf-8 -*-
"""X17: документы — CHANGELOG, §5.4 (sample в истории), §5.5 (очистка, отбор, виды), план."""
import pathlib

# 1. CHANGELOG.
path = pathlib.Path("CHANGELOG.md")
text = path.read_text(encoding="utf-8")
old = "## [Unreleased]\n\n### Added — пробы без индекса, пути в манифесте, приём из сборки (X16)"
new = """## [Unreleased]

### Added — чистый хеш отказа, отбор проб и виды изменений (X17)

- **Хеш отказа больше не зависит от машины**: `pin.clean_text` заменяет
  абсолютный путь последним сегментом, маскирует номер ревизии (`rev-*`) и
  длинный хеш (`<хеш>`). Два корпуса в разных каталогах с одним кодом дают один
  хеш (замерено).
- **Отбор проб**: `contract_pin_sample` получил `only_changed` и `except`
  (`--only-changed`, `--except`), поэтому приём одной правки не подписывает весь
  набор; пустой отбор — отказ с причиной.
- **Виды изменений в отчёте ворот**: «по видам: длина списка 1, значение 1» —
  по тексту пути, без единого значения из ответа.
- **Принятия видны в истории**: `contract_pin_history --contract-kind sample`
  возвращает строки вида `sample` (список видов — `pin.HISTORY_KINDS`).
- `tests/test_contract_pin.py` — 208 → **224 проверки**.

### Added — пробы без индекса, пути в манифесте, приём из сборки (X16)"""
if text.count(old) != 1:
    raise SystemExit("якорь CHANGELOG не найден один раз")
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("CHANGELOG ok")

# 2. CONTRACT-PIN.
path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = path.read_text(encoding="utf-8")

# §5.4: виды истории.
old_54 = "| что | правило |\n|---|---|\n| хранится всегда | последние 20 смен **на каждый объект** |"
new_54 = ("| что | правило |\n|---|---|\n"
          "| виды записей | `op`, `tool` (смена описания) и `sample` (смена поведения); "
          "полный список — `pin.HISTORY_KINDS` |\n"
          "| хранится всегда | последние 20 смен **на каждый объект** |")
if text.count(old_54) != 1:
    raise SystemExit("таблица §5.4 не найдена один раз")
text = text.replace(old_54, new_54)

# §5.5: очистка, отбор, виды.
old_row = "| что остаётся | сами данные: значения, имена, пути, счётчики |"
new_row = ("| что остаётся | сами данные: значения, имена файлов, счётчики |\n"
           "| что вычищается в строках | абсолютный путь → последний сегмент, `rev-…` → `rev-*`, "
           "длинный хеш → `<хеш>` (`pin.clean_text`): иначе хеш различается на двух машинах "
           "при одном и том же коде |")
if text.count(old_row) != 1:
    raise SystemExit("строка «что остаётся» не найдена один раз")
text = text.replace(old_row, new_row)

old_modes = "| режимы | `take` — записать пробу, `compare` — сверить с записанной (`same` / `changed` / `no_baseline` / `not_sampled`), `accept` — принять новое поведение |"
new_modes = ("| режимы | `take` — записать пробу, `compare` — сверить с записанной (`same` / "
             "`changed` / `no_baseline` / `not_sampled`), `accept` — принять новое поведение |\n"
             "| отбор | `op` — имена, `except` — исключить, `only_changed` — только "
             "разошедшиеся при последней сверке; пустой отбор — отказ |")
if text.count(old_modes) != 1:
    raise SystemExit("строка режимов не найдена один раз")
text = text.replace(old_modes, new_modes)

old_gate = "| в манифесте | `ops_pins.json` (схема 3) хранит `samples.probes` — хеши, статусы и `paths` (места расхождения), без значений и времени; два прогона сборки дают одинаковые байты |"
new_gate = old_gate + ("\n| в отчёте ворот | имя и место, плюс сводка «по видам: значение / "
                       "длина списка / новый ключ / исчез ключ» — по тексту пути, без значений |")
if text.count(old_gate) != 1:
    raise SystemExit("строка манифеста не найдена один раз")
text = text.replace(old_gate, new_gate)
text = text.replace("| набор `test_contract_pin.py` | 208 проверок, 0 провалов |",
                    "| набор `test_contract_pin.py` | 224 проверки, 0 провалов |")
text = text.replace("Проверки: `python tests\\test_contract_pin.py` (208 проверок).",
                    "Проверки: `python tests\\test_contract_pin.py` (224 проверки).")
path.write_text(text, encoding="utf-8", newline="\n")
print("CONTRACT-PIN §5.4 и §5.5 дополнены")

# 3. План.
path = pathlib.Path("docs/plans/PLAN-PRO-ENTERPRISE-2026-11-09.md")
text = path.read_text(encoding="utf-8")
add = """
## X17. Чистый хеш отказа, отбор проб, виды изменений (10.11.2026)

Деградированная проба хранила хеш отказа целиком — вместе с путём, номером
ревизии и длинным хешем. Значит на двух машинах с одним и тем же кодом она
показывала «изменилось». Приём в CLI брал все пробы, а отчёт ворот называл имена
без вида изменения.

Сделано:

1. `pin.clean_text`: абсолютный путь → последний сегмент, `rev-…` → `rev-*`,
   длинный хеш → `<хеш>`; применяется к строкам внутри `normalise`.
2. `only_changed` и `except` в `contract_pin_sample` (CLI: `--only-changed`,
   `--except`); пустой отбор — отказ с причиной, а не пустой ответ.
3. `gate.group_paths` и сводка «по видам» в отчёте ворот; значения не печатаются.
4. История вида `sample` читается `contract_pin_history` (`pin.HISTORY_KINDS`).

Чего этап не делает: не блокирует выпуск по поведению, не хранит значения проб,
не оценивает «стало лучше».
"""
path.write_text(text.rstrip("\n") + "\n" + add, encoding="utf-8", newline="\n")
print("план дополнен")
