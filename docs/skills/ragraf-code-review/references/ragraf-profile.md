# Профиль RAGRAF для ragraf-code-review

Факты замерены 28.12.2026 на `C:\AutoClaw\RAGRAF` (28.12.2026 вечером дерево
параллельно правил другой агент — MultiTool, заявка `multitool-20261228d`,
«Пакет 10 карточек очереди идей»; отсюда временно красные гейты ссылок и поверхности в
замерах того вечера). Не git-репозиторий — отката нет.

## 1. Окружение и команды

- Интерпретатор: `.venv/Scripts/python.exe` в корне проекта (Python 3.14.7);
  `pyproject.toml` — `requires-python = ">=3.13"`. Файл `.interpreter`
  записывает сам RAGRAF (`tools/remember_interpreter.py`) — и он может
  указывать на python без инструментов, если RAGRAF/тесты запускались чужим
  python (28.12.2026: указывал на встроенный python AutoClaw 3.13.15, где нет
  bandit/pylint). Конвейер проверяет инструменты и берёт другой кандидат
  (`.venv`), печатая «внимание: .interpreter указывает на ...».
- Инструменты в `.venv` (замер 28.12.2026): ruff 0.17.8, bandit 1.9.4,
  pylint 4.2.1, mypy 2.5.0 (compiled: yes).
- Пакет `ragraf` не установлен — запуск через `tools/ragraf.py`.
- Тесты: раннер `python tools/check_all.py --group core` (файл — отдельный
  процесс; `pytest` не соберёт ни одного теста — `tests/` — скрипты с
  `SystemExit(0|1)`). Отдельный тест: `python tests/test_<имя>.py`.
- Гейты проекта: `tools/check_bom_crlf.py`, `tools/check_line_refs.py`,
  `tools/surface_gen.py --check`, `tools/Invoke-ProjectDoctrine.ps1`
  (57 проверок; нужен UTF-8 в консоли pwsh — см. pipeline.md §2).
- CI: `.github/workflows/ci.yml` — `py_compile`, LF без BOM, доктрина.

## 2. Замер линтеров (28.12.2026, `src/ragraf`, 164 .py)

| Стадия | Находок | Время | Примечание |
|---|---:|---:|---|
| синтаксис (`compile`) | 0 | 1.3 с | 164 файла |
| ruff check (профиль скилла) | 9 → 5 после автофикса | 0.2 с | остаётся: 4× B905 (`compute.py`, unsafe-fix) + 1× F401 (`facts.py`, исключён из автофикса) |
| bandit | 367 | 6.5 с | MEDIUM 166, LOW 201; top: B608 157, B110 136, B603 22, B105 19, B112 12, B310 7, B107 5, B311 3, B607 2, B101 1, B606 1, B506 1 |
| pylint (профиль + авто-подавление W0718/W0719) | 16 | ~1 мин 14 с (под нагрузкой) | E1136 ×11 (`anchors.py`, нелокализованный `module_state`/`contract_state`), E1101 ×5 (`catalog.py` `__dataclass_fields__` ×2, `proc_lifecycle.py` `os.sysconf` ×3) |
| mypy | 319 (317 ошибок + 2 note) | 32 с | union-attr 85, arg-type 74, assignment 62, attr-defined 46, operator 16, call-overload 11, index 10; top файлы: `facade.py` 58, `extract/generic.py` 24, `mcp_server.py` 22, `extract/php_ast.py` 21, `cli.py` 15, `neighbors.py` 11 |
| форматирование (`ruff format --check`) | 155 из 164 файлов не соответствуют | 0.6 с | после автофикса и форматирования 4 изменённых файлов — 151 из 164 |
| **итого находок** | **~931** | весь `--fast` ~2.5 мин | без baseline все — «новые» |

Полный прогон с доктриной (~5,5 мин) и `check_all --group core` (десятки
минут) — десятки минут; для итераций есть `--fast`.

## 3. Измеренные конвенции (шаг 5/7, выборка 164 из 164)

| Конвенция | Замер | Вывод |
|---|---:|---|
| широкий except (`except Exception`/`except:`) | 865 в 108 из 164 файлов | конвенция: W0718/W0719 подавляются замером (>=20 и >=10 % файлов) |
| строки длиннее 100 | 262 в 43 из 164 файлов (макс 220, медиана 42) | E501 не выбран в ruff.toml; подавляется явно |
| импорты внутри функций (ленивые) | 765 | намеренный паттерн RAGRAF |
| `from __future__ import annotations` | 162 из 164 файлов | норма |
| `# noqa` / `# type: ignore` | 664 / 40 | legacy-подавления, не трогать автофиксом |
| `# -*- coding: utf-8 -*-` / BOM / CRLF | 1 / 0 / 0 | байты чистые; coding-cookie снимается автофиксом (UP009) |

## 4. Ложные срабатывания и шум (проверяй по коду, не правь вслепую)

- **pylint E1136** `anchors.py` (`module_state`/`contract_state` unsubscriptable) —
  astroid не делает сужения типов для `nonlocal`-переменных; проверка
  `if module_state is None: return` есть, код рабочий.
- **pylint E1101** `catalog.py` (`Entry.__dataclass_fields__`,
  `RunRecord.__dataclass_fields__` — рядом стоит `# type: ignore[attr-defined]`) —
  артефакт astroid на dataclass; поведение верное.
- **pylint E1101** `proc_lifecycle.py` (`os.sysconf`) — POSIX-метод на Windows;
  на Linux он есть.
- **pylint W0109** указывает строку начала словаря, а не дубля ключа.
- **bandit B608** (157) — SQL собирается f-строками/конкатенацией; проверять
  по одному: есть ли пользовательский ввод. **B110** (136) — `try/except:
  pass` в намеренной «деградации вместо падения»; **B324 (sha1)** — в RAGRAF
  детерминированные ID (правильно `usedforsecurity=False`, а не смена
  алгоритма); **B105** (19) — строки-«пароли» в названиях полей/тестах;
  **B506** — `yaml.load` — проверить `Loader`.
- **mypy union-attr/arg-type/attr-defined** — legacy-ветки `Optional` и
  динамических атрибутов; каждая находка — ручной разбор, автофиксов нет.
- **ruff B905** (`zip()` без `strict=`) — ruff считает фикс unsafe и не
  применяет; разбор ручной (обычно `strict=False` осознанно).

## 5. Гейты: что и сколько

- `check_bom_crlf.py` — 0.1 с; на 28.12.2026 «чисто».
- `check_line_refs.py --json` — 0.7 с; 30 документов, 375 ссылок. Краснеет при
  любой правке кода, сдвинувшей строки (`wrong_object`), лечится
  `tools/repair_refs_by_marker.py --apply` + ручные адреса в `tools/*.py`/
  `.ps1` (repair их не правит).
- `surface_gen.py --check --json` — 1 с; при расхождении чисел поверхности
  лечится `surface_gen.py --write` (плюс alt-текст README правится руками).
- `Invoke-ProjectDoctrine.ps1` — 57 проверок, ~5,5 мин; требует UTF-8 в консоли
  pwsh (см. pipeline.md). Пишет `[FAIL] <имя> (examined N)` + детали.
  Зелёный baseline — 0 ошибок, 0 предупреждений; любой FAIL — находка.
- Тесты `check_all --group core`: 211 файлов; в копии без `.work`/`.ragraf`
  падают `test_ab_metrics` (нужен `.work/ab-mdviewer-compare/round2/data`),
  `test_cli_agent_env`, `test_text_from_index` (нужен каталог `.ragraf/tmp`).
  Поэтому шаг 9 идёт на исходном дереве.

## 6. Текущее состояние и известные дефекты

- 28.12.2026 «чистый» ruff почти закрыт (9 находок против 290 на 26.12):
  правки параллельных циклов. Известный долг — таблица §2.
- Подтверждённые ранее реальные дефекты (26.12.2026: дубль
  `parse_calls_export` в `cpg.py`, `Path`/`Any` без импорта в `edition.py`/
  `analysis.py`/`ensure.py`/`joern_server.py`, недостижимый код `lexvec.py`,
  дубль ключа `dedupe_report` в `settings.py` и `alive_files_total` в
  `analysis.py`, `ElementTree.fromstring` в `documents.py` без defusedxml,
  `os.system` в `vault.py`, `sqlite3` без импорта в `indexer.py`) на 28.12.2026
  в основном исправлены — проверять по свежему отчёту, а не по этому списку.
- Дерево активно меняется (параллельные циклы). Красные гейты «ссылки» и
  «поверхность» часто означают незавершённую правку другого агента —
  перепроверяй после его завершения.

## 7. Ловушки RAGRAF

- **Не git**: `git rev-parse` падает; отката нет. Режим по умолчанию —
  копия; `--in-place` только по явной просьбе.
- **Артефакты — в `.ragraf/code-review`** (вне корпуса и поставки). Не в
  `.tmp/` и не в корень: файл без места ловит `check_release_manifest`.
- **Секретоносные файлы** (`catalog/secrets*`, `*.key`, `.staging/pytest_tmp/**`):
  не открывать, в копию не тащить (копируется только `catalog/settings.json`).
- **Время**: ruff/bandit/format — секунды; pylint — 1–1.5 мин; mypy — ~30 с
  (cold) / ~1 с (тёплый кэш в `.ragraf/code-review/mypy-cache`); доктрина —
  3,5–5,5 мин; `check_all --group core` — ~30 мин под параллельной нагрузкой
  (замер 28.12.2026: 216 файлов, 1890 с). Полный прогон по умолчанию — ~37 мин.
  Для итераций — `--fast` (~2,5 мин: линтеры + быстрые гейты).
- **`ruff format` на весь `src/ragraf`** меняет ~92 % файлов (151 из 164) —
  legacy-стиль. Без `--format-scope all` форматируются только файлы,
  изменённые автофиксами (или переданные в `--paths`).
- **Baseline — только линтеры**; гейты и тесты в него не пишутся и им не
  скрываются.

## 8. Проверка скилла (28.12.2026)

- `--selftest` — 40 свойств, песочница с дефектами всех видов; RAGRAF не
  трогает.
- Реальный прогон `--fast` на RAGRAF: 931 находка без baseline (bandit 367,
  pylint 16, mypy 319, style 156), автофикс 9→5 в 4 файлах, патч записан,
  конвенции измерены (W0718/W0719 подавлены обоснованно), гейты быстрые
  отработали (на момент прогона красные из-за правок другого агента),
  exit 1 — по гейтам, как и должно.
- Полный прогон по умолчанию (гейты с доктриной + `check_all --group core`),
  ~37 мин: синтаксис 165 файлов 0 ошибок; ruff 10→5 (5 изменённых файлов,
  F401 исключён); bandit 367; pylint 16 (W0718/W0719 подавлены по замеру);
  mypy 319; format 151/165 не чисто (отформатированы 5 изменённых файлов);
  поверхность «числа совпадают (ops=131, tools=138)» — на момент прогона
  гейты ещё красные по ссылкам (16 неверных) и доктрине (1 ошибка —
  снимок README 1307 файлов против записи 1306), всё из-за параллельной
  работы MultiTool. Тесты: 216 файлов, 6585 проверок, 212 файлов прошло,
  4 провалено: `test_audit_report` (3 — счётчики чужого проекта SAGA),
  `test_db_index` (2 — нет PostgreSQL), `test_mcp_concurrent` (1 — 411,7 мс
  при пороге 300 мс, флак), `test_surface_gate_coverage` (1 — surface.collect
  ещё называет 130/137 при коде 131/138 — незавершённая правка MultiTool).
  Baseline применён: известно 858, новых 21 (16 LINE-REF + 4 TEST-FAIL +
  1 DOCTRINE — состояние дерева в тот момент).
- Проверено, что патч `auto-fixes.patch` применяется к оригиналам чисто
  (`git apply --check` в копии — 0 конфликтов).
- Два замечания доктрины к самому SKILL.md, найденные полным прогоном и
  исправленные: `python -m ruff/bandit/pylint/mypy` в блоке CI (модулей нет в
  src/ — заменено на консольные команды) и пути внутрь приватного дерева
  (правило 9 `verify_release` — заменено на относительные). Повторная доктрина
  упоминаний `ragraf-code-review` не дала.
- После завершения правок MultiTool и реиндексации (rev-2271, 1306 файлов,
  10 305 узлов, 161 550 рёбер): `check_line_refs` — 0 неверных из 375,
  `surface_gen --check` — чисто, `registry_line --verify` — 0 ошибок;
  точечно доктриной (`-Only`) проверены и PASS: DocumentedCommands,
  DocumentedNumbers, DocumentAddresses, EditionLayer, ProjectLayout.
