"""Отчёт X6: ревизия догнана, поэтому открытый пункт закрывается по замеру."""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\docs\plans\X6-REPORT-2026-11-09.md")
text = p.read_text(encoding="utf-8")

old = """## 6. Открытое

- **Активная ревизия отстала от корпуса**: `tools/check_corpus_revision.py`
  сообщает `rev-1477` (940 файлов) против скана 972; в ревизии нет
  `CONTRACT-ANCHORS.md`, `CONTRACT-PIN.md`, `DOC-PROVENANCE.md`, `PREFLIGHT.md`,
  `QUALITY-CASES.md`, `SURFACE-NUMBERS.md` — то есть документов этапов X3–X6.
  Причина — переиндексация не доводилась до запечатывания (в журнале ревизий
  девять записей `building` с 17:27 до 21:31). Полная переиндексация запущена
  (`python tools/ragraf.py ensure C:\\AutoClaw\\RAGRAF`); до её завершения эта
  проверка красная, и это названо, а не скрыто.
- **Пин на живом корпусе не поставлен**: `contract_pin_status` показывает
  0 пинов и 74 неподтверждённых. Пин — решение владельца (кто и когда принял
  описание), и выдавать за него самоподпись этап не имеет права."""
new = """## 6. Ревизия: что было и чем кончилось

На момент отчёта активная ревизия отставала от корпуса: `tools/check_corpus_revision.py`
показывал `rev-1477` (940 файлов) против скана 972, и в ревизии не было
документов этапов X3–X6 (`CONTRACT-ANCHORS.md`, `CONTRACT-PIN.md`,
`DOC-PROVENANCE.md`, `PREFLIGHT.md`, `QUALITY-CASES.md`, `SURFACE-NUMBERS.md`).
Причина — прогоны переиндексации не доводились до запечатывания: в журнале
ревизий девять записей `building` с 17:27 до 21:31 с нулевыми числами.

Переиндексация выполнена (`python tools/ragraf.py ensure C:\\AutoClaw\\RAGRAF`):
`rev-1488`, полный пересбор 743 с, 975 файлов. Затем выяснилось, что в индекс
попал мой же временный лог `_index-x6.log` (он лежал в корне во время сборки):
после удаления лога ревизия называла 975 путей против 974 в скане. Быстрый
пересбор (39 с) дал **`rev-1489`: 974 файла, 7 027 узлов, 98 118 рёбер**, и
`check_corpus_revision.py` чист: «файлов в записи: 974 | файлов в скане: 974 |
путей в ревизии: 974».

Открытых пунктов по ревизии не осталось.

## 7. Открытое

- **Пин на живом корпусе не поставлен**: `contract_pin_status` показывает
  0 пинов и 74 неподтверждённых, `observed_hash` при этом пишется (проверено на
  вызове `search`). Пин — решение владельца: кто и когда принял описание.
  Этап не имеет права выдать за него самоподпись."""
assert text.count(old) == 1
text = text.replace(old, new, 1)

text = text.replace("## 7. Откат", "## 8. Откат").replace("## 8. RAGRAF", "## 9. RAGRAF")

old = """| отпечаток поверхности | `6d8e96339c87…` | `f4bedb7912cd…` |
| артефакт `docs/surface.json` | 42 809 Б | 43 829 Б |"""
new = """| отпечаток поверхности | `6d8e96339c87…` | `f4bedb7912cd…` |
| артефакт `docs/surface.json` | 42 809 Б | 43 829 Б |
| активная ревизия | `rev-1477` (940 файлов) | **`rev-1489` (974 файла, 7 027 узлов, 98 118 рёбер)** |"""
assert text.count(old) == 1
text = text.replace(old, new, 1)

old = """| доктрина `SingleDeliveryCopy` | PASS (46 документов) |"""
new = """| доктрина `SingleDeliveryCopy` | PASS (46 документов) |
| доктрина, весь прогон | 46 проверок / 0 ошибок / 0 предупреждений |
| `tools/check_corpus_revision.py` | rev-1489: 974 файла в записи и в скане |
| `tests/test_cli_ops_dispatch.py` | 31 / 0 |
| `tests/test_gate.py` | 41 / 0 |
| `tests/test_telemetry_facts.py` | 14 / 0 |"""
assert text.count(old) == 1
text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("отчёт X6: ревизия и проверки обновлены")
