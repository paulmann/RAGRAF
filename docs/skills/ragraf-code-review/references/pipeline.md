# ragraf-code-review — устройство конвейера

Справка к [SKILL.md](../SKILL.md). Факты — из кода `helpers/ragraf-review.py` и
замеров на RAGRAF 28.12.2026.

## 1. Режимы

| Режим | Что происходит | Где правки |
|---|---|---|
| `copy` (по умолчанию) | дерево копируется во временный каталог (`tempfile.mkdtemp`), все шаги 2–7 идут в копии, оригинал не трогается; разница `оригинал → копия` пишется в `auto-fixes.patch` | только в копии (удаляется после прогона, `--keep-copy` оставляет) |
| `--in-place` | работа идёт в самом проекте; перед правками снимается снимок дерева (в temp) для патча | в проекте (только по явной просьбе!) |

Копия (`copy_workspace`) исключает: `.ragraf`, `.staging`, `.work`, `.work-c0`,
`.tools`, `.venv`, `venv`, `node_modules`, `.zwork`, `.dev_agent`, `.agents`,
`.pytest_cache`, `.ort_gpu_probe`, `.media-api`, `.multitool`, `.office-verify`,
`data-gym-cache`, `workspace`, `__pycache__`, `.mypy_cache`, `.ruff_cache`,
`.git`, `.blocked`, `stage-docgraph`. Из `catalog/` копируется только
`settings.json` — секреты (`secrets.sqlite`, `*.key`, лицензия) в temp не
попадают. Создаётся пустой `.ragraf/tmp` (нужен части тестов).

Замер 28.12.2026: копия 1551 файла, ~1 с.

## 2. Шаги (код → что делает → что разбирает)

### Шаг 1 — среда и рабочая копия
- Интерпретатор: `--python` → `RAGRAF_REVIEW_PYTHON` → `.interpreter` →
  `.venv/Scripts/python.exe` (win) / `.venv/bin/python` → текущий python.
- Проверка инструментов: `python -m <module> --version` для ruff, bandit,
  pylint, mypy. Отсутствие любого — `StageError`, exit 2 (не молчаливый пропуск).
- Версии попадают в отчёт и в baseline.

### Шаг 2 — синтаксис
`compile(bytes, filename, "exec", dont_inherit=True)` каждого целевого `.py`.
Без импорта и без исполнения. Ловятся `SyntaxError` (строка, колонка, .msg) и
`ValueError` (NUL-байты и т.п.). Ошибка → шаг `failed`, шаги 3–9 не
выполняются, отчёт пишется, exit 1.

### Шаг 3 — автофиксы ruff
1. `ruff check --config assets/configs/ruff.toml --no-cache --output-format json
   [--ignore <подавленные>] <scope>` — «до» (JSON: code, filename, location, message).
2. `ruff check ... --fix --unfixable <исключённые> <scope>` — только safe-фиксы;
   stdout — JSON **оставшихся** находок. `--unfixable` строится из
   `--exclude-rules` (по умолчанию `F401`); `none`/`-` — без исключений.
3. Сравнение sha256 файлов области до/после → `changedFiles`.
4. Повторный `compile()` изменённых. Если сломано: откат из снимка/оригинала,
   повтор с добавленным `F401`, если его не было; если и это сломано — полный
   откат (`rolledBack: true`), находки возвращаются к состоянию «до».
5. `autofix = {before, after, fixed, excluded, changedFiles, applied, rolledBack}`.

### Шаг 4 — bandit
`python -m bandit -r <scope> -c assets/configs/bandit.yaml -f json -o <out>/bandit.json -q`.
Severity: HIGH/CRITICAL → error, MEDIUM → warning, LOW → info. Группа `security`.

### Шаг 5 — pylint
`python -m pylint --rcfile pylintrc --output-format=json --score=n --jobs 0
[--disable <коды>] <scope>`. Exit ≥ 32 — ошибка инструмента (StageError).
F/E → error, W → warning, прочее → info. Группа `reliability`.

Подавление W0718/W0719: `convention_suppressions()` добавляет их в `--disable`,
когда замер показывает широкий except в ≥ 20 случаях и в ≥ 10 % файлов
выборки; причина с числами попадает в отчёт (`suppressedAuto`). В `pylintrc`
W0718/W0719 не отключены, и **W0703 (старый псевдоним W0718) отключить нельзя** —
иначе W0718 не выдаётся вовсе (измерено 28.12.2026).

### Шаг 6 — mypy
`python -m mypy --config-file mypy.ini --cache-dir <out>/mypy-cache --output json <scope>`.
NDJSON: `file, line, column, message, code (hint), severity`. Exit 0/1/2
допустимы; exit 2 без находок — StageError. Группа `types`.

### Шаг 7 — форматирование
`ruff format --check --config ruff.toml --no-cache <scope>` — разбор строк
`--> path:line:col` (в выводе ruff 0.17.8 — rich-вывод с блоками «unformatted:
File would be reformatted»; каждая находка — `FORMAT`, severity warning).

Применение (`--format-scope`):
- `auto` (по умолчанию): при явном `--paths` — эти файлы; иначе — только
  `changedFiles` шага 3;
- `changed` — только изменённые шагом 3; `all` — вся область; `none` — не
  применять. После применения — повторная проверка (`applied: true`).
- `--no-autofix` отключает и применение формата (только отчёт).

### Шаг 8 — гейты проекта (на исходном дереве, только чтение)
Выполняются, только если в корне есть `tools/Invoke-ProjectDoctrine.ps1` и
`--gates` не `none`. Режимы: `auto` (все), `fast` (без доктрины), `none`.
`--fast` переводит `auto` в `fast`.

| Гейт | Команда | Разбор |
|---|---|---|
| гигиена | `python tools/check_bom_crlf.py` | exit 0 — чисто; иначе `HYGIENE` (error). Плюс собственный BOM/CRLF у `changedFiles` в копии — `BOM`/`CRLF` |
| ссылки | `python tools/check_line_refs.py --root <root> --json` | JSON: `ok`, `refs`, `failures[] {doc,line,ref,kind,detail}` → `LINE-REF` |
| поверхность | `python tools/surface_gen.py --check --json --root <root>` | JSON: `ok`, `findings[]` → `SURFACE` |
| доктрина | `pwsh ... -Command "<UTF-8 прелюдия>; & '<root>/tools/Invoke-ProjectDoctrine.ps1' -ProjectRoot '<root>'"` | строки `[PASS|FAIL] <name> (examined N)`, детали под FAIL, `checks: N, errors: E, warnings: W`, `Result: PASS|FAIL` → `DOCTRINE` |

Доктрина требует UTF-8 в консоли pwsh: прелюдия
`[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)` (и
`$OutputEncoding`, `[Console]::InputEncoding`), плюс env `PYTHONUTF8=1`,
`PYTHONIOENCODING=utf-8`. Без неё — десятки ложных «examined 0» (измерено:
28 ошибок). С прелюдией на RAGRAF: `checks: 57`, ~5,5 мин.

Любой `error`-гейт делает шаг `failed` и итог exit 1 (предупреждения
доктрины в отчёт не попадают как находки — только в `note` шага).

### Шаг 9 — тесты
- `--test-cmd "<cmd>"` — shell-команда в корне проекта;
- `--tests core` (по умолчанию `auto` → `core`, если есть `tools/check_all.py`)
  — `python tools/check_all.py --group core`;
- `--tests none` / `--skip-tests` — пропуск.

Разбор `check_all`: строка
`ИТОГ: файлов N, прошло N, провалено N | проверок N пройдено, N провалено | … с`
и строки `  ПРОВАЛ: <имя>: <причина>` → находки `TEST-FAIL` (error, stage=tests).
Ненулевой exit без разбора тоже `TEST-FAIL`. Шаг `failed` → exit 1.

## 3. Baseline (ратчет legacy)

- **Область действия — только линтеры** (`ruff`, `bandit`, `pylint`, `mypy`,
  `format`). Находки гейтов проекта (`gates`) и тестов (`tests`) в baseline не
  попадают и в `--save-baseline` не записываются: скрытый baseline'ом провал
  гейта — ложное «новых нет», а гейт обязан быть виден каждый прогон.
- Сигнатура: `sha1(f"{stage}|{code}|{path}|{нормализованное сообщение в нижнем
  регистре}")[:16]` — без номера строки (сдвиг строк не даёт «новых») и с
  кратностью (одинаковые сообщения считаются штуками).
- Файл: `{schema, profile, created, root, scope, tools, counts, total,
  findings: [[sig, count], ...]}`.
- По умолчанию применяется `baselines/ragraf.json`, если корень — RAGRAF
  (`src/ragraf` есть) и файл существует. `--baseline <file>` — явный;
  `--no-baseline` — показать всё; `--save-baseline <file>` — записать из всех
  находок прогона.
- В отчёте: `baseline.known` / `baseline.new`; находки сверх кратности
  помечаются `new: true` и попадают в раздел «Новые находки (сверх baseline)».
- `--strict` — exit 1 при `new > 0` (для CI-шага ревью).

Порядок сопоставления детерминирован: находки сортируются `(path, line, code,
message)` и каждая «забирает» единицу из счётчика своей сигнатуры.

## 4. Артефакты отчёта

`--out` (по умолчанию `<root>/.ragraf/code-review`):
- `ragraf-review-report.md`, `ragraf-review-report.json`, `diagnostics.md`;
- `auto-fixes.patch` (unified diff с `a/…`/`b/…`, `difflib`, без git);
- `bandit.json`, `pylint.json`, `mypy.ndjson`, `doctrine.log`, `tests.log`,
  `mypy-cache/` (кэш mypy — внутри out, не в проекте).

`.ragraf` исключён из корпуса (`**/.ragraf/**`) и поставки — отчёт не двигает
`corpus_hash` и не ломает `check_release_manifest`.

## 5. Коды возврата

- `0` — конвейер пройден (замечания линтеров — в отчёте; гейты без ошибок,
  тесты прошли).
- `1` — жёсткий провал: синтаксис (шаг 2), гейт проекта (шаг 8), тесты (шаг 9),
  либо `--strict` и новые находки.
- `2` — ошибка запуска/окружения: плохие аргументы, нет интерпретатора или
  инструментов.

## 6. Selftest

`python helpers/ragraf-review.py --selftest` — 40 свойств на временной
песочнице с заведомыми дефектами: чистое дерево (0 находок, exit 0),
F401 остаётся / UP012 чинится автофиксом, патч и неизменность оригинала,
bandit B324, синтаксический гейт останавливает конвейер, pylint E0602 +
mypy name-defined, W0718 в маленьком проекте — находка, W0718 подавляется при
22 файлах с широким except (и не подавляется с --no-detect-style), baseline
save/apply/новая находка/--strict, baseline не скрывает находки гейтов,
подставные гейты и check_all (ok и провал),
разбор FAIL доктрины/ссылок/тестов, in-place применяет и пишет патч,
--no-autofix ничего не меняет. В RAGRAF ничего не пишет; выход 0/1.

## 7. Ограничения (названы честно)

- Гейты и тесты проверяют исходное дерево; автофиксы копии не применяются к
  ним (патч — предложение). При `--in-place` они видят изменённый проект.
- Тесты в копии не запускаются намеренно: без `.work` падает `test_ab_metrics`,
  без `.ragraf` — `test_text_from_index` (измерено).
- Доктрина — ~5,5 мин; полный `check_all --group core` — десятки минут. Для
  итераций `--fast` (без доктрины и тестов).
- `--paths` меняет область линтеров и формата; гейты проекта всегда проверяют
  проект целиком.
- Виртуальное окружение исходного проекта используется как интерпретатор; в
  копии оно не воспроизводится.
