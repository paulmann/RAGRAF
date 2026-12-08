"""W7: измеритель внутри инструмента — журнал `RAGRAF_MEASURE`.

ЗАМЕР 30.11.2026 (`_ab/COMPARE.md`): журнал руки A содержал 16 записей — ни
одного `rg`, ни одной сборки, ни одного прогона тестов; журнал руки B — 51.
Стоимость обеих считалась по разным правилам, и сводки расходились с журналами
в четырёх полях.

Свойства, которые здесь держатся:
  * пять вызовов дают пять записей, у каждой все поля схемы;
  * `tokens` посчитаны по ФАКТИЧЕСКОМУ выводу и способ назван (`tokens_method`);
  * `phase` и `query_id` переносятся от вызова к записи;
  * без `RAGRAF_MEASURE` журнал не пишется и ничего не ломается.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-w7-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests" / "fixtures"))

from probe_corpus import counter, finish, index_project, make_project, run_cli  # noqa: E402

FIELDS = ("ts", "op", "args_digest", "chars", "tokens", "tokens_method", "ms",
          "found", "stale", "rev", "exit_code", "phase", "query_id")

FILES = {
    "src/alpha.py": "def probe_alpha(x):\n    return x\n",
    "src/beta.py": "def probe_beta():\n    return probe_alpha(1)\n",
    "src/gamma.py": "def probe_gamma():\n    return 3\n",
}


def read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def main() -> int:
    state, check = counter()
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_w7_"))
    journal = tmp / "measure.jsonl"
    try:
        root = make_project(tmp, FILES)
        cfg, outcome = index_project(root)
        check(bool(cfg), "корпус проиндексирован", str(outcome))
        if not cfg:
            return finish(state)

        print("=== 1. Пять вызовов — пять записей ===")
        os.environ["RAGRAF_MEASURE"] = str(journal)
        calls = [
            ["-p", cfg, "query", "symbol", "--name", "probe_alpha",
             "--phase", "s1", "--query-id", "q1"],
            ["-p", cfg, "query", "search", "probe", "--phase", "s1", "--query-id", "q1"],
            ["-p", cfg, "query", "callers", "--name", "probe_alpha",
             "--phase", "s1", "--query-id", "q2"],
            ["-p", cfg, "query", "grep", "--grep", "probe_", "--phase", "s2",
             "--query-id", "q3"],
            ["-p", cfg, "query", "symbol", "--name", "нет_такого_символа",
             "--phase", "s2", "--query-id", "q3"],
        ]
        for args in calls:
            done = run_cli(args)
            check(done.returncode in (0, 3), f"вызов {args[2]} завершён без падения",
                  f"{done.returncode}: {done.stderr[-200:]}")

        entries = read(journal)
        check(len(entries) == 5, "в журнале ровно 5 записей", str(len(entries)))
        missing = [f for f in FIELDS if any(f not in e for e in entries)]
        check(not missing, "все поля схемы на месте", str(missing))
        check(all(e["op"] for e in entries), "операция названа в каждой записи")
        check({e["phase"] for e in entries} == {"s1", "s2"},
              "фазы перенесены", str({e["phase"] for e in entries}))
        check({e["query_id"] for e in entries} == {"q1", "q2", "q3"},
              "метки вопросов перенесены", str({e["query_id"] for e in entries}))
        check(all(e["tokens"] > 0 for e in entries), "токены посчитаны",
              str([e["tokens"] for e in entries]))
        check(all(e["tokens_method"] in ("tiktoken:o200k_base", "approx:chars/4")
                  for e in entries),
              "способ подсчёта назван у каждой записи",
              str({e["tokens_method"] for e in entries}))
        check(all(e["chars"] >= e["tokens"] for e in entries),
              "символов не меньше, чем токенов",
              str([(e["chars"], e["tokens"]) for e in entries]))

        print("\n=== 2. Непустой и пустой ответ различимы ===")
        found = [e for e in entries if e["op"] == "symbol" and e["found"]]
        missed = [e for e in entries if e["op"] == "symbol" and not e["found"]]
        check(bool(found), "найденный символ отмечен found=true")
        check(bool(missed), "ненайденный символ отмечен found=false")

        print("\n=== 3. Без переменной журнал не пишется ===")
        os.environ.pop("RAGRAF_MEASURE", None)
        before = journal.read_text(encoding="utf-8")
        done = run_cli(["-p", cfg, "query", "symbol", "--name", "probe_alpha"])
        check(done.returncode == 0, "вызов без замера работает", done.stderr[-200:])
        check(journal.read_text(encoding="utf-8") == before,
              "запись не добавилась без RAGRAF_MEASURE")
    finally:
        os.environ.pop("RAGRAF_MEASURE", None)
        try:
            from ragraf.catalog import Catalog

            catalog = Catalog()
            data = catalog.load()
            for name, raw in list(data.get("entries", {}).items()):
                if "ragraf_w7_" in str(raw.get("root", "")):
                    data["entries"].pop(name, None)
            catalog.save()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)
    return finish(state)


if __name__ == "__main__":
    raise SystemExit(main())
