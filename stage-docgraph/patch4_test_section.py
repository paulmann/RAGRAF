# -*- coding: utf-8 -*-
"""Набор этапа 4: фасадный путь уровня «тема» с поддельным провайдером.

Измерено подсадкой M3: `_apply_levels` собирает хиты уровня «тема» в фасаде, а
набор проверял только функции модуля `duallevel` — поэтому подмена адреса на пустую
строку прошла незамеченной (0 провалов). Дыра в наборе, а не в коде.

Что добавлено: раздел, который подменяет транспорт клиента LLM (класс
`LLMClient` патчится в модуле — `_apply_levels` создаёт клиент сам) и проверяет
СОБРАННЫЙ фасадом ответ: у каждого хиты уровня «тема» есть адрес, `match_kind` из
закрытого перечня, `matched_entities` с видом совпадения, а порядок лексических
хитов не изменился.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage4"

ANCHOR = '''    # ---------------- 4. фасад: деградация по слою и по изданию ----------------
'''

SECTION = '''    # ---------------- 3.5. фасад: собранный ответ уровня «тема» ----------------
    print()
    print("=" * 78)
    print("3.5. ФАСАД СОБИРАЕТ ХИТЫ УРОВНЯ «ТЕМА» С АДРЕСАМИ")
    print("=" * 78)
    # Транспорт клиента подменяется в модуле: `_apply_levels` создаёт клиента сам,
    # и другого способа проверить СОБРАННЫЙ фасадом ответ нет. Подмена касается
    # только этого процесса и только на время раздела.
    real_client = llm_mod.LLMClient

    class PatchedClient(real_client):  # noqa: N801 — имя по роли в проверке
        def __init__(self, *args, **kwargs):
            kwargs.setdefault("transport", provider)
            super().__init__(*args, **kwargs)

    llm_mod.LLMClient = PatchedClient
    os.environ[edition.BASELINE_ENV] = str(variant)
    try:
        fc = Facade(cfg, tool="selftest", telemetry=False, watch=False)
        try:
            level_answer = fc.op_search("licence_file", limit=10, mode="docs")
        finally:
            fc.close()
    finally:
        llm_mod.LLMClient = real_client
        os.environ.pop(edition.BASELINE_ENV, None)

    levels = level_answer.get("levels") or {}
    hits = level_answer.get("result") or []
    entity_hits = [item for item in hits if item.get("match_kind") == "entity"]
    print(f"  хитов всего: {len(hits)}, из них уровня «тема»: {len(entity_hits)}; "
          f"ключи: {levels.get('high_level')} / {levels.get('low_level')}")
    check("degraded" not in level_answer, "при настроенной модели деградации нет",
          str(level_answer.get("degraded"))[:160])
    check(bool(levels.get("high_level")) or bool(levels.get("low_level")),
          "ключи запроса попали в ответ", str(levels)[:160])
    check(len(entity_hits) > 0, "уровень «тема» добавил хотя бы один хит",
          str(len(entity_hits)))
    check(int(levels.get("entity_hits") or 0) == len(entity_hits),
          "число добавленных хитов в ответе совпадает с фактом",
          f"{levels.get('entity_hits')} против {len(entity_hits)}")

    kinds = {str(item.get("match_kind")) for item in hits}
    check(kinds <= {"lexical", "vector", "entity"},
          "match_kind только из закрытого перечня", str(kinds))
    bad_address = [item for item in entity_hits
                   if not str(item.get("locator") or "").count(":") >= 1
                   or not int(item.get("start_line") or 0)]
    check(not bad_address, "у каждого хиты уровня «тема» есть адрес path:строка",
          str(bad_address[:1])[:200])
    check(all(item.get("matched_entities") for item in entity_hits),
          "у хиты названы сущности, по которым он найден")
    marks = [mark for item in entity_hits for mark in item.get("matched_entities") or []]
    check(all(mark.get("matched_on") in ("exact", "partial") for mark in marks),
          "вид совпадения назван у каждой сущности", str(marks[:2])[:200])
    check(all(str(mark.get("locator") or "").count(":") >= 1 for mark in marks),
          "у каждой сущности в хите есть её собственный адрес", str(marks[:1])[:200])

    lexical_before = [item["chunk_id"] for item in auto.get("result") or []]
    lexical_after = [item["chunk_id"] for item in hits
                     if item.get("match_kind") != "entity"]
    check(lexical_after[:len(lexical_before)] == lexical_before,
          "порядок лексических хитов не изменился: уровень только добавляет",
          f"{lexical_after[:4]} против {lexical_before[:4]}")

'''

DECLARED_OLD = "    # ---------------- 4. фасад: деградация по слою и по изданию ----------------\n"


def main() -> int:
    path = LIVE / "tests" / "test_docgraph_search.py"
    text = path.read_text(encoding="utf-8")
    count = text.count(ANCHOR)
    if count != 1:
        raise SystemExit(f"якорь раздела 4 встречается {count} раз(а)")
    text = text.replace(ANCHOR, SECTION + DECLARED_OLD, 1)
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / path.name)
    path.write_text(text, encoding="utf-8", newline="\n")
    print("  tests/test_docgraph_search.py: раздел 3.5 (фасадный путь)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
