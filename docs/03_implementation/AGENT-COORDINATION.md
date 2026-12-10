# Координация агентов в общем дереве: заявки на работу

> Резюме: протокол — пер-заявочные файлы `.blocked/claims/<id>.md`
> (YAML front matter) + генерируемый `.blocked.md` (один писатель,
> `generated_at`/`index_rev`/`snapshot_stale`). C0 — bootstrap-исключение до
> первой заявки. Scope — `util.glob_match` регистрозависимо; гейт только для
> правок (`warn` по умолчанию); takeover после двух чтений ≥60 с. Хранение:
> `.ragraf/control.sqlite` (append-only). Издания: `agent-coordination`
> community (shipped), `coordination-audit` pro (declared). SIEM — только
> метаданные.

Документ описывает протокол **work claim** для нескольких агентов (MultiTool,
AutoClaw 2, DSH и другие харнессы), работающих в одном каталоге RAGRAF.
Заявка — это не «замок на проект», а запись с областью, режимом, TTL и
heartbeat. Один файл на заявку даёт атомарное создание; общий `.blocked.md`
генерируется и никогда не правится руками.

## 1. Зачем это нужно

Один `.blocked.md` на всех — гонка: два агента читают «файла нет», оба создают
его, последний писатель стирает чужую строку. Кроме того, файл в корне проекта
меняется на каждом heartbeat, и без исключения из корпуса каждая запись двигает
`corpus_hash`, запускает сторожа и переиндексацию — то есть координация сама
становится источником хаоса.

Поэтому:

- **одна заявка — один файл** `.blocked/claims/<claim_id>.md`;
- **`.blocked.md` — снимок**, его пишет только рендерер;
- **`.blocked/**` исключён** шаблоном `**/.blocked/**` в `DEFAULT_EXCLUDES`
  (`src/ragraf/config.py`); проверено `matches_any` → шаблон, `prune_dir` →
  шаблон, `ensure` → `actual`;
- **состояние живёт в файлах**, журнал — в `.ragraf/control.sqlite`
  (append-only), поэтому заявка переживает перезапуск сервера.

## 2. Порядок C0 → P0 (bootstrap)

Первую правку — само исключение `.blocked` — физически нельзя сделать под
заявку: заявка создаёт `.blocked`, который до исключения попадёт в индекс.
Поэтому C0 — единственная работа без заявки, с жёсткими границами:

1. `**/.blocked/**` в `DEFAULT_EXCLUDES` и в `exclude:` текущего
   `config/ragraf.yaml`;
2. `reindex` / `check`;
3. `tests/test_coordination_exclude.py` — запись заявки не меняет `corpus_hash`;
4. `[[exclude]]` в `tools/release/manifest.toml` со `state`/`why` и `.blocked/`
   в `.gitignore` публичного клона;
5. только после `ensure → actual` — первая заявка.

Владелец C0 — один агент; второй ревьюер. Объявление — в чате. Доказательства:
`matches_any`, `prune_dir`, `ensure`, тест, `verify_release`.

## 3. Файлы

| Путь | Что это | Кто пишет |
|---|---|---|
| `.blocked/claims/<claim_id>.md` | заявка: YAML front matter + свободный текст | только владелец заявки |
| `.blocked/.blocked.md` | снимок активных работ | только рендерер `claims render` |
| `.ragraf/control.sqlite` | `claim`, `claim_event`, `claim_stale` | координация |
| `.blocked/claims/*.md` | чужие заявки | их владельцы |

Заявка содержит:

- `claim_id`, `agent`, `harness`, `agent_kind`, `session`, `host`, `pid`;
- `started_at`, `planned_end`, `heartbeat_at`, `ttl_minutes`;
- `mode`: `write` | `read` | `announce` | `verify`;
- `scope`: glob-области относительно корня;
- `resources`: `index`, `joern`, `bench`, `db`, `ports` (для `verify`);
- `task`, `edition`, `branch`, `base_commit`;
- `roadmap`: этапы `id`, `title`, `status`, `started_at`, `finished_at`, `commit`,
  `note`;
- `questions`, `blockers`, `notes`, `handoff`.

## 4. Режимы и конфликты

| Режим | Смысл | Конфликт |
|---|---|---|
| `write` | править область | с другой `write` при пересечении области |
| `read` | читать, но видно | не конфликтует |
| `announce` | «запускаю тесты/индексацию» | не конфликтует |
| `verify` | долгий прогон на общем ресурсе | с другой `verify` на тот же ресурс |

Правила:

- конфликт **не блокирует** чтение, поиск, `ensure`, тесты и индексацию — только
  правки;
- shared-файлы (`config.py`, `facade.py`, `mcp_server.py`, `cli.py`,
  `edition_baseline.json`, `manifest.toml`, `AGENTS.md`, `AGENTS-context.md`,
  `README.md`, `RELEASE-SOURCES.md`) заявляются **пофайлово**, не глобом
  `src/ragraf/**`;
- сопоставление областей — `util.glob_match`, регистрозависимо, без
  `IGNORECASE`; риск Windows-регистра назван ограничением, а не «упрощён».

## 5. TTL, heartbeat и просрочка

- `planned_end` — обещание; просрочка даёт `overdue: true`, но не убивает
  заявку.
- `ttl_minutes` (по умолчанию 240) — принуждение. `heartbeat_at` обновляется не
  чаще раза в 60 секунд; любой вызов RAGRAF от того же агента может обновить
  heartbeat.
- `verdict`: `alive` (heartbeat свежий), `stale` (старше TTL), `dead` (старше
  2×TTL). `pid` — только информация: на машине с разрушенным WMI живость по
  процессам не определяется.
- `takeover` — только для `stale`/`dead`, только после **двух независимых
  чтений** с интервалом не меньше 60 секунд и только с причиной. Первое чтение
  возвращает `claim_not_yet_stale`; второе помечает старую заявку
  `taken_over` и создаёт новую.
- `reap` помечает `expired`, но **не удаляет** файлы. Удаление — только
  `release` своей заявки или архив по решению владельца.

## 6. Завершение

- `release` удаляет **только свою** заявку и пишет событие в журнал;
- снимок перерисовывается; если активных заявок нет — `.blocked.md` удаляется;
- чужие файлы не удаляются, `.blocked.md` руками не правится;
- историю можно прочитать `claims history`; она append-only.

## 7. CLI

```powershell
python tools/ragraf.py claims status --json
python tools/ragraf.py claims acquire --agent MultiTool --agent-kind external `
  --harness MultiTool --mode write --scope "src/ragraf/coordination.py" `
  --task "C1: координация" --planned-end 2026-12-10T02:00+03:00 --ttl 240
python tools/ragraf.py claims heartbeat --claim <id> --agent MultiTool
python tools/ragraf.py claims stage --claim <id> --agent MultiTool `
  --stage-id C1 --stage-status in_progress
python tools/ragraf.py claims note --claim <id> --agent MultiTool --text "..."
python tools/ragraf.py claims release --claim <id> --agent MultiTool --reason "готово"
python tools/ragraf.py claims takeover --claim <id> --agent MultiTool --reason "..."
python tools/ragraf.py claims reap
python tools/ragraf.py claims render
```

`claims` не требует индекса: только корень проекта и файловый слой. Это важно:
заявку ставят **до** `ensure`, а не после.

## 8. MCP

Инструмент `ragraf_claims` (издание community, возможность
`agent-coordination`) с действиями `status`, `acquire`, `heartbeat`, `release`,
`takeover`, `stage`, `note`, `render`, `history`, `reap`. Тот же фасадный слой,
что у CLI; `access.py` относит инструмент к `WRITE_TOOLS`, поэтому HTTP-токен
без области `write` не сможет менять заявки.

## 9. Гейт правок

`gate.py` классифицирует `Write`, `Edit`, `MultiEdit`, `apply_patch` и
`str_replace_editor` как `edit` и проверяет чужие активные `write`-заявки на
путь. Режим — `RAGRAF_CLAIM_MODE`:

- `warn` (по умолчанию) — разрешить с подсказкой;
- `ask` — подтверждение;
- `deny` — отказ.

Гейт **не** блокирует чтение, поиск и индексацию. У AutoClaw 2 нет
PreToolUse-хуков, поэтому для него принуждение остаётся advisory; у DSH matcher
хука должен включать `Write|Edit|MultiEdit|apply_patch`, иначе правки гейт не
увидит. Это отдельный шаг, требующий перезапуска DSH.

## 10. Издания

- **Community:** `agent-coordination` → операция `claims`. Базовая безопасность
  общего состояния не платная.
- **Pro/Enterprise:** история и аналитика читаются тем же журналом; отдельная
  платная возможность не объявляется, пока нет отдельного кода.
- `siem-export` при необходимости выгружает только метаданные событий заявок:
  `claim_id`, `agent`, `action`, время; свободный текст `task` не выгружается.

## 11. Отказные режимы

| Сбой | Поведение |
|---|---|
| Два агента одновременно создают заявку | `O_CREAT|O_EXCL`; проигравший получает `claim_conflict` |
| Агент упал | heartbeat стареет → `stale` → `dead`; takeover после двух чтений |
| `.ragraf` удалён | заявки читаются из файлов; история неполна и это говорится |
| Файл заявки повреждён | `unparsed` с путём и ошибкой, а не «заявок нет» |
| Секрет в заявке | запрещён правилами; файлы не публикуются и не индексируются |
| Заявка двигает корпус | исключена шаблоном; проверка `tests/test_coordination_exclude.py` |
| Чужой агент игнорирует заявку | гейт `ask`/`deny` (если есть хуки), панель, решение владельца |

## 12. Проверки

```powershell
python tests/test_coordination_exclude.py
python tests/test_coordination.py
python tests/test_gate_claims.py
python tests/test_editions.py
python tools/ragraf.py -p config/ragraf.yaml check
python tools/Invoke-ProjectDoctrine.ps1
```

Критерий: `ensure` → `actual`, запись заявки не меняет `corpus_hash`, ровно
одна из двух пересекающихся заявок создаётся, takeover требует двух чтений,
чекер без ошибок и предупреждений.
