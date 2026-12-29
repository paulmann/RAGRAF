# -*- coding: utf-8 -*-
"""Период из вопроса: разбор, интервал и фильтр doc_search по valid_from/valid_to.

Проверяется поведение:

  1. parse_period: прошлый/этот месяц и квартал, Q3 2025, 3 квартал 2024,
     «в 2024 году», «за 2024 год», «недавно», «последние 7 дней», «сегодня»,
     «вчера», «последняя версия» (latest); «версия прошивки» — НЕ период;
  2. overlaps: in/out/unknown на границах полуоткрытого периода и включительном
     valid_to документа;
  3. живой temp-корпус (policy-2024 2024-01-01..2024-12-31, policy-2025 с
     2025-01-01, notes без дат):
     - «за 2024 год» → policy-2024.md, а не 2025; period.filtered_out >= 1;
     - «в 2025 году» → policy-2025.md;
     - без периода → прежнее поведение, period отсутствует;
     - явный asof сильнее периода в тексте;
     - документ без дат остаётся с period_unknown=True;
     - «последняя версия» + include_superseded → порядок по valid_from desc.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
from datetime import date

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import period  # noqa: E402

PASS = 0
FAIL = 0
OK = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL, OK
    if cond:
        PASS += 1
        OK += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def run(args: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    merged = dict(os.environ)
    merged["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "tools/ragraf.py", *args],
        cwd=str(REPO), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout, env=merged,
    )


def as_json(result: subprocess.CompletedProcess) -> dict:
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return {}


POLICY_OLD = """---
document_id: period-policy
valid_from: 2024-01-01
valid_to: 2024-12-31
---

# Политика хранения 2024

Правило MARKER-PERIOD-OLD: срок хранения тридцать дней.
"""

POLICY_NEW = """---
document_id: period-policy
valid_from: 2025-01-01
---

# Политика хранения 2025

Правило MARKER-PERIOD-NEW: срок хранения сорок пять дней.
"""

NOTES = """# Заметки без реквизитов

Строка с маркером MARKER-PERIOD-NOTE: у этого документа даты нет.
"""

CODE = "def period_code_marker():\n    return 'MARKER-PERIOD-CODE'\n"


def test_parse_and_overlaps() -> None:
    now = date(2026, 12, 28)
    p = period.parse_period("что было за прошлый месяц", now=now)
    check(p["found"] and p["from"] == "2026-11-01" and p["to"] == "2026-12-01",
          "прошлый месяц → ноябрь 2026", str(p))
    p = period.parse_period("в прошлом квартале", now=now)
    check(p["found"] and p["from"] == "2026-07-01" and p["to"] == "2026-10-01",
          "прошлый квартал → Q3 2026", str(p))
    p = period.parse_period("отчёты за Q3 2025", now=now)
    check(p["found"] and p["from"] == "2025-07-01" and p["to"] == "2025-10-01",
          "Q3 2025 → 2025-07-01..2025-10-01", str(p))
    p = period.parse_period("за 3 квартал 2024", now=now)
    check(p["found"] and p["from"] == "2024-07-01" and p["to"] == "2024-10-01",
          "3 квартал 2024 → Q3 2024", str(p))
    p = period.parse_period("что было в 2024 году", now=now)
    check(p["found"] and p["from"] == "2024-01-01" and p["to"] == "2025-01-01",
          "в 2024 году → год 2024", str(p))
    p = period.parse_period("отчёты за 2024 год", now=now)
    check(p["found"] and p["kind"] == "year", "за 2024 год → год", str(p))
    p = period.parse_period("что писали недавно", now=now)
    check(p["found"] and p["from"] == "2026-11-28" and p["to"] == "2026-12-29",
          "недавно → 30 дней от now", str(p))
    p = period.parse_period("за последние 7 дней", now=now)
    check(p["found"] and p["from"] == "2026-12-21" and p["to"] == "2026-12-29",
          "последние 7 дней", str(p))
    p = period.parse_period("что было сегодня", now=now)
    check(p["found"] and p["from"] == "2026-12-28" and p["to"] == "2026-12-29",
          "сегодня → один день", str(p))
    p = period.parse_period("что было вчера", now=now)
    check(p["found"] and p["from"] == "2026-12-27" and p["to"] == "2026-12-28",
          "вчера → один день", str(p))
    p = period.parse_period("последняя версия политики", now=now)
    check(p["found"] and p["latest"] is True and p["from"] is None,
          "последняя версия → latest без интервала", str(p))
    check(not period.parse_period("версия прошивки", now=now)["found"],
          "«версия прошивки» — не период")
    check(not period.parse_period("сколько это стоит", now=now)["found"],
          "вопрос без периода — found=false")
    p = period.parse_period("за этот месяц", now=now)
    check(p["found"] and p["from"] == "2026-12-01" and p["to"] == "2027-01-01",
          "этот месяц → декабрь 2026", str(p))

    old = {"valid_from": "2024-01-01", "valid_to": "2024-12-31"}
    check(period.overlaps(old, "2024-01-01", "2025-01-01") == "in",
          "overlaps: 2024 входит в 2024", period.overlaps(old, "2024-01-01", "2025-01-01"))
    check(period.overlaps(old, "2025-01-01", "2026-01-01") == "out",
          "overlaps: 2024 вне 2025 (valid_to включительно)")
    check(period.overlaps(old, "2024-12-31", "2025-01-01") == "in",
          "overlaps: граница valid_to входит в период")
    new = {"valid_from": "2025-01-01", "valid_to": None}
    check(period.overlaps(new, "2024-01-01", "2025-01-01") == "out",
          "overlaps: начало 2025 вне полуоткрытого периода 2024")
    check(period.overlaps(None, "2024-01-01", "2025-01-01") == "unknown",
          "overlaps: нет версии → unknown")
    check(period.overlaps({"valid_from": None, "valid_to": None},
                          "2024-01-01", "2025-01-01") == "unknown",
          "overlaps: документ без дат → unknown")


def test_live_corpus() -> int:
    with tempfile.TemporaryDirectory(prefix="ragraf-period-",
                                     ignore_cleanup_errors=True) as tmp:
        base = pathlib.Path(tmp)
        (base / "policy-2024.md").write_text(POLICY_OLD, encoding="utf-8")
        (base / "policy-2025.md").write_text(POLICY_NEW, encoding="utf-8")
        (base / "notes.md").write_text(NOTES, encoding="utf-8")
        (base / "mod.py").write_text(CODE, encoding="utf-8")
        # ещё пара файлов кода, чтобы init признал проект (>= 3 файлов кода)
        (base / "mod2.py").write_text("def p2():\n    return 2\n", encoding="utf-8")
        (base / "mod3.py").write_text("def p3():\n    return 3\n", encoding="utf-8")
        config = base / "corpus.yaml"
        init = run(["init", str(base), "--name", "periodfilter", "--config", str(config)])
        check(init.returncode == 0, "init выполнен", init.stderr[-300:])
        index = run(["-p", str(config), "index", "--no-vectors"])
        check(index.returncode == 0, "index выполнен",
              (index.stderr or index.stdout)[-500:])
        if index.returncode != 0:
            return 1

        print("\n=== Период «за 2024 год» ===")
        past = as_json(run(["--json", "-p", str(config), "query", "doc_search",
                            "MARKER-PERIOD за 2024 год", "--limit", "10"]))
        res = past.get("result") or {}
        hits = res.get("hits") or []
        paths = {str(h.get("path")) for h in hits}
        check("policy-2024.md" in paths and "policy-2025.md" not in paths,
              "за 2024 год: старая редакция вошла, новая отсечена", str(paths))
        per = res.get("period") or {}
        check(per.get("found") is True and per.get("kind") == "year"
              and per.get("from") == "2024-01-01" and per.get("to") == "2025-01-01",
              "period в ответе: год 2024", str(per))
        check(int(per.get("filtered_out") or 0) >= 1,
              "filtered_out называет отсечённые вне периода", str(per))
        note_hits = [h for h in hits if h.get("path") == "notes.md"]
        check(bool(note_hits) and note_hits[0].get("period_unknown") is True,
              "документ без дат остался с period_unknown=True", str(note_hits[:1]))
        check(int(per.get("unknown") or 0) >= 1, "period.unknown посчитан", str(per))
        check(any("период из вопроса" in str(x) for x in past.get("limits") or []),
              "limits называет период", str(past.get("limits"))[-200:])

        print("\n=== Период «в 2025 году» ===")
        cur = as_json(run(["--json", "-p", str(config), "query", "doc_search",
                           "MARKER-PERIOD в 2025 году", "--limit", "10"]))
        cur_hits = (cur.get("result") or {}).get("hits") or []
        cur_paths = {str(h.get("path")) for h in cur_hits}
        check("policy-2025.md" in cur_paths and "policy-2024.md" not in cur_paths,
              "в 2025 году: новая редакция вошла, старая отсечена", str(cur_paths))

        print("\n=== Без периода — прежнее поведение ===")
        plain = as_json(run(["--json", "-p", str(config), "query", "doc_search",
                             "MARKER-PERIOD", "--limit", "10"]))
        plain_res = plain.get("result") or {}
        plain_paths = {str(h.get("path")) for h in plain_res.get("hits") or []}
        check("policy-2025.md" in plain_paths and "policy-2024.md" not in plain_paths,
              "без периода: заменённая редакция скрыта, как раньше", str(plain_paths))
        check("period" not in plain_res, "без периода поле period отсутствует",
              str(plain_res.keys()))
        check(int(plain_res.get("filtered_by_validity") or 0) >= 1,
              "без периода: filtered_by_validity прежний", str(plain_res))

        print("\n=== Явный asof сильнее периода в тексте ===")
        aso = as_json(run(["--json", "-p", str(config), "query", "doc_search",
                           "MARKER-PERIOD за 2024 год", "--limit", "10",
                           "--asof", "2025-06-01"]))
        aso_res = aso.get("result") or {}
        aso_paths = {str(h.get("path")) for h in aso_res.get("hits") or []}
        check("period" not in aso_res, "asof задан — period не применяется",
              str(aso_res.keys()))
        check(aso_res.get("asof") == "2025-06-01" and "policy-2025.md" in aso_paths
              and "policy-2024.md" not in aso_paths,
              "asof 2025-06-01 отдаёт редакцию 2025 года", str(aso_paths))

        print("\n=== «Последняя версия» — сортировка по дате ===")
        latest = as_json(run(["--json", "-p", str(config), "query", "doc_search",
                              "последняя версия MARKER-PERIOD", "--limit", "10",
                              "--include-superseded"]))
        lres = latest.get("result") or {}
        lhits = [h for h in lres.get("hits") or [] if str(h.get("path")).startswith("policy-")]
        check((lres.get("period") or {}).get("latest") is True,
              "period.latest=true", str(lres.get("period")))
        check(bool(lhits) and lhits[0].get("path") == "policy-2025.md"
              and any(h.get("path") == "policy-2024.md" for h in lhits),
              "последняя версия: новая редакция выше старой", str([h.get("path") for h in lhits]))
    return 0


def main() -> int:
    print(__doc__.splitlines()[0])
    test_parse_and_overlaps()
    print("\n=== Живой temp-корпус ===")
    test_live_corpus()
    print()
    print("=" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {OK}, провалов: {FAIL}")
    print("=" * 70)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
