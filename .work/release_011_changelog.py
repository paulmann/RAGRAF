# -*- coding: utf-8 -*-
"""CHANGELOG: раздел X21 и закрытие версии 0.11.0 — в ГОЛОВЕ файла, не в хвосте."""
import pathlib
import sys

NL = chr(10)
NEW, TODAY = "0.11.0", "2026-11-10"
path = pathlib.Path("CHANGELOG.md")
text = path.read_text(encoding="utf-8")

anchor = "### Added — что изменилось с выпуска, в машинном виде (X20)"
if text.count(anchor) != 1:
    sys.exit(f"якорь X20 не найден один раз: {text.count(anchor)}")

x21 = ("### Added — отчёт выпуска внутри поставки (X21)" + NL + NL
       + "- **`RELEASE-REPORT.md` — артефакт поставки**: собирается из того же" + NL
       + "  `ops_pins.json`, что лежит рядом, поэтому не может ему противоречить;" + NL
       + "  версия, состояния пинов, поведение, вердикт и (при `--previous`) раздел" + NL
       + "  «что изменилось»." + NL
       + "- **`gate_release.check_report_artifact`**: отчёт обязан совпадать с набором" + NL
       + "  по байтам; подмена версии или вердикта — блокировка. Отчёт, лежащий в" + NL
       + "  сборке без объявления в `artifacts`, — тоже блокировка." + NL
       + "- **`checksums.sha256` покрывает артефакты**: отчёт и `ops_pins.json` входят" + NL
       + "  в суммы." + NL
       + "- `build_release.py --previous` — прошлый выпуск для раздела «что изменилось»;" + NL
       + "  состояние выпуска считается в одном месте (`tools/release/release_report.py`)." + NL
       + "- `tests/test_release_gate.py` — 40 → **51 проверка**." + NL + NL)
text = text.replace(anchor, x21 + anchor, 1)

head = "## [Unreleased]" + NL + NL
index = text.index(head)
text = (text[:index] + "## [Unreleased]" + NL + NL + "—" + NL + NL
        + f"## [{NEW}] — {TODAY}" + NL + NL + text[index + len(head):])

link = "[Unreleased]: сравнение ведётся по коммитам"
index = text.index(link)
end = text.index(NL, index) + 1
text = text[:end] + f"[{NEW}]: https://github.com/paulmann/RAGRAF/releases/tag/v{NEW}" + NL + text[end:]

path.write_text(text, encoding="utf-8", newline=NL)
print("CHANGELOG: X21 добавлен, версия 0.11.0 закрыта")
print("второй [Unreleased] в хвосте (дефект, не мой):", text.count("## [Unreleased]"))
