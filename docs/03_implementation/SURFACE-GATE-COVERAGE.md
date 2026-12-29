# Покрытие гейта чисел поверхности

> Карточка `surface-gate-coverage` (14j, 4/10, 2026-12-11, автор AutoClaw 2).
> Код: `tools/Invoke-ProjectDoctrine.ps1`, `tests/test_surface_gate_coverage.py`
> (20 свойств), обновлённые документы живого дерева.

## Что сделано

`Test-DocumentedNumbers` (`tools/Invoke-ProjectDoctrine.ps1`) уже сверял README
на шести языках и alt-текст с `tools/surface_counts.py` → `surface.collect`.
Список `$extraDocuments` расширен документами живого дерева, которые называют
числа поверхности:

- `docs/AGENTS-context.md` — операции фасада, инструменты MCP, `query` (ops);
- `docs/03_implementation/INTEGRATION.md` — инструменты MCP;
- `docs/03_implementation/HARNESS_INTEGRATION.md` — инструменты, операции,
  подкоманды CLI;
- `docs/03_implementation/AUTOCLAW_INTEGRATION.md` — операции, инструменты,
  подкоманды (таблица сравнения каналов и состояние);
- `docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md` — инструменты,
  операции и подкоманды;
- `docs/05_article/RAGRAF_ARTICLE.md` — число операций в схеме;
- `docs/skills/ragraf-core/SKILL.md` — инструменты и операции;
- `docs/skills/ragraf-core/reference/operations.md` — операции и инструменты;
- `plugin/skills/ragraf-core/reference/operations.md` — копия справочника
  плагина (идентична источнику, проверяется `check_skill_variants`).

Все расхождения остаются `$problems.Add(...)` — ошибкой, не предупреждением.
Числа обновлены до фактических: **131 операция фасада, 138 инструментов MCP,
28 подкоманд CLI, 37 возможностей** (отпечаток поверхности
`859a5cb3819a`; на срезе карточки 28.12 было 130/137/28/37, `1b898d57d275`,
после пакета 4 — операция `fact_consolidate` и инструмент
`ragraf_fact_consolidate`). Вики-репозиторий и сайт не трогались (внешние
деревья, запрет §13); как их читать, если понадобится: `docs/skills`-подобный
список путей в `$extraDocuments` или отдельный `--vault`-источник.

Исследование `ragraf-improvement-research.html` в живом дереве не найдено
(поиск по `docs/` и корню пуст); числовые правки в него не вносились. В
рабочем дереве числа поверхности приведены к коду.

## Проверки

`tests/test_surface_gate_coverage.py` — 20/20: наличие всех новых документов и
подписей в доктрине; `surface.collect` даёт 131/138/28; каждый документ
называет совпадающие числа; расхождение остаётся ошибкой. `surface_gen.py
--check` — чисто (131/138/28/37, отпечаток `859a5cb3819a`).
