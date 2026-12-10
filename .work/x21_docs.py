# -*- coding: utf-8 -*-
"""X21: документы — CHANGELOG, CONTRACT-PIN, план, RELEASE-SOURCES."""
import pathlib

NL = chr(10)


def write(path: str, text: str) -> None:
    pathlib.Path(path).write_text(text, encoding="utf-8", newline=NL)
    print("обновлён", path)


def replace_once(text: str, old: str, new: str, where: str) -> str:
    if text.count(old) != 1:
        raise SystemExit(f"{where}: якорь не найден один раз: {old.splitlines()[0][:70]}")
    return text.replace(old, new)


# ----------------------------------------------------------------- CHANGELOG --
path = "CHANGELOG.md"
text = pathlib.Path(path).read_text(encoding="utf-8")
text = replace_once(text, "## [Unreleased]\n\n### Added — что изменилось с выпуска, в машинном виде (X20)",
                    """## [Unreleased]

### Added — отчёт выпуска внутри поставки (X21)

- **`RELEASE-REPORT.md` — артефакт поставки**: собирается из того же
  `ops_pins.json`, что лежит рядом, поэтому не может ему противоречить; версия,
  состояния пинов, поведение, вердикт и (при `--previous`) раздел «что
  изменилось».
- **`gate_release.check_report_artifact`**: отчёт обязан совпадать с набором по
  байтам; подмена версии или вердикта — блокировка, а не предупреждение. Отчёт,
  лежащий в сборке без объявления, — тоже блокировка (проверка полноты сочла бы
  его мусором).
- **`checksums.sha256` покрывает артефакты**: отчёт и `ops_pins.json` входят в
  суммы, иначе подмена файла в поставке осталась бы незамеченной.
- `build_release.py --previous` — прошлый выпуск для раздела «что изменилось».
- Общее состояние выпуска вынесено в `tools/release/release_report.py`
  (`tree_state`): сборщик, ворота и отчёт выпуска больше не считают его каждый
  по-своему.
- `tests/test_release_gate.py` — 40 → **51 проверка**.

### Added — что изменилось с выпуска, в машинном виде (X20)""", "CHANGELOG")

# -------------------------------------------------------------- CONTRACT-PIN --
path = "docs/03_implementation/CONTRACT-PIN.md"
text = pathlib.Path(path).read_text(encoding="utf-8")
text = replace_once(text, """Отчёт для человека (`release.py --report <файл>`) собирается из ЭТОГО ЖЕ
состояния через `gate.summary_markdown`: два текста об одном выпуске не могут
разойтись формулировками.""",
"""Отчёт для человека (`release.py --report <файл>`) собирается из ЭТОГО ЖЕ
состояния через `gate.summary_markdown`: два текста об одном выпуске не могут
разойтись формулировками.

### 5.3.1 Отчёт внутри поставки

Тот же markdown кладётся в поставку как артефакт `RELEASE-REPORT.md`
(`tools/release/release_report.py`). Три правила:

1. **Один источник.** Отчёт собирается из `ops_pins.json`, лежащего рядом, а не
   из переменных прогона: файл живёт у клиента дольше прогона и обязан описывать
   то, что уехало.
2. **Сверка по байтам.** `gate_release.check_report_artifact` рендерит отчёт
   заново по набору и сравнивает файл с этим рендером. Подмена версии или
   вердикта — блокировка; отказ называет оба значения («заявлено / по набору»).
3. **Объявление обязательно.** Отчёт, лежащий в сборке без строки в `artifacts`
   манифеста, — блокировка: иначе проверка полноты сочла бы его мусором, а
   молчаливое исключение из проверок хуже отсутствия файла. И наоборот:
   объявленный, но отсутствующий отчёт — тоже блокировка.

`checksums.sha256` покрывает оба артефакта (`ops_pins.json` и
`RELEASE-REPORT.md`): файл, не попавший в суммы, никем не проверяется.

Времена, пути машины и возраст пина в отчёт не пишутся — два прогона на
неизменном дереве дают побайтово одинаковый файл.""", "CONTRACT-PIN")
write(path, text)

# --------------------------------------------------------------------- план --
path = "docs/plans/PLAN-PRO-ENTERPRISE-2026-11-09.md"
text = pathlib.Path(path).read_text(encoding="utf-8").rstrip("\n")
text += NL + NL + """## X21. Отчёт выпуска внутри поставки (10.11.2026)

Отчёт о выпуске умели писать ворота и `release.py`, но у клиента его не было:
`manifest.toml` объявлял артефактами только `checksums.sha256` и `ops_pins.json`.

Сделано:

1. Новый модуль `tools/release/release_report.py`: `tree_state` (состояние по
   артефактам поставки), `render` (тот же `summary_markdown`), `write`
   (файл `RELEASE-REPORT.md`, LF), `parse` (что отчёт заявляет о себе),
   `declared` (объявлен ли артефактом). Состояние выпуска теперь считается в
   ОДНОМ месте — им пользуются сборщик, ворота и `release.py`.
2. `build_release.py` пишет отчёт после `ops_pins.json` и до сумм, принимает
   `--previous` для раздела «что изменилось»; `checksums.sha256` считает и
   артефакты.
3. `gate_release.check_report_artifact` — сверка файла с набором по байтам плюс
   требование объявления в `artifacts`; отказ блокирует выпуск.
4. Манифест: `artifacts = ["checksums.sha256", "ops_pins.json", "RELEASE-REPORT.md"]`.

Чего этап не делает: отчёт не содержит значений проб и не заменяет машинный
итог (`--json-out`) — это разные адресаты: файл для человека в поставке, JSON
для конвейера.
"""
write(path, text + NL)

# ---------------------------------------------------------- RELEASE-SOURCES --
path = "docs/03_implementation/RELEASE-SOURCES.md"
text = pathlib.Path(path).read_text(encoding="utf-8").rstrip("\n")
text += NL + NL + """**X21.** В поставке появился третий артефакт — `RELEASE-REPORT.md`: markdown, собранный из того же `ops_pins.json`, что лежит рядом (версия, состояния пинов, поведение, вердикт, при `--previous` — раздел «что изменилось»). Сверяется с набором по байтам (`gate_release.check_report_artifact`), обязан быть объявлен в `artifacts` манифеста и входит в `checksums.sha256` вместе с `ops_pins.json`.
""" + NL
write(path, text)
