# -*- coding: utf-8 -*-
"""X19: документы — CHANGELOG, §5.3 (машинный итог и коды), план."""
import pathlib

# 1. CHANGELOG.
path = pathlib.Path("CHANGELOG.md")
text = path.read_text(encoding="utf-8")
old = "## [Unreleased]\n\n### Added — итог выпуска одной строкой (X18)"
new = """## [Unreleased]

### Added — машинный итог выпуска (X19)

- **`--json-out <файл>` и `--json`**: итог ворот в машинном виде — `schema`,
  `version`, `states` (ops / tools / behaviour), `verdict`
  (`allowed` / `allowed_with_warnings` / `stopped`), `verdict_text`,
  `exit_code`, `blocks`, `warnings`, `actions`. Детерминирован: без времени и
  путей машины.
- **Один источник для трёх представлений**: `verdict_of` считает вердикт один раз,
  а `render_summary`, `summary_markdown` и `summary_json` только показывают его.
- **Код возврата — из вердикта**: 0 — разрешено, 1 — остановлено, 2 — ошибка
  вызова; расхождение вердикта и кода ловится набором.
- Новый набор `tests/test_release_gate.py` (24 проверки, группа core) — без
  запуска полного гейта: вердикт ↔ код, схема, детерминизм, совпадение
  markdown и JSON, файл и stdout сразу.

### Added — итог выпуска одной строкой (X18)"""
if text.count(old) != 1:
    raise SystemExit("якорь CHANGELOG не найден один раз")
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("CHANGELOG ok")

# 2. CONTRACT-PIN §5.3.
path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = path.read_text(encoding="utf-8")
anchor = "`--report <файл>` пишет то же в markdown: без времени сборки и путей машины, чтобы\nдва прогона в одном состоянии давали одинаковые байты."
new = """`--report <файл>` пишет то же в markdown: без времени сборки и путей машины, чтобы
два прогона в одном состоянии давали одинаковые байты.

### Машинный итог

`--json-out <файл>` (и `--json` в stdout) отдаёт тот же итог машиной:

```json
{
  "schema": 1,
  "version": "0.10.0",
  "states": {"ops": "agreed", "tools": "agreed", "behaviour": "checked",
             "behaviour_note": "поведение сверено по 5 пробам"},
  "verdict": "allowed",
  "verdict_text": "разрешена",
  "exit_code": 0,
  "blocks": [], "warnings": [], "actions": []
}
```

| ключ вердикта | код | когда |
|---|---|---|
| `allowed` | 0 | блокировок и предупреждений нет |
| `allowed_with_warnings` | 0 | есть предупреждения или поведение сверено частично/не проверено |
| `stopped` | 1 | есть блокировка |
| — | 2 | неверный вызов (например, `--allow-breaking` без причины) |

Три представления (stdout, markdown, JSON) строятся из ОДНОГО `state` через
`verdict_of`: считай вердикт каждая функция сама — они бы разошлись, как уже
было со строками шагов до X18. Код возврата берётся из вердикта, а не из места
выхода; расхождение ловится `tests/test_release_gate.py`."""
if text.count(anchor) != 1:
    raise SystemExit("якорь отчёта §5.3 не найден один раз")
text = text.replace(anchor, new)
path.write_text(text, encoding="utf-8", newline="\n")
print("CONTRACT-PIN §5.3 дополнен")

# 3. План.
path = pathlib.Path("docs/plans/PLAN-PRO-ENTERPRISE-2026-11-09.md")
text = path.read_text(encoding="utf-8")
add = """
## X19. Машинный итог выпуска (10.11.2026)

Итог ворот был только человекочитаемым: CI и панель должны были парсить текст,
чтобы узнать вердикт и причину, а `--report` и stdout жили раздельно.

Сделано:

1. `--json-out` и `--json`: схема 1, `verdict` / `verdict_text` / `exit_code`,
   состояния, блокировки, предупреждения, действия; без времени и путей.
2. `verdict_of` — единственная точка расчёта вердикта; stdout, markdown и JSON
   только показывают его.
3. Код возврата берётся из вердикта (0 / 1), ошибка вызова — 2.
4. Новый герметичный набор `tests/test_release_gate.py` в группе core: не
   запускает полный гейт, проверяет представление и подсадку.

Чего этап не делает: состав проверок гейта не менялся; значений проб в ответе нет.
"""
path.write_text(text.rstrip("\n") + "\n" + add, encoding="utf-8", newline="\n")
print("план дополнен")
