# Сверка разобранной таблицы с картинкой её региона (table-region-check)

Карточка 14j `table-region-check` (7/10, planned rev 2). Реализовано
28.12.2026 как модуль + стенд (новой операции/инструмента поверхности нет):
`src/ragraf/tablecheck.py`, `tools/measure_table_regions.py`, проверка
`tests/test_table_region_check.py` (28 свойств, CORE).

## Зачем
Парсер таблиц ошибается тихо: сдвинутая колонка, слитая ячейка или пропущенное
число выглядят как обычные данные. Второй взгляд — обвести **регион таблицы** на
отрендеренном документе (`docvisual.render`, кроп именно региона: `sheet=...`
XLSX, `table=N` DOCX, `slide=N#table=M` PPTX), показать модели изображение
вместе с тем, что разобрал парсер, и назвать расхождение в отчёте. Данные не
переписываются.

## Что сделано
- `src/ragraf/tablecheck.py`:
  - `structural_checks(rows)` — детерминированные проверки без модели: рваная
    строка (`ragged_row`: длина ≠ ширине таблицы — симптом сдвига/слитой
    ячейки), `empty_row`, `empty_header`, число числовых ячеек;
  - `build_vision_prompt(rows)` — системный промпт `TABLE_CHECK_SYSTEM_PROMPT`
    (судить ОДНУ таблицу-регион, вернуть только JSON) и пользовательский с
    разобранными строками; `parse_vision_answer` разбирает JSON (в том числе
    в тексте/кодовом блоке), нормализует `kind` закрытым словарём
    `DISCREPANCY_KINDS = number|shift|merged_cell|missing|extra|other`,
    чужой ответ — `TableCheckError(vision_unparsed)`;
  - `check_table(rel, abs_path, locator, rows, render=..., vision=...)` —
    кроп региона через `docvisual.render` (ошибка кропа — в `crop` с кодом),
    структурные флаги, вызов `vision(prompt, image)` если передан, отчёт
    `{crop, parsed, structural, discrepancies, vision, verdict,
    rewrites_data: false}`; вердикты `discrepancy` / `match` /
    `structural_only`.
- `tools/measure_table_regions.py` — стенд: создаёт XLSX с таблицей, читает
  строки как парсер, рендерит регион `demo.xlsx:sheet=Data!A1:C4`, пишет отчёт
  в `.work/bench-table-region-2026-12-28.json`; приманка `bait_ragged`
  показывает, что потерянная ячейка строки даёт `ragged_row` со ссылкой на
  строку. Объявлен в `tools/release/manifest.toml` (`oneoff_shipped_now`
  376 → 377; класс `measure_` — разовый замер, в ворота не входит).
- `tests/test_table_region_check.py` — 28 свойств, CORE: структурные флаги,
  промпт/разбор ответа, `vision_unavailable` без провайдера, расхождение
  модели попадает в `discrepancies`, ошибка кропа не роняет структурную часть,
  вход не мутируется, живой кроп XLSX через `docvisual` (`crop.status=ok`).

## Честная граница (модель с изображением)
`LLMClient` RAGRAF (`src/ragraf/llm.py`) изображений не принимает (поиск
`image|vision|base64|data:image` по файлу — 0 совпадений). Поэтому вызов
модели не выполнялся: в отчёте `vision.status = "vision_unavailable"` с
причиной; стенд даёт `verdict = "structural_only"` (структурных флагов на
чистой таблице нет; приманка `bait_ragged` даёт `ragged_row`). Промпт и разбор
ответа готовы к подключению внешнего vision-провайдера; подменный вызов в
тесте проверяет путь с моделью. Рас­хождение модели (если провайдер появится)
попадёт в `discrepancies` с `source: "vision"` и `cell`/`kind`.

## Границы
- Структурные проверки не заменяют vision: `ragged_row` — симптом, а не
  приговор (число/сдвиг/слитая ячейка без картинки не доказываются).
- Новой операции/инструмента MCP нет; поверхность и издание не менялись.
  Класс `doc-graph`/`visual-evidence` не расширялся; решение о подключении
  vision-провайдера и операции — за владельцем.
- Проверка — `tests/test_table_region_check.py`; стенд —
  `.work/bench-table-region-2026-12-28.json`; CHANGELOG en+ru; вики
  `.work/wiki/89-Table-Region-Check.md`.
