# -*- coding: utf-8 -*-
"""Правки выпуска 0.5.1: версия, журнал, манифест, README.

Каждая замена проверяется на «ровно одно вхождение»: молчаливая правка не того
места — ровно тот класс дефекта, который потом ищут часами. Файлы пишутся LF без
BOM (договор проекта).
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")


def rewrite(path: pathlib.Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    original = text
    for old, new in pairs:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"{path.name}: ожидалось 1 вхождение, найдено {count}: {old[:60]!r}")
        text = text.replace(old, new)
    if text == original:
        print(f"  {path}: без изменений")
        return
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"  {path}: записано ({len(original)} -> {len(text)} символов)")


CHANGELOG_SECTION = """## [0.5.1] — 2026-10-30

### Added — активация поставки: комплект и доверенный ключ

- **Комплект активации едет в поставке:** `enterprise/activation/` — `activate_ragraf.py`,
  `Activate-RAGRAF.bat`, `Activate-RAGRAF.ps1`, `ACTIVATION.md`. Активация — не «вписать
  ключ»: продукт читает ПОДПИСАННЫЙ файл лицензии, проверяет подпись Ed25519 и сверяет
  автора подписи с доверенным открытым ключом. Поэтому комплект раскладывает три вещи
  (лицензию, файл подписи и ключ `catalog/edition.pub`) и проверяет результат вызовом
  `ragraf edition`, а не обещанием. Замер 30.10.2026 на копии поставки: активация с нуля
  дала `издание: enterprise` и 15 возможностей; строгая сверка `--bind` по заявке
  установки — `accepted`.
- **Открытый ключ лицензии входит в поставку** (`catalog/edition.pub`). Раньше его не
  было ни в одной сборке, и подписанная лицензия читалась как `untrusted`: платное
  издание молча оставалось закрытым, без единой ошибки на экране. Замер: та же лицензия
  с ключом даёт `enterprise` и 15 возможностей, без ключа — `community` и 6 при коде
  возврата 0. Ключ публичный; закрытый ключ подписи (`catalog/audit-signing.key`) в
  поставку не входит ни при каком расширении манифеста.

### Changed

- Версия 0.5.1 меняет только состав поставки и способ активации. Поведение операций,
  схема хранилищ и нумерация ревизий не менялись — обновление не требует переиндексации.

"""

MANIFEST_BLOCK = """
# Доверенный открытый ключ лицензии едет в поставке. Без него подписанный файл
# лицензии читается как `untrusted` (целостность есть, авторство не подтверждено),
# и платное издание молча остаётся закрытым — измерено 30.10.2026. Ключ ПУБЛИЧНЫЙ.
# Закрытый ключ подписи (`catalog/audit-signing.key`) не входит в поставку никогда:
# он остаётся у правообладателя, и именно это делает подпись доказательством.
[[include]]
from = "catalog/edition.pub"
to = "catalog/edition.pub"
kind = "file"
"""


def main() -> int:
    print("правки 0.5.1:")

    rewrite(ROOT / "src" / "ragraf" / "__init__.py", [
        ('__version__ = "0.5.0"', '__version__ = "0.5.1"'),
    ])

    rewrite(ROOT / "community" / "CITATION.cff", [
        ('version: "0.5.0"', 'version: "0.5.1"'),
        ('date-released: "2026-10-28"', 'date-released: "2026-10-30"'),
    ])

    rewrite(ROOT / "community" / "CHANGELOG.md", [
        ("## [0.5.0] — 2026-10-29", CHANGELOG_SECTION + "## [0.5.0] — 2026-10-29"),
    ])

    rewrite(ROOT / "README.md", [
        ("against version 0.5.0", "against version 0.5.1"),
    ])

    manifest = ROOT / "tools" / "release" / "manifest-enterprise.toml"
    text = manifest.read_text(encoding="utf-8")
    if "catalog/edition.pub" in text:
        print(f"  {manifest.name}: включение уже объявлено")
    else:
        manifest.write_text(text.rstrip("\n") + "\n" + MANIFEST_BLOCK, encoding="utf-8", newline="\n")
        print(f"  {manifest.name}: добавлено включение catalog/edition.pub")

    # Проверка результата по байтам: BOM быть не должно, CRLF — тоже.
    for rel in ("src/ragraf/__init__.py", "community/CITATION.cff", "community/CHANGELOG.md",
                "README.md", "tools/release/manifest-enterprise.toml"):
        data = (ROOT / rel).read_bytes()
        bom = data[:3] == b"\xef\xbb\xbf"
        crlf = b"\r\n" in data
        if bom or crlf:
            raise SystemExit(f"{rel}: BOM={bom} CRLF={crlf} — нарушение кодировки")
    print("кодировки: BOM=False CRLF=False у всех правленых файлов")
    return 0


if __name__ == "__main__":
    sys.exit(main())
