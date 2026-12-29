# Область видимости фактов: scope_id и аудит cross-scope

> Карточка `fact-scope-isolation` (14j, 6/10, 2026-12-11, автор AutoClaw 2).
> Код: `src/ragraf/facts.py`, `src/ragraf/facade.py`, `src/ragraf/cli.py`,
> `src/ragraf/mcp_server.py`, `src/ragraf/edition_baseline.json`,
> `src/ragraf/telemetry.py`; проверка: `tests/test_fact_scope.py`
> (27 свойств). Возможность `memory-facts` (pro), 14→15 операций.

## Правило

У факта есть `scope_id` — проект, домен или тенант. Это граница данных, а не
право доступа токена: `namespace` остаётся внутри области, одинаковый ключ
`scope_id + namespace + subject + predicate` в двух областях — два разных
факта. Старые строки при миграции получают `default`; `fact_history` и
`fact_observation` снимком получают область той версии/наблюдения, к которой
относятся (история и журнал наблюдений не пересекают границу).

Без явного `scope_id` операция привязана к **области сессии**, а не ко «всем
областям». В RAGRAF сессия определяется так: активный `Facade.task` (явный
`task`, `task_set` для корня либо активный сеанс гейта), иначе переменная
среды `RAGRAF_SCOPE` (привязка процесса MCP/CLI), иначе `default` — область
миграции и совместимости. Значение по умолчанию никогда не является
шаблоном «все области».

Запрос чужой области без причины — отказ `scope_violation`; детали отказа не
раскрывают значение или subject факта. Явная область сессии допустима как
обычная; область, отличная от области сессии, открывается только с причиной
`cross_scope`. Отдельной RBAC-системы `memory:cross` в RAGRAF нет
(`access.SCOPES` — `read|write|admin`), поэтому право выражается **явным
аргументом `cross_scope`** и обязательной записью в append-only журнал
`fact_scope_audit`: время, кто (`actor`), из какой области, в какую, операция
и причина. Если аудит не записан, операция отказывает `scope_audit_failed`.

## Операции

- `fact_store`, `fact_recall`, `fact_replace`, `fact_observe`, `fact_forget`,
  `fact_history`, `fact_approve`, `fact_reject`, `fact_asof`, `fact_timeline`,
  `fact_supersede`, `fact_contradictions`, `fact_export`, `fact_erase`
  принимают `scope_id` и `cross_scope` (CLI `--scope-id`, `--cross-scope`;
  MCP те же поля).
- `fact_recall_many(scopes=[...])` (CLI `--scopes`, MCP `scopes`) возвращает
  **раздельные блоки** со своим `scope_id`, `facts`, `total`, `expired_hidden`
  и `pending_hidden`; значения областей не смешиваются. Чужая область в
  списке без `cross_scope` отвергается до выдачи.
- `fact_erase` действует только внутри своей области: фильтр `scope_id`
  входит в условие выбора и истории, бэкап и аудит сохраняют область.
  Стирание чужого `fact_id` без причины — `scope_violation`.
- `fact_export` с пустым фильтром отдаёт свою область, а не весь корпус.

`fact_recall_many` объявлена в `memory-facts.operations`, CLI, MCP и
поверхности. `scope` убран из `telemetry.not_recorded`; отказы
`scope_violation` видны в `refused_by_code`, значения области в телеметрию не
пишутся.

## Проверки

`tests/test_fact_scope.py` — 27/27: миграция старых строк в `default`;
сессионная область из `RAGRAF_SCOPE`; изоляция одинакового ключа в двух
областях; `scope_violation` на recall/history/store/erase без причины;
cross-scope с причиной и запись в аудит (кто, откуда, куда, операция, зачем);
`recall_many` возвращает раздельные блоки; стирание в одной области не
затрагивает другую; объявления CLI/MCP/`edition_baseline.json`. Смежные
тесты фактов (`test_facts` 37/37, `test_fact_quarantine` 12/12,
`test_fact_observations` 49/49, `test_fact_export_erase` 37/37,
`test_fact_temporal` 31/31, `test_fact_recall_ranking` 41/41) остаются
зелёными.

## Риски и границы

- Исторические вызовы без `scope_id` попадают в `default`; чтобы увидеть их из
  сессии с другой областью, нужен явный `scope_id="default"` и `cross_scope`.
- Право `memory:cross` не оформлено отдельным правом токена: карточка
  запрещает выдумывать новую систему прав. Сейчас это явный аргумент +
  аудит; будущая авторизация может проверять его до вызова операции.
- Аудит хранится в `control.sqlite` корпуса; отдельного API чтения журнала в
  эту карточку не входит (чтение прямой SQL-выборкой или будущей операцией).
