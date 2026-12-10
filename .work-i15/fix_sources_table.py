"""Таблица источников: два файла обвязки обновлены локально — это объявлено.

Проверка `tools/check_community_wrapper.py` требует согласия трёх вещей: файла,
строки таблицы и признака совпадения. Правка версии в CHANGELOG и CITATION —
это изменение содержимого, а не перенос байт из публичного main, поэтому строка
обязана сказать «нет» и объяснить причину. Столбец «sha256 в публичном main»
остаётся прежним: это хэш того, что лежит на GitHub, и он не менялся.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
TABLE = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"

OLD_CHANGELOG = (
    "| community/CHANGELOG.md | https://github.com/paulmann/RAGRAF/blob/59ec2618a6225fa83bebed20fc6c0d190f62512d/CHANGELOG.md "
    "| 794cc66b3bc899a47810fa3f869aa751867957a58c3bf66ae67f9e183163adca "
    "| 794cc66b3bc899a47810fa3f869aa751867957a58c3bf66ae67f9e183163adca | да | CHANGELOG.md |"
)
NEW_CHANGELOG = (
    "| community/CHANGELOG.md | https://github.com/paulmann/RAGRAF/blob/59ec2618a6225fa83bebed20fc6c0d190f62512d/CHANGELOG.md "
    "| 794cc66b3bc899a47810fa3f869aa751867957a58c3bf66ae67f9e183163adca "
    "| 801a6ade05de5fc19a448d92a82879dc4a7559992a76810d9471362c183e51e9 | нет | CHANGELOG.md |"
)
OLD_CITATION = (
    "| community/CITATION.cff | https://github.com/paulmann/RAGRAF/blob/59ec2618a6225fa83bebed20fc6c0d190f62512d/CITATION.cff "
    "| 0e38d47c65b4dd9ee85ef2581cd4d253a1e2959d079ad6315e6d2b9fc90ab5a4 "
    "| 0e38d47c65b4dd9ee85ef2581cd4d253a1e2959d079ad6315e6d2b9fc90ab5a4 | да | CITATION.cff |"
)
NEW_CITATION = (
    "| community/CITATION.cff | https://github.com/paulmann/RAGRAF/blob/59ec2618a6225fa83bebed20fc6c0d190f62512d/CITATION.cff "
    "| 0e38d47c65b4dd9ee85ef2581cd4d253a1e2959d079ad6315e6d2b9fc90ab5a4 "
    "| 66b646fef4e186b062d1854a9337cc2e91ab1d2cddaa8abee2d95df3b0fe0581 | нет | CITATION.cff |"
)

NOTE_ANCHOR = "## 1. Таблица источников"
NOTE = """## 1. Таблица источников

Два файла обвязки отличаются от публичного `main` **намеренно**, и это записано в
таблице, а не спрятано: `CHANGELOG.md` получил раздел выпуска 0.3.1, `CITATION.cff`
— версию 0.3.1 и дату 2026-10-26. Столбец «sha256 в публичном main» показывает
прежние байты публикации (сверка шла с `59ec261`), поэтому признак совпадения у
этих двух строк — «нет». После публикации выпуска сверка выполняется заново, и
признак вернётся в «да».
"""


def main() -> int:
    text = TABLE.read_text(encoding="utf-8")
    for old, new in ((OLD_CHANGELOG, NEW_CHANGELOG), (OLD_CITATION, NEW_CITATION)):
        if text.count(old) != 1:
            print(f"ОТКАЗ: строка встречается {text.count(old)} раз: {old[:60]!r}")
            return 1
        text = text.replace(old, new)
    if text.count(NOTE_ANCHOR) != 1:
        print("ОТКАЗ: якорь раздела встречается не один раз")
        return 1
    text = text.replace(NOTE_ANCHOR, NOTE)
    TABLE.write_bytes(text.encode("utf-8"))
    print("  RELEASE-SOURCES.md: две строки помечены «нет» с причиной")
    return 0


if __name__ == "__main__":
    sys.exit(main())
