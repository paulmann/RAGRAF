# -*- coding: utf-8 -*-
"""X20: документы — CHANGELOG, §5.3 (changes, отчёт из одного состояния), план."""
import pathlib

# 1. CHANGELOG.
path = pathlib.Path("CHANGELOG.md")
text = path.read_text(encoding="utf-8")
old = "## [Unreleased]\n\n### Added — машинный итог выпуска (X19)"
new = """## [Unreleased]

### Added — что изменилось с выпуска, в машинном виде (X20)

- **Блок `changes` в JSON**: `ops_changed`, `tools_changed`, `samples_changed`
  (имена + места, без значений), `history_since` (число смен и авторы). Ключи
  есть всегда — пустые значения, а не отсутствие ключей.
- **Сводка не длиннее 15 строк**, перечни сокращаются «и ещё N»; полный перечень
  остаётся в JSON.
- **Отчёт выпуска собирается из того же `state`**, что и вердикт ворот:
  `release.py --report <файл>` пишет markdown через `gate.summary_markdown`,
  поэтому расхождение формулировок невозможно.
- `tests/test_release_gate.py` — 24 → **40 проверок**.

### Added — машинный итог выпуска (X19)"""
if text.count(old) != 1:
    raise SystemExit("якорь CHANGELOG не найден один раз")
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("CHANGELOG ok")

# 2. CONTRACT-PIN §5.3.
path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = path.read_text(encoding="utf-8")
anchor = '''  "blocks": [], "warnings": [], "actions": []
}
```'''
new = '''  "blocks": [], "warnings": [], "actions": [],
  "changes": {
    "ops_changed": ["search"], "tools_changed": [],
    "samples_changed": [{"op": "catalog", "paths": ["corpora (длина 1 → 2)"]}],
    "history_since": {"total": 3, "authors": {"Михаил": 3}}
  }
}
```

`changes` заполняется только при переданном `--previous`; ключи есть всегда, даже
пустые. Значений проб и путей машины в нём нет — только имена и места.

Отчёт для человека (`release.py --report <файл>`) собирается из ЭТОГО ЖЕ
состояния через `gate.summary_markdown`: два текста об одном выпуске не могут
разойтись формулировками.'''
if text.count(anchor) != 1:
    raise SystemExit("якорь JSON §5.3 не найден один раз")
text = text.replace(anchor, new)
path.write_text(text, encoding="utf-8", newline="\n")
print("CONTRACT-PIN §5.3 дополнен")

# 3. План.
path = pathlib.Path("docs/plans/PLAN-PRO-ENTERPRISE-2026-11-09.md")
text = path.read_text(encoding="utf-8")
add = """
## X20. Перечни изменений и единый отчёт (10.11.2026)

Машинный итог называл вердикт и блокировки, но не говорил, ЧТО именно изменилось
с прошлого выпуска; отчёт `release.py` и вердикт ворот были двумя независимыми
текстами об одном событии.

Сделано:

1. `changes` в JSON: `ops_changed`, `tools_changed`, `samples_changed` (имена и
   места), `history_since` (число смен и авторы). Считаются теми же двумя
   манифестами, что и проверки выше — третьего источника нет.
2. Сводка ограничена 15 строками, перечни сокращаются «и ещё N»; полный перечень
   остаётся в JSON.
3. `release.py --report` пишет markdown через `gate.summary_markdown` из того же
   `state`: отчёт и вердикт не расходятся по определению.

Чего этап не делает: значения проб в отчёт не попадают, поведение не блокирует.
"""
path.write_text(text.rstrip("\n") + "\n" + add, encoding="utf-8", newline="\n")
print("план дополнен")
