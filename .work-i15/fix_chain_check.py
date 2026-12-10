"""Проверка цепочки: поставок теперь меньше, чем уровней лицензии.

До 26.10.2026 «издание» означало одновременно и поставку, и уровень прав, поэтому
проверка требовала РАВЕНСТВА списка изданий в `editions.toml` и лестницы в
`edition_baseline.json`. После сведения к одной поставке это разные вещи:
поставка одна (Enterprise), а уровни лицензии остались community → pro →
enterprise, и лицензия Pro обязана по-прежнему что-то открывать.

Новое свойство: цепочка поставок — ПОДПОСЛЕДОВАТЕЛЬНОСТЬ лестницы, начиная с
community. Опечатка в имени издания, лишнее звено и перепутанный порядок ловятся
так же; требование «по одной поставке на каждый уровень» снято.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
CHECK = ROOT / "tools/release/check_pro_delivery.py"

OLD_DOC = '''    Издание определяется ОБЪЯВЛЕНИЕМ, а не именем файла: имя манифеста можно
    переименовать, объявление — нет. Порядок звеньев берётся из объявления и
    обязан совпадать с порядком изданий в базовой линии: иначе цепочка манифестов
    и порядок прав считались бы по разным спискам, и «Enterprise = Pro + папка»
    проверялось бы над одним порядком, а лицензия выдавала права по другому.
    """'''

NEW_DOC = '''    Издание определяется ОБЪЯВЛЕНИЕМ, а не именем файла: имя манифеста можно
    переименовать, объявление — нет.

    Про две разные вещи. В `editions.toml` объявлены ПОСТАВКИ, в базовой линии —
    ЛЕСТНИЦА ПРАВ (community → pro → enterprise). С 26.10.2026 поставка одна
    (Enterprise), а уровни лицензии остались: лицензия Pro открывает подмножество.
    Поэтому проверяется не равенство списков, а то, что цепочка поставок —
    подпоследовательность лестницы, начиная с community: опечатка в имени,
    перепутанный порядок и лишнее звено ловятся, а требование «по поставке на
    каждый уровень» снято намеренно.
    """'''

OLD_CMP = '''    expect([item["name"] for item in chain] == order[: len(chain)],
           f"порядок изданий в editions/editions.toml не совпадает с базовой линией: "
           f"{[item['name'] for item in chain]} против {order[: len(chain)]}")'''

NEW_CMP = '''    chain_names = [item["name"] for item in chain]
    expected = [name for name in order if name in chain_names]
    expect(chain_names == expected,
           f"цепочка поставок в editions/editions.toml не следует лестнице прав "
           f"из базовой линии: {chain_names} против {expected}")'''


def main() -> int:
    text = CHECK.read_text(encoding="utf-8")
    for old, new in ((OLD_DOC, NEW_DOC), (OLD_CMP, NEW_CMP)):
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ: фрагмент встречается {count} раз: {old[:60]!r}")
            return 1
        text = text.replace(old, new)
    CHECK.write_bytes(text.encode("utf-8"))
    print("  check_pro_delivery.py: цепочка поставок сверяется как подпоследовательность лестницы")
    return 0


if __name__ == "__main__":
    sys.exit(main())
