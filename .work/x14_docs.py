# -*- coding: utf-8 -*-
"""X14: документы этапа — CHANGELOG, CONTRACT-PIN §5.5 и §6, EDITIONS, DELIVERY, план."""
import pathlib

# 1. CHANGELOG.
path = pathlib.Path("CHANGELOG.md")
text = path.read_text(encoding="utf-8")
old = "## [Unreleased]\n\n### Added — журнал смен как операция (X13)"
new = """## [Unreleased]

### Added — проба поведения (X14)

- **Операция `contract_pin_sample`** (CLI `query contract_pin_sample`, инструмент
  `ragraf_contract_pin_sample`): вызывает операцию на фиксированном наборе
  аргументов и хеширует ответ без изменчивых полей (ревизия, свежесть,
  длительности, номера сеансов). `mode=take` записывает пробу, `mode=compare`
  сверяет с записанной и называет расхождения.
- **Закрыт названный слепой участок**: правка, не меняющая форму (имя, параметры,
  ключи ответа), больше не проходит молча — проба её видит, пин по-прежнему
  остаётся `agreed` (это разные вопросы, и они названы по отдельности).
- **`not_sampled` вместо пустого совпадения**: вызов, который нельзя сделать
  (нет индекса), назван причиной; «не пробовалось» не считается «совпало».
- **Ворота печатают состояние проб**: расхождение поведения — предупреждение,
  а не отказ; сами пробы ворота не запускают.
- Таблица `pin_sample` в `control.sqlite`; поверхность — **79 операций**,
  **86 инструментов** (отпечаток `5193a7925966`).
- `tests/test_contract_pin.py` — 154 → **173 проверки**.

### Added — журнал смен как операция (X13)"""
if text.count(old) != 1:
    raise SystemExit("якорь CHANGELOG не найден один раз")
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("CHANGELOG ok")

# 2. CONTRACT-PIN: новый §5.5 перед §5.4 и переписанный §6.
path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = path.read_text(encoding="utf-8")
section = """## 5.5 Проба поведения (X14)

Пин видит ФОРМУ: имя, параметры с умолчаниями, ключи ответа. Правка, которая
форму не меняет — сдвинутая граница в теле, другой порядок, убранная ветка —
для него невидима. Проба закрывает ровно этот участок:

```text
python tools/ragraf.py -p config/ragraf.yaml query contract_pin_sample --sample-mode take
python tools/ragraf.py -p config/ragraf.yaml query contract_pin_sample --sample-mode compare
```

| что | как |
|---|---|
| что пробуется | операции из `pin.PROBES` (короткий список: `catalog`, `freshness`, `usage`, `index_status`) |
| чем | живой фасад (`_sample_call`), в проверках — подставной вызов той же формы |
| что хешируется | ответ после `pin.normalise`: вырезаны `index_rev`, `freshness`, `drift`, `capability`, `edition*`, `provenance`, `limits`, `stale_warnings`, `next_action`, отметки времени, длительности, номера сеансов |
| что остаётся | сами данные: значения, имена, пути, счётчики |
| режимы | `take` — записать пробу, `compare` — сверить с записанной (`same` / `changed` / `no_baseline` / `not_sampled`) |
| где хранится | `pin_sample` в `control.sqlite`: одна строка на пару (операция, аргументы), истории нет |
| чего не делает | не блокирует выпуск: ворота печатают расхождение как предупреждение |

Пустая проба совпадением не считается: `no_baseline` — «сравнивать не с чем»,
`not_sampled` — «вызов не удался, причина названа». Обе строки видны в ответе,
и обе не дают зелёного вердикта.

## 5.4 Журнал смен: чтение и срок хранения (X13)"""
if "## 5.5 Проба поведения (X14)" in text:
    raise SystemExit("раздел 5.5 уже есть")
if text.count("## 5.4 Журнал смен: чтение и срок хранения (X13)") != 1:
    raise SystemExit("якорь 5.4 не найден один раз")
text = text.replace("## 5.4 Журнал смен: чтение и срок хранения (X13)", section)
path.write_text(text, encoding="utf-8", newline="\n")
print("CONTRACT-PIN: §5.5 добавлен")
