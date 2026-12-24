# Причина отключения CPG: rev_history, rev.json, статус — и почему C# давал 0 из 95

> Идея `capability-degraded-reason` (8/10; 24.12.2026). Модули:
> `src/ragraf/indexer.py` (`cpg_disabled_decision`, стадия CPG),
> `src/ragraf/revisions.py` (`seal_rev`, `RevInfo`), `src/ragraf/store.py`
> (колонки `rev_history`), `src/ragraf/watch.py` (быстрый режим — инициатор),
> `src/ragraf/cpg.py` (язык C# и `csharpsrc2cpg`),
> `src/ragraf/joern_export.py` (имя C#), `src/ragraf/evidence_graph.py`
> (`fullname_qname`), `src/ragraf/facade.py` (блок `cpg` в `index_status`).
> Проверка — `tests/test_cpg_reason.py` (32 свойства).

## Зачем

Замер A/B MD.Viewer.Windows (23.12.2026): после docs-переиндексации
rev-0005/rev-0006 получили `capability=degraded`, `joern_used=0`, хотя в
конфиге `joern_enabled: true`. Причина нигде не записывалась: `rev_history`
знала только «degraded», а отличить «выключил конфиг», «выключил быстрый
режим сторожа» (`watch.run_reindex(mode="fast")` временно ставит
`joern_enabled=False`) и «не хватило бюджета» (`< 45 с` на стадии Joern)
было нельзя.

## Что записывается теперь

`cpg_disabled_decision(joern_enabled, mode, left)` — чистая функция в
`indexer.py`; возвращает `(пропуск, причина, инициатор)`:

| ситуация | `cpg_disabled_reason` | `cpg_initiator` |
|---|---|---|
| остаток бюджета < 45 с | `budget: до конца бюджета осталось N с (< 45 с), стадия Joern пропущена` | `indexer` |
| выключен конфигом (`index.joern_enabled: false`) | `config: index.joern_enabled=false в конфигурации корпуса` | `config` |
| быстрый прогон сторожа (mode=fast) | `fast_mode: быстрый прогон (mode=fast) отключил joern_enabled на время прогона` | `watch` |
| Joern запускался и отказал | `build_failed:` / `not_available:` / `export_failed:` / `no_calls_extracted:` + текст отказа | `joern` |
| CPG собрана | `""` | `""` |

Причина и инициатор пишутся в три места, доступные разными путями:

* `rev_history` — колонки `cpg_disabled_reason`, `cpg_initiator`,
  `cpg_downgrade_reason` (аддитивная догоняющая миграция в
  `store.init_control`: старый журнал получает пустые значения);
* `rev.json` — блок `cpg` расширен ключами `disabled_reason`, `initiator`,
  `downgrade_reason` (рядом с `mode`, `used`, `calls_added`, `carried_from`,
  `downgraded`);
* покрытие — метрики `cpg_disabled` и `cpg_initiator` (значение 1/0 и
  примечание с причиной);
* `index_status.result.cpg` — блок читается из паспорта ревизии
  (`STATUS_SNAPSHOT_VERSION = 6`); CLI `status` печатает строку «CPG: режим …
  (инициатор …): причина» и `CPG: ПОНИЖЕНИЕ ПОКРЫТИЯ…`, если оно было.

Когда CPG не собиралась, а у предыдущей ревизии она была
(`cpg_used=1` или `cpg_calls_added>0`), `cpg_downgrade_reason` содержит
причину (`причина: … [инициатор]`) и что перенесено (или «переносить нечего»).
Если рёбра вызовов от Joern в предыдущей ревизии есть — они переносятся
(`_carry_cpg_edges`), `capability` остаётся `full`, но причина
`fast_mode`/`budget` всё равно записана — перенос не выдаётся за сборку.

## Почему CPG для C# давала 0 подтверждённых вызовов из 95

Разбор замером 24.12.2026 на пробном C#-корпусе:

1. `_joern_language` (`cpg.py`) считала только языки `php` и `python`. В
   корпусе MD.Viewer.Windows было 78 файлов C# и **один** Python-скрипт
   сборки (`build/*.py`), поэтому Joern запускался парсером Python по этому
   скрипту: 95 «вызовов CPG» были вызовами из него, а не из C# (0
   подтверждённых).
2. В `.tools/joern-cli` Joern 4.0.99 есть отдельный парсер C#
   `csharpsrc2cpg.bat`, но `find_joern_scripts` его не искал, а `build()` не
   выбирал. Проверено вызовом: `csharpsrc2cpg -o probe.cpg.bin <dir>` строит
   CPG (2,7 с на 3 файлах); `joern-export --repr=all --format=neo4jcsv` даёт
   вызовы с именами вида `Demo.App.Alpha.Run:System.Int32(System.Int32)` и
   `owner_file = src\Alpha.cs`.

Что сделано: `csharpsrc2cpg` добавлен в `find_joern_scripts`; `_joern_language`
считает `csharp` наравне с `php`/`python` (большинство файлов; при равенстве
порядок PHP → Python → C#; при отсутствии всех — `None`); `build()` берёт
`csharpsrc2cpg` для `CSHARP` и называет отсутствие парсера; серверный путь
`importCode` для C# не применяется (`csharpsrc2cpg` — отдельный скрипт);
`normalize_joern_name` срезает сигнатуру после одиночного `:` (PHP-форма
`.php:` и `::` не трогаются); резолвер `_make_fqn_resolver` умеет совпадать
по `props.qname` (`fullname_qname`, достоверность 1.0, вид `cpg_call` в
`evidence_graph.CPG_HOW`).

Замер на пробном корпусе из 3 C#-файлов (6 вызовов после фильтрации):
подтверждено **5**, из них все 5 — по полному имени C#-семантики
(`fullname_qname`), 1 не разрешён (`<init>` конструктора), `capability=full`,
`cpg.mode=built`. На корпусе MD.Viewer.Windows ожидается та же картина вместо
«0 из 95»; перепроверка — следующим A/B-прогоном.
