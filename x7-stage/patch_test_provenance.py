"""Отказ `apply` без `changed` и новые свойства каскада в тестовом наборе X1."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")


def patch(rel: str, pairs: list[tuple[str, str, str]]) -> None:
    target = ROOT / rel
    text = target.read_bytes().decode("utf-8")
    for old, new, label in pairs:
        count = text.count(old)
        if count != 1:
            print(f"[FAIL] {rel}: {label}: вхождений {count}, нужно 1")
            sys.exit(1)
        text = text.replace(old, new)
        print(f"[ok ] {rel}: {label}")
    target.write_bytes(text.encode("utf-8"))


patch("src/ragraf/provenance.py", [(
    '    items = split_refs(changed)\n    if not items:\n        marks = stale_marks(',
    '    items = split_refs(changed)\n'
    '    if not items:\n'
    '        if apply:\n'
    '            raise ValueError("не названо, что изменилось: `apply` без `changed` "\n'
    '                             "помечать нечего")\n'
    '        marks = stale_marks(',
    "отказ apply без changed",
)])

BLOCK = '''    print()
    print("=" * 78)
    print("5б. STALE_CASCADE: ЧТО ПЕРЕСЧИТАТЬ, ПОМЕТКИ И ЗАКРЫТИЕ")
    print("=" * 78)
    if seed is not None:
        # Факт без адреса в цепочке: он обязан быть отвергнут, а не показан.
        conn.execute(
            "INSERT OR REPLACE INTO fact_assertion(rev_id, fact_id, doc_id,"
            " version_id, chunk_id, path, locator, kind, provenance, confidence,"
            " valid_from, valid_to, superseded, superseded_by, inputs_count)"
            " VALUES(?, 'test-fact-NOADDR', ?, ?, NULL, 'policy-2025.md', '',"
            " 'relation', 'derived', 1.0, '2025-01-01', NULL, 0, '', 1)",
            (seed["rev_id"], seed["doc_id"], seed["version_id"]))
        conn.execute(
            "INSERT OR REPLACE INTO derivation_edge(rev_id, derived_fact_id,"
            " input_fact_id, kind) VALUES(?, 'test-fact-NOADDR', 'test-fact-D',"
            " 'derived_from')", (seed["rev_id"],))
        conn.commit()

        def cascade_call(*extra: str) -> dict:
            return as_json(run(["--json", "-p", str(config), "query",
                                "stale_cascade", *extra]))

        one_step = cascade_call("--changed", "test-fact-A", "--depth", "1")
        data = one_step.get("result") or {}
        ids = [item.get("fact_id") for item in data.get("plan") or []]
        check(ids == ["test-fact-B"], "глубина 1 даёт только ближайший вывод", str(ids))
        check(all(item.get("action") == "пересчитать"
                  for item in data.get("plan") or []),
              "вывод назван пересчётом", str(data.get("plan")))
        check(all(str(item.get("locator") or "").startswith("policy-2025.md:")
                  for item in data.get("plan") or []),
              "у каждой строки есть адрес", str(data.get("plan")))

        two_steps = cascade_call("--changed", "test-fact-A", "--depth", "2")
        two = two_steps.get("result") or {}
        two_ids = [item.get("fact_id") for item in two.get("plan") or []]
        check(two_ids == ["test-fact-B", "test-fact-C"],
              "глубина 2 доходит до утверждения человека", str(two_ids))
        stated = next((item for item in two.get("plan") or []
                       if item.get("fact_id") == "test-fact-C"), {})
        check(stated.get("action") == "решение человека",
              "утверждение человека не выдано за пересчёт", str(stated))
        check((two.get("counts") or {}).get("to_recompute") == 1
              and (two.get("counts") or {}).get("stated") == 1,
              "счётчики разделяют вывод и утверждение", str(two.get("counts")))

        three_steps = cascade_call("--changed", "test-fact-A", "--depth", "3")
        three = three_steps.get("result") or {}
        three_ids = [item.get("fact_id") for item in three.get("plan") or []]
        check("test-fact-D" in three_ids, "глубина 3 доходит до D", str(three_ids))
        check(int((three.get("counts") or {}).get("outside_cap") or 0) == 1,
              "факт за пределом назван, а не потерян",
              str((three.get("counts") or {}).get("outside_cap")))
        check("test-fact-NOADDR" not in three_ids,
              "факт без адреса не выдан", str(three_ids))
        deep = cascade_call("--changed", "test-fact-A", "--depth", "4")
        deep_data = deep.get("result") or {}
        deep_ids = [item.get("fact_id") for item in deep_data.get("plan") or []]
        check("test-fact-NOADDR" not in deep_ids
              and int((deep_data.get("counts") or {}).get(
                  "rejected_no_citation") or 0) >= 1,
              "факт без адреса посчитан в rejected_no_citation",
              str(deep_data.get("counts")))

        four = cascade_call("--changed", "test-fact-A", "--depth", "4")
        rows = (four.get("result") or {}).get("plan") or []
        row_d = next((item for item in rows if item.get("fact_id") == "test-fact-D"),
                     {})
        check(row_d.get("cause_fact_id") == "test-fact-A",
              "причина названа изменённым входом, а не соседом", str(row_d))
        check(row_d.get("input_fact_id") == "test-fact-C",
              "ближайший вход назван отдельно", str(row_d))

        applied = cascade_call("--changed", "test-fact-A", "--depth", "2",
                               "--apply")
        applied_counts = (applied.get("result") or {}).get("counts") or {}
        check(applied_counts.get("marked") == 1,
              "пометка поставлена только выводу", str(applied_counts))
        check(applied_counts.get("skipped_stated") == 1,
              "утверждение человека не помечено", str(applied_counts))

        marks = cascade_call()
        mark_rows = (marks.get("result") or {}).get("plan") or []
        check([item.get("fact_id") for item in mark_rows] == ["test-fact-B"],
              "пометки читаются без changed", str(mark_rows))
        again = cascade_call("--changed", "test-fact-A", "--depth", "2", "--apply")
        again_counts = (again.get("result") or {}).get("counts") or {}
        check(again_counts.get("marked") == 0
              and again_counts.get("repeated") == 1,
              "повторная пометка не плодит записей", str(again_counts))

        cleared = cascade_call("--clear-marks")
        check((cleared.get("result") or {}).get("cleared") == 1,
              "закрытие считает снятые пометки", str(cleared.get("result")))
        check(((cascade_call().get("result") or {}).get("plan") or []) == [],
              "после закрытия пометок не осталось")

        both = cascade_call("--changed", "test-fact-A", "--apply", "--clear-marks")
        check(both.get("found") is False
              and "одно действие" in str(both.get("error") or ""),
              "apply и clear вместе — отказ", str(both.get("error"))[:160])
        blind = cascade_call("--apply")
        check(blind.get("found") is False
              and "что изменилось" in str(blind.get("error") or ""),
              "apply без changed — отказ", str(blind.get("error"))[:160])

        lost_ref = cascade_call("--changed", "нетакого-факта")
        check(int((lost_ref.get("result") or {}).get("counts", {}).get(
                  "unresolved") or 0) == 1,
              "неразрешённая ссылка названа, а не проглочена",
              str((lost_ref.get("result") or {}).get("counts")))

        by_locator = cascade_call("--changed", str(seed["locator"]), "--depth", "1")
        seed_rows = (by_locator.get("result") or {}).get("seeds") or []
        check(len(seed_rows) == 1 and seed_rows[0].get("resolved_by") == "locator",
              "адрес разрешается в факт", str(seed_rows))

        first = cascade_call("--changed", "test-fact-A", "--depth", "3")
        second = cascade_call("--changed", "test-fact-A", "--depth", "3")
        check((first.get("result") or {}).get("plan")
              == (second.get("result") or {}).get("plan"),
              "два прогона дают одинаковый отчёт")

        closed = run(["--json", "-p", str(config), "query", "stale_cascade",
                      "--changed", "test-fact-A"],
                     env={"RAGRAF_EDITION": "community",
                          "RAGRAF_EDITION_LICENSE": ""})
        closed_data = as_json(closed)
        refused = closed_data.get("refused") if isinstance(
            closed_data.get("refused"), dict) else closed_data
        check(closed_data.get("found") is not True
              and (refused.get("feature") == "provenance"
                   or "provenance" in str(closed_data)),
              "Community получает отказ с названием возможности",
              str(closed_data)[:200])

'''

patch("tests/test_provenance.py", [
    (
        '    print()\n    print("=" * 78)\n'
        '    print("6. COMMUNITY: ОТКАЗ С ВОЗМОЖНОСТЬЮ И СЛЕДУЮЩИМ ДЕЙСТВИЕМ")\n',
        BLOCK + '    print()\n    print("=" * 78)\n'
        '    print("6. COMMUNITY: ОТКАЗ С ВОЗМОЖНОСТЬЮ И СЛЕДУЮЩИМ ДЕЙСТВИЕМ")\n',
        "раздел 5б",
    ),
    (
        "  9. кодовый индекс не регрессировал: поиск по коду работает как прежде.\n",
        "  9. кодовый индекс не регрессировал: поиск по коду работает как прежде;\n"
        "  10. `stale_cascade` отвечает на вопрос «что пересчитать»: глубина,\n"
        "      `outside_cap`, `apply`/`clear`, отказ на два действия сразу и на\n"
        "      `apply` без `changed`, пометки читаются без `changed` и не плодят\n"
        "      записей, факт без адреса отвергается.\n",
        "описание свойств",
    ),
])

print("[done]")
