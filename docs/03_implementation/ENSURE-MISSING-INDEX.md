# ensure после исчезновения `.ragraf`: «индекс актуален» не выдаётся за факт

Дата: 23.12.2026. Идея очереди: `ensure-missing-index-actual` (7/10).
Модули: `src/ragraf/watch.py`, `src/ragraf/ensure.py`; проверка
`tests/test_ensure_missing_index.py` (20 свойств, в группе core).

## 1. Измеренный дефект (воспроизведён 23.12.2026 на temp-корпусе 4 файла)

1. `ensure(project, create=True)` → `created`, `rev-0001`, 4 файла.
2. `.ragraf` удалён; реестр по-прежнему помнит `rev-0001` и `corpus_hash`.
3. `ensure(project, create=False)` отвечал **`actual`** с причиной «сумма
   корпуса совпадает с проиндексированной», создавая только
   `.ragraf/watch_fingerprint.json`; `graph.sqlite`/`lexvec.sqlite` не было.
4. Следующий `query search` отказывал:
   `IndexNotBuilt: индекс не создан: … Соберите индекс`.

Причина: `watch.indexed_hashes` при недоступном графе (`.ragraf/index` нет)
падал в fallback на запись реестра и возвращал `corpus_hash`; `watch.check`
сравнивал сумму корпуса с ним и при совпадении говорил «актуален», не
проверив наличие хранилищ и завершённой ревизии. Внутрипроцессный кэш свежести
(`watch._CACHE`) мог дополнительно пережить удаление `.ragraf`.

## 2. Правило

- **`watch.storage_gap(cfg, rev_id="") -> str`** — пусто, когда оба хранилища
  активной ревизии на месте (`cfg.graph_db`, `cfg.lexvec_db` существуют) и в
  графе есть завершённая (`state='ready'`) ревизия `rev_id` (или последняя
  завершённая, если `rev_id` пуст). Иначе — причина: «нет хранилищ индекса:
  graph=graph.sqlite, lexvec=lexvec.sqlite», «ревизия rev-X не найдена в
  графе», «в графе нет завершённой ревизии», «граф индекса не читается».
- **`indexed_hashes`**: fallback реестра не применяется, если `storage_gap`
  не пуст — реестр помнит ревизию, но индекса нет.
- **`watch.check`**: при непустом `storage_gap` хеш ожидания пуст,
  `note = «индекс не создан: <gap>; требуется индексация»`; `auto_reindex`
  выполняет **полную** пересборку (`forced=missing_storage` — быстрый режим
  ожидает существующие базы и пропавшую `lexvec.sqlite` не создаёт);
  `auto_reindex=False` → `stale=true`. Кэш свежести переиспользуется только
  если согласован с текущими хранилищами (`indexed` и наличие хранилищ);
  после успешной пересборки `fresh.indexed = True`.
- **`watch.quick_check`** (дешёвый путь по отпечатку) возвращает `None` при
  непустом `storage_gap` — отпечаток не делает индекс существующим.
- **`ensure._ensure_existing`**: при `index=False` и непустом `storage_gap`
  статус `error`, причина «индекс отсутствует: <gap>; выполните ensure без
  --no-index или команду index» (не `actual`). При `index=True` — обычная
  пересборка; в `notes` добавляется «индекса не было: <gap>».

## 3. Замер 23.12.2026

`tests/test_ensure_missing_index.py` — **20/20**: контроль (создание, повторный
`actual`), удаление всего `.ragraf` → `reindexed`/`created`, ответ называет
«индекса не было», `search` находит; `--no-index` без хранилищ → `error`;
приманки — удалён только `lexvec.sqlite` / только `graph.sqlite` / только
строки `rev` в графе → пересборка, не `actual`, `search` после неё работает.
`tests/test_ensure.py` 23/0, `tests/test_watch_single_scan.py` 27/0.

Границы: `storage_gap` проверяет наличие файлов и завершённую ревизию в
графе, но не целостность всех таблиц внутри — это уровень `check`/`index`.
Ревизии `building` индексом не считаются (правило активной ревизии прежнее).

## 4. Сверка реестра с индексом (25.12.2026, идея `registry-index-consistency`)

После прогона `ensure` сверяет запись реестра с фактической последней
завершённой ревизией графа (`state='ready'`, `ORDER BY rev_id DESC`):
`rev_id`, `corpus_hash`, `file_count`, `node_count`, `edge_count`,
`capability` (`ensure.registry_problems(category, cfg)`). Пустой список —
учёт совпадает; иначе каждый признак назван строкой
«поле: реестр X ≠ индекс Y».

- `EnsureOutcome` получил `catalog_status` (`ok` | `catalog_mismatch`) и
  `catalog_problems`; при расхождении `status = "catalog_mismatch"`, исходная
  причина сохраняется с добавкой «учёт разошёлся с индексом: …», проблемы — в
  `notes`. **Индексация при этом не отменяется** — сверка идёт после прогона и
  только делает расхождение видимым. `error`/`not_a_project` не меняются.
- Запись реестра (`Entry`) получила аддитивные поля `catalog_status` и
  `catalog_note`: при расхождении `ensure` пишет
  `catalog_status="catalog_mismatch"` и `catalog_note` (первые 4 проблемы), при
  совпадении — `ok` (если поле не было `ok`); ошибка записи — только note.
- `catalog.summary()` отдаёт `last_run_at`, `last_trigger`,
  `catalog_status`, `catalog_note`; `ragraf catalog` печатает «последний
  прогон: <дата> триггер=<…>» и при расхождении строку «учёт: catalog_mismatch
  — …».
- `ragraf_context` (`McpServer._op_context`) сверяет ревизию записи реестра с
  диском: поле `catalog_consistency = {catalog_rev, disk_rev, mismatch,
  reason}`; при расхождении — предупреждение в `stale_warnings` с советом
  `ragraf_ensure`, при совпадении `mismatch=false`.

Замер 25.12.2026: `tests/test_registry_index_consistency.py` 26/26 (создание →
`ok`; порча `node_count`/`rev_id`/`capability`/`corpus_hash`/`file_count` →
`catalog_mismatch` с названным полем и пометкой в реестре, поиск при этом
работает; восстановление → `ok`; context mismatch и warning; `not_a_project`
не превращается в `catalog_mismatch`). Схема БД не менялась, поверхность
операций — 118/125/33.
