"""Версия 0.9.0: одно место объявления и запись в CHANGELOG.

`__version__` — единственное место значения; `community/CITATION.cff` повторяет
его потому, что формат CFF требует поля, и согласие проверяет 25-я проверка.
Строка `0.8.0` в `tests/test_new_languages.py` — версия Solidity в образце кода,
её не трогаем.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# 1. Версия.
p = ROOT / "src" / "ragraf" / "__init__.py"
text = p.read_text(encoding="utf-8")
old = '__version__ = "0.8.0"'
new = '__version__ = "0.9.0"'
assert text.count(old) == 1
p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
print("__init__.py: 0.9.0")

# 2. CITATION: версия и дата выпуска.
p = ROOT / "community" / "CITATION.cff"
text = p.read_text(encoding="utf-8")
assert text.count('version: "0.8.0"') == 1
text = text.replace('version: "0.8.0"', 'version: "0.9.0"', 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("CITATION.cff: 0.9.0")

# 3. CHANGELOG: новая версия сверху, прежняя остаётся историей.
p = ROOT / "community" / "CHANGELOG.md"
text = p.read_text(encoding="utf-8")
anchor = "## [0.8.0] — 2026-11-07"
entry = """## [0.9.0] — 2026-11-09

Шесть этапов по плану доработки: происхождение фактов, единый счёт поверхности,
якоря замысла, кейсы поведения, осмотр корпуса до индексации и пиннинг подписи
операций. Числа поверхности: **74 операции**, **81 инструмент MCP**,
**20 возможностей** (Pro 14).

### Added — возможность `provenance` (Pro)

- **Операции `doc_asof` и `dependents`** (`src/ragraf/provenance.py`): у факта
  появились время действия (`с 12.03.2026`, `до 2026-06-01`, `бессрочно`) и
  цепочка вывода — из какого документа факт получен и на что он сам влияет.
  Неразобранный интервал даёт названную причину, а не «примерно».
- Слой происхождения живёт в существующем хранилище корпуса, второго
  хранилища фактов нет. Проверка — `tests/test_provenance.py` (42 свойства).

### Added — якоря замысла в `contract-drift` (Enterprise)

- **`src/ragraf/anchors.py`**: контракты и карта модулей читаются из маркеров в
  комментариях (`START_MODULE_CONTRACT`, `START_CONTRACT`, `MODULE_MAP`), код
  остаётся стерильным.
- Видов дрейфа стало 11 (было 6): добавлены `anchor_conflict`, `markup_malformed`,
  `map_mismatch`, `declared_edge_missing`, `computed_edge_unexpected`. Манифест
  главнее якоря; конфликт — находка с двумя адресами, а не тихий выбор.
- У операции `contract_drift` появилось поле `source` (`manifest` / `anchors` /
  `both`). Проверка — `tests/test_contracts_anchors.py` (35 свойств).

### Added — кейсы поведения и парные прогоны `quality_pair` (Pro)

- **`src/ragraf/quality_cases.py`**: фиксированные кейсы «вопрос → ожидаемая
  находка», оценка набора и сравнение двух прогонов; в отчёт качества добавлен
  блок `cases`.
- **Операция `quality_pair`** и инструмент `ragraf_quality_pair`: сравнение на
  тех же кейсах. Это не `quality_diff`, который по-прежнему отказывается
  выносить вердикт между ревизиями, — разница названа в самом ответе.
- Решения гейта читаются, а не дублируются. Проверка —
  `tests/test_quality_cases.py` (49 свойств).

### Added — возможность `preflight` (Pro)

- **Операция `preflight`**: до построения индекса отвечает, чего он будет
  стоить и что не покроется — сгенерированные файлы, динамические места,
  миграции; оценка времени с названной погрешностью. Ничего не создаёт.
- **Единый текст отказа**: закрытый список из девяти видов, у каждого —
  `problem` / `why` / `action` / `action_note` / `possible`. Вид вне списка
  поднимает исключение: опечатка не должна давать пустой совет.
- Проверка — `tests/test_preflight.py` (34 свойства).

### Added — возможность `contract-pin` (Enterprise)

- **Операции `contract_pin_status` и `contract_pin_approve`**: канонический хеш
  описания операции (имя, параметры с умолчаниями, ключи ответа) берётся из
  `surface` — второго описания нет; пин ставит человек, автоподтверждения нет.
- Наблюдение на каждом вызове: колонка `observed_hash` в журнале вызовов
  (догоняющая миграция; у старых записей NULL — «не наблюдалось»).
- События: `pin_mismatch` (описание разошлось с пином; оба хеша и возраст) и
  `pin_break` (вызов имени, которого уже нет в описании, — только после
  расхождения и со ссылкой на него). Проверка — `tests/test_contract_pin.py`
  (30 свойств).

### Changed — числа поверхности считаются в одном месте

- **`src/ragraf/surface.py` и `tools/surface_gen.py`**: число операций,
  инструментов, подкоманд, языков, форматов и возможностей берётся из кода
  (разбор AST, а не регулярка), документы содержат маркеры
  `<!-- surface:slot -->`, русские формы числительных выбирает код.
- Отпечаток поверхности (`digest`) считается без ревизии: иначе гейт краснел бы
  на неизменном коде.
- Числа в документации, расходящиеся с кодом, — провал
  `tests/test_documented_numbers.py` (76 свойств).

### Changed — навигация по документации

- Новые документы поставки: `docs/03_implementation/DOC-PROVENANCE.md`,
  `CONTRACT-ANCHORS.md`, `QUALITY-CASES.md`, `PREFLIGHT.md`,
  `CONTRACT-PIN.md`, `SURFACE-NUMBERS.md`, сводка `STAGES-X1-X6.md`.
- Оглавление `docs/index.md` дополнено строками «якоря замысла», «кейсы
  поведения», «подготовка корпуса», «пиннинг подписи», «сводка этапов».

"""
assert text.count(anchor) == 1
p.write_text(text.replace(anchor, entry + anchor, 1), encoding="utf-8", newline="\n")
print("CHANGELOG: запись 0.9.0")
