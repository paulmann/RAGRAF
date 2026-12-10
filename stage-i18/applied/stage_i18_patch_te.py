# -*- coding: utf-8 -*-
"""Правки tests/test_editions.py под решение этапа И18.

Что меняется и почему:

1. Число операций сборки: 52 → 54 (две операции брокера). Число названо явно,
   чтобы отставание документов не прошло незамеченным, — значит его надо
   обновлять вместе с кодом.
2. Объявленных и не написанных возможностей больше нет: `secret-broker` написан,
   `connectors` и `fleet` сняты в раздел `roadmap`. Проверка «объявленных три»
   заменяется двумя: «объявленных нет» и «снятые названы в roadmap с причиной».
   Сама МЕХАНИКА статуса `declared` остаётся под проверкой — но на синтетической
   базовой линии, а не на живой: иначе проверка механизма исчезала бы вместе с
   последней объявленной возможностью (а она исчезла).
3. Причина запланированной возможности проверяется на той же синтетике: у живой
   базовой линии таких строк нет, и прежняя проверка стала бы пустой.
"""
from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(r"C:\AutoClaw\RAGRAF") / "tests" / "test_editions.py"

OLD_COUNT = '''    # Число сверяется с документами текущего состояния. ПРОМТ-И9 добавил две
    # операции контура качества (`quality_suite`, `quality_diff`), ПРОМТ-И15 —
    # три операции общего индекса (`shared_index_status`, `shared_index_publish`,
    # `shared_index_query`), поэтому здесь 52: проверка обязана называть
    # действующее число, иначе она охраняет прошлое.
    check(len(BUILD_OPS) == 52, "операций в сборке — 52 (как в документах текущего состояния)",
          str(len(BUILD_OPS)))
'''

NEW_COUNT = '''    # Число сверяется с документами текущего состояния. ПРОМТ-И9 добавил две
    # операции контура качества (`quality_suite`, `quality_diff`), ПРОМТ-И15 —
    # три операции общего индекса (`shared_index_status`, `shared_index_publish`,
    # `shared_index_query`), этап И18 — две операции брокера секретов
    # (`broker_issue`, `broker_rotate`), поэтому здесь 54: проверка обязана
    # называть действующее число, иначе она охраняет прошлое.
    check(len(BUILD_OPS) == 54, "операций в сборке — 54 (как в документах текущего состояния)",
          str(len(BUILD_OPS)))
'''

OLD_NO_PLAN = '''    no_plan = variant("declared-no-plan", lambda d: [item.pop("planned", None)
                                                     for item in d["features"]
                                                     if item.get("status") == "declared"])
    problems = edition.baseline_problems(json.loads(no_plan.read_text(encoding="utf-8")))
    check(any("declared без поля planned" in p for p in problems),
          "запланированная возможность без planned отвергается", str(problems[:2]))
'''

NEW_NO_PLAN = '''    # Механика статуса `declared` проверяется на СИНТЕТИЧЕСКОЙ базовой линии.
    # До этапа И18 её держала живая: три объявленные возможности. После решения
    # (secret-broker написан, connectors и fleet сняты) объявленных не осталось,
    # и проверка механизма исчезла бы вместе с ними — то есть механизм перестал
    # бы проверяться ровно тогда, когда им снова воспользуются.
    def add_declared(data: dict, *, planned: str = "") -> None:
        entry = {"name": "trap-declared", "title": "ловушка проверки",
                 "edition": "pro", "status": "declared",
                 "operations": ["trap_declared_op"]}
        if planned:
            entry["planned"] = planned
        data["features"].append(entry)

    no_plan = variant("declared-no-plan", add_declared)
    problems = edition.baseline_problems(json.loads(no_plan.read_text(encoding="utf-8")))
    check(any("declared без поля planned" in p for p in problems),
          "запланированная возможность без planned отвергается", str(problems[:2]))
    with_plan = variant("declared-with-plan",
                        lambda d: add_declared(d, planned="не написан код брокера"))
    problems = edition.baseline_problems(json.loads(with_plan.read_text(encoding="utf-8")))
    check(not any("declared без поля planned" in p for p in problems),
          "запланированная возможность с planned принимается", str(problems[:2]))
'''

OLD_DECLARED = '''    # Запланированных возможностей три: `shared-index` переведён в shipped в
    # ПРОМТ-И15, потому что код появился (`src/ragraf/shared_index.py`) и его
    # операции есть в сборке. Число названо, а не выведено из данных намеренно:
    # иначе «пропажа» возможности из статуса declared прошла бы незамеченной.
    declared_names = sorted(name for name, value in statuses.items() if value == "declared")
    check(declared_names == ["connectors", "fleet", "secret-broker"],
          "запланированных возможностей три: connectors, fleet, secret-broker",
          str(declared_names))
'''

NEW_DECLARED = '''    # Объявленных и не написанных возможностей после этапа И18 нет: `secret-broker`
    # написан (`src/ragraf/broker.py`, операции в сборке), `connectors` и `fleet`
    # сняты из предмета уровней и названы в разделе `roadmap`. Пустой список
    # назван явно, а не выведен из данных: «пропажа» возможности из статуса
    # declared иначе прошла бы незамеченной.
    declared_names = sorted(name for name, value in statuses.items() if value == "declared")
    check(declared_names == [],
          "объявленных и не написанных возможностей не осталось",
          str(declared_names))
    roadmap_names = sorted(str(item.get("name")) for item in BASE.get("roadmap") or [])
    check(roadmap_names == ["connectors", "fleet"],
          "снятые возможности названы в разделе roadmap: connectors, fleet",
          str(roadmap_names))
    check(all(str(item.get("why") or "").strip() for item in BASE.get("roadmap") or []),
          "у каждой снятой возможности названа причина")
    # Возможность с двумя статусами сразу — тот же класс дефекта, что дубль
    # операции: читатель не может понять, продаётся она или нет.
    both = variant("roadmap-both", lambda d: d["roadmap"].append(
        {"name": "search", "why": "проверка ловушки"}))
    problems = edition.baseline_problems(json.loads(both.read_text(encoding="utf-8")))
    check(any("одновременно в features и в roadmap" in p for p in problems),
          "возможность сразу в features и в roadmap отвергается", str(problems[:2]))
'''

OLD_PLANNED_ROWS = '''    planned_rows = [item for item in payload["missing"] if item.get("status") == "declared"]
    check(bool(planned_rows) and all("запланированная" in str(item["reason"])
                                     for item in planned_rows),
          "причина запланированной возможности называет статус, а не только издание",
          str([str(item["reason"])[:50] for item in planned_rows]))
'''

NEW_PLANNED_ROWS = '''    # Причина запланированной возможности проверяется на синтетической базовой
    # линии: у живой объявленных нет, и прежняя проверка стала бы пустой
    # (bool([]) — ложь, то есть зелёный результат без осмотра).
    synthetic = edition.resolve(operations=BUILD_OPS,
                                baseline_file=str(with_plan)).to_dict()
    planned_rows = [item for item in synthetic["missing"]
                    if item.get("status") == "declared"]
    check(bool(planned_rows) and all("запланированная" in str(item["reason"])
                                     for item in planned_rows),
          "причина запланированной возможности называет статус, а не только издание",
          str([str(item["reason"])[:50] for item in planned_rows]))
'''


def main() -> int:
    text = TARGET.read_text(encoding="utf-8", newline="")
    if "этап И18" in text:
        print("правка уже есть")
        return 0
    pairs = (
        (OLD_COUNT, NEW_COUNT, "число операций 54"),
        (OLD_NO_PLAN, NEW_NO_PLAN, "механика declared на синтетике"),
        (OLD_DECLARED, NEW_DECLARED, "roadmap вместо declared"),
        (OLD_PLANNED_ROWS, NEW_PLANNED_ROWS, "причина declared на синтетике"),
    )
    for old, new, label in pairs:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"ОШИБКА: {label}: фрагмент встречается {count} раз")
        text = text.replace(old, new, 1)
        print(f"правка: {label}")
    TARGET.write_text(text, encoding="utf-8", newline="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
