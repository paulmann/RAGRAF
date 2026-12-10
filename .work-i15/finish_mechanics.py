"""Доводка: константа снятого манифеста и путь документа уровня Pro."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

REPORT_OLD = '''#: Манифесты закрытых изданий берутся из объявления (`editions/editions.toml`),
#: а не из списка в этом файле: третье издание не должно требовать правки карты.
#: Каждый из них НАСЛЕДУЕТ предыдущий, поэтому набор полного издания —
#: надмножество. Файл, лежащий в папке объявленного издания, публикуется, и
#: называть его удержанным значило бы врать о его судьбе: удержание — это
#: «ни в одну поставку не входит», а он входит.
MANIFEST_PRO = REPO / "tools/release/manifest-pro.toml"
'''
REPORT_NEW = '''#: Манифесты закрытых изданий берутся из объявления (`editions/editions.toml`),
#: а не из списка в этом файле: с 26.10.2026 закрытая поставка одна (Enterprise),
#: и карта не должна требовать правки при изменении числа изданий.
#: Файл, лежащий в папке объявленного издания, публикуется, и называть его
#: удержанным значило бы врать о его судьбе: удержание — это «ни в одну поставку
#: не входит», а он входит.
'''


def main() -> int:
    report = ROOT / "tools/release/editions_report.py"
    text = report.read_text(encoding="utf-8")
    if text.count(REPORT_OLD) != 1:
        print(f"ОТКАЗ editions_report.py: фрагмент встречается {text.count(REPORT_OLD)} раз")
        return 1
    report.write_bytes(text.replace(REPORT_OLD, REPORT_NEW).encode("utf-8"))
    print("  tools/release/editions_report.py: константа снятого манифеста убрана")

    test = ROOT / "tests/test_editions.py"
    doc = test.read_text(encoding="utf-8")
    old = '(REPO / "pro/PRO-DELIVERY.md")'
    if doc.count(old) != 1:
        print(f"ОТКАЗ test_editions.py: путь встречается {doc.count(old)} раз")
        return 1
    test.write_bytes(doc.replace(old, '(REPO / "enterprise/PRO-TIER.md")').encode("utf-8"))
    print("  tests/test_editions.py: путь документа уровня Pro обновлён")
    return 0


if __name__ == "__main__":
    sys.exit(main())
