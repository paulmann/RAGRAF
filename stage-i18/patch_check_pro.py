# -*- coding: utf-8 -*-
"""check_pro_delivery: свойство про `missing` без опоры на «объявленные есть».

Измерено этапом И18: проверка требовала НЕПУСТОГО `missing` под полной лицензией,
потому что в базовой линии всегда были объявленные и не написанные возможности.
После решения (брокер написан, connectors и fleet сняты) объявленных не осталось,
и под лицензией enterprise `missing` обязан быть пуст — прежняя проверка краснела
на правильном состоянии.

Свойство переформулировано по смыслу: написанное не выдаётся за отсутствующее
(это было и остаётся), а объявленное, если появится, обязано быть названо в
`missing`. Пустой `missing` при полной лицензии — не «нечего проверять», а
следствие того, что обещать больше нечего.
"""
from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(r"C:\AutoClaw\RAGRAF") / "tools" / "release" / "check_pro_delivery.py"

OLD = '''        expect(bool(missing_names),
               "объявленные-но-не-написанные возможности в missing не названы — "
               "неразрешённое выдано за доступное")
'''

NEW = '''        # Свойство переформулировано этапом И18. Прежняя редакция требовала
        # НЕПУСТОГО `missing` — она опиралась на то, что объявленные и не
        # написанные возможности есть всегда. После решения 26.10.2026 их нет
        # (secret-broker написан, connectors и fleet сняты в roadmap), и под
        # полной лицензией `missing` обязан быть пуст. Проверяется смысл:
        # объявленное, если оно есть, названо; написанное не выдано за
        # отсутствующее (строкой выше).
        declared_paid = {
            str(item.get("name"))
            for item in json.loads(BASELINE.read_text(encoding="utf-8")).get("features", [])
            if str(item.get("edition")) not in {"", "community"}
            and str(item.get("status")) != "shipped"
        }
        hidden = sorted(declared_paid - missing_names)
        expect(not hidden,
               "объявленные-но-не-написанные возможности в missing не названы — "
               f"неразрешённое выдано за доступное: {hidden}")
'''


def main() -> int:
    text = TARGET.read_text(encoding="utf-8", newline="")
    if "Свойство переформулировано этапом И18" in text:
        print("правка уже есть")
        return 0
    if text.count(OLD) != 1:
        print(f"ОШИБКА: фрагмент встречается {text.count(OLD)} раз")
        return 2
    TARGET.write_text(text.replace(OLD, NEW, 1), encoding="utf-8", newline="")
    print("свойство про missing переформулировано")
    return 0


if __name__ == "__main__":
    sys.exit(main())
