# -*- coding: utf-8 -*-
"""X13: CHANGELOG, CONTRACT-PIN §5.4, EDITIONS-PRO, DELIVERY-MAP, две справки."""
import pathlib

# 1. CHANGELOG.
path = pathlib.Path("CHANGELOG.md")
text = path.read_text(encoding="utf-8")
old = "## [Unreleased]\n\n### Added — выпуск одной командой и разрешённые поломки (X12)"
new = """## [Unreleased]

### Added — журнал смен как операция (X13)

- **Операция `contract_pin_history`** (CLI `query contract_pin_history`, инструмент
  `ragraf_contract_pin_history`): каждая смена описания отдельной строкой —
  имя, вид контракта, автор, отметка, возраст, `previous_hash`; фильтры по виду
  (`op`/`tool`/`all`) и по имени, предел; у последней смены есть адрес в журнале
  (`pin_history#id`). Пустая история названа отдельным состоянием.
- **Срок хранения истории** — 20 последних смен на объект и все за 180 дней;
  чистка выполняется при подтверждении и называет, сколько строк убрала;
  строки, на которые ссылается журнал событий, не удаляются.
- **Сводка «кто менял»** — счётчик смен по авторам и объектам с прямым указанием,
  что это не оценка качества.
- **Ворота выпуска печатают смены с прошлого выпуска** и их авторов.
- Поверхность: **78 операций**, **85 инструментов** (отпечаток `3ea30d784b87`).
- `tests/test_contract_pin.py` — 132 → **154 проверки**.

### Added — выпуск одной командой и разрешённые поломки (X12)"""
if text.count(old) != 1:
    raise SystemExit("якорь CHANGELOG не найден один раз")
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("CHANGELOG ok")

# 2. CONTRACT-PIN: §5.4 перед §5.3.
path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = path.read_text(encoding="utf-8")
section = """## 5.4 Журнал смен: чтение и срок хранения (X13)

`pin_history` пишется при подтверждении, но до этого этапа читалась только через
`contract_pin_status` — тот называет одну последнюю смену.

```text
python tools/ragraf.py -p config/ragraf.yaml query contract_pin_history \\
    --contract-kind all --limit 20
```

Ответ: `changes` (строки смены от новых к старым), `summary` (счётчик по авторам
и объектам), `filter`, `retention` (правило хранения словами), `latest_citation`
(адрес `pin_history#id` у последней смены). Пустая история — `found: false` и
прямая строка «история смен пуста»: «не было смен» и «история не ведётся» не
должны выглядеть одинаково.

| что | правило |
|---|---|
| хранится всегда | последние 20 смен **на каждый объект** |
| хранится всегда | всё, что было за последние 180 дней |
| не удаляется никогда | строка, чьё `(op, hash)` встречается в `pin_event.pinned` — это доказательство того, что пин был именно такой |
| когда чистка | при подтверждении (`approve`), а не таймером: результат виден там же, где появились строки |
| отчёт чистки | `removed`, `kept`, `protected` — сколько убрано, сколько осталось, сколько прикрыла защита |

Сводка «кто менял» — счётчик смен, а не качество работы: одна смена может быть
крупной правкой, другая подъёмом версии. Это сказано в самом ответе (`summary.note`),
чтобы цифру не приняли за оценку человека.

## 5.3 Выпуск одной командой (X12)"""
if "## 5.4 Журнал смен" in text:
    raise SystemExit("раздел 5.4 уже есть")
if text.count("## 5.3 Выпуск одной командой (X12)") != 1:
    raise SystemExit("якорь 5.3 не найден один раз")
text = text.replace("## 5.3 Выпуск одной командой (X12)", section)
text = text.replace("| набор `test_contract_pin.py` | 132 проверки, 0 провалов |",
                    "| набор `test_contract_pin.py` | 154 проверки, 0 провалов |")
text = text.replace("Проверки: `python tests\\test_contract_pin.py` (132 проверки).",
                    "Проверки: `python tests\\test_contract_pin.py` (154 проверки).")
path.write_text(text, encoding="utf-8", newline="\n")
print("CONTRACT-PIN ok")

# 3. EDITIONS-PRO и DELIVERY-MAP: имена, число проверок, новые числа поверхности.
path = pathlib.Path("docs/03_implementation/EDITIONS-PRO.md")
text = path.read_text(encoding="utf-8")
old = "`ragraf_contract_pin_status`, `ragraf_contract_pin_approve`, `ragraf_contract_diff`"
new = ("`ragraf_contract_pin_status`, `ragraf_contract_pin_approve`, "
       "`ragraf_contract_pin_history`, `ragraf_contract_diff`")
print("EDITIONS имена:", text.count(old))
if text.count(old) != 1:
    raise SystemExit("якорь EDITIONS-PRO не найден один раз")
text = text.replace(old, new)
text = text.replace("`src/ragraf/contract_diff.py`: пиннинг двух контрактов",
                    "`src/ragraf/contract_diff.py`: пиннинг двух контрактов")
text = text.replace("проверка `tests/test_contract_pin.py` (132 проверки)",
                    "проверка `tests/test_contract_pin.py` (154 проверки)")
path.write_text(text, encoding="utf-8", newline="\n")

path = pathlib.Path("docs/03_implementation/DELIVERY-MAP.md")
text = path.read_text(encoding="utf-8")
old = "| `contract_pin_status`, `contract_pin_approve`, `contract_diff` |"
new = "| `contract_pin_status`, `contract_pin_approve`, `contract_pin_history`, `contract_diff` |"
print("DELIVERY имена:", text.count(old))
if text.count(old) != 1:
    raise SystemExit("якорь DELIVERY-MAP не найден один раз")
text = text.replace(old, new)
text = text.replace("`tests/test_contract_pin.py` (132 проверки)",
                    "`tests/test_contract_pin.py` (154 проверки)")
path.write_text(text, encoding="utf-8", newline="\n")
print("DELIVERY ok")

# 4. Две справки с числами поверхности.
for name in ("docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md",
             "docs/03_implementation/AUTOCLAW_INTEGRATION.md"):
    path = pathlib.Path(name)
    text = path.read_text(encoding="utf-8")
    pairs = [("83 инструмента MCP, 76 операций фасада", "85 инструментов MCP, 78 операций фасада"),
             ("83 инструмента** , фасад —", None),
             ("83 инструмента", "85 инструментов"), ("76 операций", "78 операций")]
    for old, new in pairs:
        if new is None:
            continue
        if old in text:
            print(name, repr(old), "→", repr(new), text.count(old))
            text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")
print("справки ok")
