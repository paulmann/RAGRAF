# -*- coding: utf-8 -*-
"""Проверки качества и офлайн-лицензии: числа после этапа И18.

Две проверки называли число возможностей enterprise (11) и перечень объявленных
(`secret-broker`, `connectors`, `fleet`). После решения 26.10.2026: возможностей
12, объявленных нет вовсе — `secret-broker` написан, две другие сняты в roadmap.
Проверки обновляются ПО ЗАМЕРУ, а не «на единицу»: причина в комментарии.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

QL = ROOT / "tests" / "test_quality_loop.py"
QL_OLD = '''                # Одиннадцать, а не десять: `shared-index` переведён из
                # `declared` в `shipped` (ПРОМТ-И15) — код есть, операции в сборке
                # есть, поэтому возможность попала в действующие, а не в missing.
                check(len(state.features) == 11,
                      "у enterprise одиннадцать возможностей", str(len(state.features)))
                check("quality-loop" in state.features,
                      "quality-loop входит в действующие возможности", str(state.features))
                declared = [item for item in state.missing if item.get("status") == "declared"]
                check([item["name"] for item in declared]
                      == ["secret-broker", "connectors", "fleet"],
                      "в missing три запланированные возможности (shared-index написан)",
                      str([item["name"] for item in state.missing]))
                check(all("запланированная" in str(item.get("reason")) for item in declared),
                      "причина каждой запланированной возможности называет статус",
                      str([str(item.get("reason"))[:40] for item in declared]))
'''
QL_NEW = '''                # Двенадцать, а не одиннадцать: `secret-broker` переведён из
                # `declared` в `shipped` (этап И18) — код есть, операции в сборке
                # есть, поэтому возможность попала в действующие, а не в missing.
                check(len(state.features) == 12,
                      "у enterprise двенадцать возможностей", str(len(state.features)))
                check("quality-loop" in state.features,
                      "quality-loop входит в действующие возможности", str(state.features))
                # Объявленных и не написанных возможностей больше нет: `connectors`
                # и `fleet` сняты в раздел `roadmap` базовой линии. Пустой список
                # назван явно — «исчезло из missing» и «снято решением» разные вещи,
                # и второе должно читаться из проверки, а не из памяти.
                declared = [item for item in state.missing if item.get("status") == "declared"]
                check(declared == [],
                      "в missing нет запланированных возможностей (сняты в roadmap)",
                      str([item["name"] for item in state.missing]))
'''

OA = ROOT / "tests" / "test_offline_attest.py"
OA_OLD = '''            # ПРОМТ-И9 добавил десятую возможность (`quality-loop`, издание pro),
            # ПРОМТ-И15 — одиннадцатую (`shared-index`: код есть, операции в сборке
            # есть). Число берётся замером, а не по памяти о прежнем этапе.
            check(len(env_payload.get("features") or []) == 11,
                  "у enterprise одиннадцать возможностей (пять базовых и шесть платных)",
                  str(env_payload.get("features")))
'''
OA_NEW = '''            # ПРОМТ-И9 добавил десятую возможность (`quality-loop`, издание pro),
            # ПРОМТ-И15 — одиннадцатую (`shared-index`), этап И18 — двенадцатую
            # (`secret-broker`: код есть, операции в сборке есть). Число берётся
            # замером, а не по памяти о прежнем этапе.
            check(len(env_payload.get("features") or []) == 12,
                  "у enterprise двенадцать возможностей (пять базовых и семь платных)",
                  str(env_payload.get("features")))
'''


def main() -> int:
    for path, old, new, label in ((QL, QL_OLD, QL_NEW, "quality_loop"),
                                  (OA, OA_OLD, OA_NEW, "offline_attest")):
        text = path.read_text(encoding="utf-8", newline="")
        if "двенадцать" in text:
            print(f"{label}: правка уже есть")
            continue
        count = text.count(old)
        if count != 1:
            print(f"ОШИБКА: {label}: фрагмент встречается {count} раз")
            return 2
        path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="")
        print(f"правка: {label}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
