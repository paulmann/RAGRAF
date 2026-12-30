# Устаревшее одобрение инструмента MCP: что расширилось в схеме (stale-tool-authority-mcp)

Карточка 14j `stale-tool-authority-mcp` (6/10, Pro `contract-pin`,
30.12.2026). Идея: MCP-хосты запоминают одобрение инструмента по имени;
сервер может расширить схему входа, сохранив имя, — и одобрение начинает
покрывать интерфейс, которого пользователь не видел. Пин уже ловил «хеш
другой», но не говорил, ЧТО расширилось.

## Что сделано

`src/ragraf/pin.py`:

- **Форма пина.** `approve` сохраняет каноническую форму подтверждённого
  описания в `op_pin.form_json` (колонка в `PIN_DDL`; старые журналы получают
  её догоняющей миграцией в `ensure_schema`, `_PIN_SCHEMA_VERSION` 1 → 2).
  Хеши и прежние поля не менялись.
- **`schema_delta(old_form, new_form)`** — закрытый класс изменения:
  - `expanded` — расширение: `added` (новый аргумент / поле), `required_removed`
    (снято обязательное), `enum_added` (расширен enum) — сервер принимает то,
    что прежняя схема отвергала → одобрение клиента устарело;
  - `contracted` — сужение: `removed`, `required_added`, `enum_removed`;
  - `mixed` — есть и расширение, и сужение (расширение всё равно есть);
  - `changed` — прочее (смена типа и т.п.) или только пометки безопасности;
  - `same` — форма не изменилась;
  - `unknown` — форма пина не сохранена (старый журнал): названо, не выдумано.
  Пометки (`annotations`: `destructiveHint`, `readOnlyHint`, …) сравниваются
  ОТДЕЛЬНО от схемы входа (`annotations_changed`), чтобы их правка не
  выглядела расширением. Порядок ключей на класс не влияет.
- **`contract_pin_status`** (без новой операции; поля `returns_from: variable`,
  поверхность не менялась):
  - у каждого mismatch — `schema` (`classification`, `expanded`, `events`,
    `annotations_changed`, `summary`);
  - `schema_warnings` — список `{op, kind, classification, expanded, summary}`
    по обоим наборам (операции и инструменты);
  - `totals.expanded` / `totals.schema_unknown` и
    `totals_tools.expanded` / `totals_tools.schema_unknown`;
  - строки в `limits`: **«одобрение устарело: схема входа расширена у N
    расхождений (имена) — сервер принимает то, что прежняя схема отвергала;
    пересмотрите и подтвердите пин (contract_pin_approve)»** и отдельно
    «форма пина не сохранена у N расхождений … переподтвердите пин, чтобы
    форма записалась».
- Переподтверждение (`contract_pin_approve`) обновляет `form_json` и снимает
  предупреждение. Суждение о расширении — вывод по сохранённой форме, а не
  догадка: `reason` у `unknown` называет отсутствие формы.

## Замер (песочный корпус, `tests/test_stale_tool_authority.py`, 34 свойства)

| Сценарий | Класс | expanded | Предупреждение «одобрение устарело» |
|---|---|---|---|
| без изменений | `same` | 0 | нет |
| новый аргумент `depth` | `expanded` | 1 | есть, называет инструмент и аргумент |
| `required` снят | `expanded` | 1 | есть |
| `enum` расширен | `expanded` | 1 | есть |
| аргумент убран / новое обязательное / enum сужен | `contracted` | 0 | нет |
| добавлено и убрано | `mixed` | 1 | есть |
| смена типа | `changed` | 0 | нет |
| пометки `destructiveHint`/`readOnlyHint` | `changed` (annotations) | 0 | нет |
| старый пин без формы | `unknown` | 0 | «форма пина не сохранена» |

E2E: approve → правка схемы (новый аргумент + снятое обязательное) → status:
1 mismatch, `schema.classification=expanded`, события `added+required_removed`,
`schema_warnings` на инструмент, `limits` с «одобрение устарело» → повторный
approve → 0 mismatches, предупреждений нет. Старый журнал (`user_version=1`,
без колонки): колонка добавляется, расхождение даёт `unknown` и счётчик
`schema_unknown=1`, а не ложное «устарело».

## Границы

- Судится ФОРМА, а не смысл: расширение, описанное только в `description`,
  в контракт не входит (как и раньше — это формулировка).
- `unknown` — не «всё хорошо»: старый пин без формы предупреждает отдельно и
  требует переподтверждения, чтобы форма записалась.
- Предупреждение называет инструмент и класс, а не блокирует вызовы: решение
  об одобрении — за человеком (`contract_pin_approve`), автоподтверждения нет.
- `contracted`/`changed` не дают строки «одобрение устарело»: это не
  расширение; их классы видны в `schema`/`schema_warnings`.

## Проводка и проверки

- Код: `src/ragraf/pin.py` (`PIN_DDL`, `ensure_schema`, `approve`,
  `_diff_form`, `_form_summary`, `schema_delta`, `_pinned_forms`, `_report`,
  `status`). Фасад `op_contract_pin_status` уже отдаёт `data` и `limits` —
  правок не требовалось; новых операций и инструментов нет (поверхность
  131/138/28/37 не менялась).
- Тест: `tests/test_stale_tool_authority.py` — 34 свойства, CORE
  (`tools/check_all.py` после `test_contract_pin.py`); смежные
  `test_contract_pin.py`, `test_contract_data_split.py` 20/20 — зелёные.
- Документ: этот файл; `CONTRACT-PIN.md` §5; `community/CHANGELOG.md` и
  `CHANGELOG.ru.md` [Unreleased]; вики 104.
