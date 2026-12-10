# -*- coding: utf-8 -*-
"""X15: CHANGELOG, §5.5 (условия, accept, пути, манифест), RELEASE-SOURCES, план."""
import pathlib

# 1. CHANGELOG.
path = pathlib.Path("CHANGELOG.md")
text = path.read_text(encoding="utf-8")
old = "## [Unreleased]\n\n### Added — проба поведения (X14)"
new = """## [Unreleased]

### Added — пробы в выпуске, условия и приём поведения (X15)

- **Пробы попадают в `ops_pins.json`** (`samples.probes`, схема 3) — только хеши
  и итог, без значений и времени; ворота с `--previous` печатают «поведение с
  выпуска X: изменилось у N (имена)».
- **Список проб объявляет метод, аргументы и условие**: `catalog`, `freshness`,
  `index_status`, `route` (единственная с аргументами), `usage`. Имя метода
  берётся из объявления — для `usage` это `usage_summary`, и прежнее `op_usage`
  давало `not_sampled` незаметно.
- **`needs`** (`config` / `index` / `journal`): не готово — `not_sampled` с
  названным условием, а не пустое совпадение.
- **Разница называется путями** (`corpora[1]`, `totals.changed`, `b (появилось)`),
  а не словом «изменилось».
- **`mode=accept`** — принять новое поведение: требует `--approved-by` и пишет
  строку `pin_history` вида `sample` с прежним хешем, поэтому «изменилось»
  нельзя погасить молча.
- `tests/test_contract_pin.py` — 173 → **192 проверки**.

### Added — проба поведения (X14)"""
if text.count(old) != 1:
    raise SystemExit("якорь CHANGELOG не найден один раз")
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("CHANGELOG ok")

# 2. CONTRACT-PIN §5.5 — дописать условия, пути, приём, манифест.
path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = path.read_text(encoding="utf-8")
old = """| что | как |
|---|---|
| что пробуется | операции из `pin.PROBES` (короткий список: `catalog`, `freshness`, `usage`, `index_status`) |"""
new = """| что | как |
|---|---|
| что пробуется | пробы из `pin.PROBES`: `catalog`, `freshness`, `index_status`, `route` (единственная с аргументами), `usage` |
| чем вызывается | `method` из объявления пробы: у `usage` это `usage_summary`, а не `op_usage` — собирательное имя там не существует (замер X15) |
| условие применимости | `needs`: `config` (выбран корпус), `index` (есть ревизия), `journal` (журнал открыт); не готово — `not_sampled` с названным условием |"""
if text.count(old) != 1:
    raise SystemExit("якорь таблицы §5.5 не найден один раз")
text = text.replace(old, new)

old_modes = """| режимы | `take` — записать пробу, `compare` — сверить с записанной (`same` / `changed` / `no_baseline` / `not_sampled`) |"""
new_modes = """| режимы | `take` — записать пробу, `compare` — сверить с записанной (`same` / `changed` / `no_baseline` / `not_sampled`), `accept` — принять новое поведение |
| приём | `accept` требует `--approved-by` и пишет `pin_history` вида `sample`: кто, когда, каким было поведение (`previous_hash`) и зачем (`note`) |
| разница | при `changed` называются пути: `corpora[1]`, `totals.changed`, `b (появилось)` — а не слово «изменилось» |
| в манифесте | `ops_pins.json` (схема 3) хранит `samples.probes` — хеши и статусы, без значений и времени; ворота с `--previous` сравнивают два выпуска |"""
if text.count(old_modes) != 1:
    raise SystemExit("якорь режимов §5.5 не найден один раз")
text = text.replace(old_modes, new_modes)
text = text.replace("| набор `test_contract_pin.py` | 173 проверки, 0 провалов |",
                    "| набор `test_contract_pin.py` | 192 проверки, 0 провалов |")
text = text.replace("Проверки: `python tests\\test_contract_pin.py` (173 проверки).",
                    "Проверки: `python tests\\test_contract_pin.py` (192 проверки).")
path.write_text(text, encoding="utf-8", newline="\n")
print("CONTRACT-PIN §5.5 дополнен")

# 3. План: блок X15.
path = pathlib.Path("docs/plans/PLAN-PRO-ENTERPRISE-2026-11-09.md")
text = path.read_text(encoding="utf-8")
add = """
## X15. Пробы в выпуске, условия и приём поведения (10.11.2026)

Проба существовала, но жила отдельно от выпуска, список проб был собран на глаз,
а «изменилось» можно было погасить, просто взяв новую пробу.

Сделано:

1. `ops_pins.json` (схема 3) несёт `samples.probes`: хеши и статусы проб; ворота
   с `--previous` печатают «поведение с выпуска X: изменилось у N (имена)».
2. `pin.PROBES` объявляет метод фасада, аргументы и условие (`needs`): имя метода
   берётся из объявления, потому что `op_usage` не существует (`usage` в CLI идёт
   в `usage_summary`), и проба молча попадала в `not_sampled`.
3. `needs` проверяется делом (`_probe_ready`): не готово — `not_sampled` с
   названным условием.
4. Разница проб называется путями (`diff_paths`), а не словом «изменилось».
5. `mode=accept` требует имени человека и пишет `pin_history` вида `sample` с
   прежним хешем: смена поведения не может пройти молча.

Чего этап не делает: не блокирует выпуск по поведению, не сравнивает значения во
времени, не пробует операции, требующие дорогого вызова.
"""
path.write_text(text.rstrip("\n") + "\n" + add, encoding="utf-8", newline="\n")
print("план дополнен")

# 4. Состав поставки.
path = pathlib.Path("docs/03_implementation/RELEASE-SOURCES.md")
if path.is_file():
    text = path.read_text(encoding="utf-8")
    if "samples.probes" not in text:
        text = text.rstrip("\n") + ("\n\n**X15.** `ops_pins.json` (схема 3) содержит третий блок — "
                                    "`samples.probes`: по операции хеши проб (`args`, `value`, "
                                    "`status`) и итог сверки (`pin_state`, `changed`, `total`). "
                                    "Значения ответов и время в файл не попадают: иначе два прогона "
                                    "на неизменном дереве давали бы разные байты.\n")
        path.write_text(text, encoding="utf-8", newline="\n")
        print("RELEASE-SOURCES дополнен")
    else:
        print("RELEASE-SOURCES уже упоминает пробы")
else:
    print("RELEASE-SOURCES нет в дереве")
