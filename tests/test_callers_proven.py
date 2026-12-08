"""W5: `callers` без CPG не притворяется ответом.

ЗАМЕР 30.11.2026 (корпус CONBAT): `callers` ответил `stated=0`, `derived=20`,
достоверность 0,4 — всё в ОДНОМ ответе. Читается это как «вызывают 20 мест»,
хотя доказать нельзя ни одной связи: все двадцать — вывод по имени, а граф
свойств кода не строился.

Свойства, которые здесь держатся:
  * ответ несёт `proven`, `cpg` и `proven_reason`;
  * без CPG `proven` ЛОЖНО всегда, даже если все рёбра помечены `stated`:
    «разбор нашёл обращение» и «связь подтверждена» — разные утверждения;
  * `stated` и `derived` лежат отдельными блоками;
  * `--hard` на таком ответе пуст и это НЕ ошибка (код 0, found=false).
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-w5-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests" / "fixtures"))

from probe_corpus import counter, finish, index_project, make_project, run_cli, run_json  # noqa: E402

FILES = {
    "src/one.py": "def target_fn(x):\n    return x\n\n\ndef caller_fn():\n    return target_fn(1)\n",
    "src/two.py": "def other_fn():\n    return 2\n",
    "src/three.py": "def third_fn():\n    return 3\n",
}


def main() -> int:
    state, check = counter()
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_w5_"))
    try:
        print("=== 1. Вердикт как функция: четыре случая ===")
        from ragraf.facade import callers_verdict

        no_cpg = callers_verdict(0, 20, cpg_used=False)
        check(no_cpg["proven"] is False, "без CPG и с выводами — не доказано")
        check(no_cpg["cpg"] == "none", "cpg назван `none`", no_cpg["cpg"])
        check("не доказательство" in no_cpg["proven_reason"],
              "причина называет отсутствие CPG", no_cpg["proven_reason"])

        stated_only_no_cpg = callers_verdict(3, 0, cpg_used=False)
        check(stated_only_no_cpg["proven"] is False,
              "без CPG даже все `stated` не дают «доказано»",
              str(stated_only_no_cpg))

        with_cpg = callers_verdict(3, 0, cpg_used=True)
        check(with_cpg["proven"] is True, "с CPG и без выводов — доказано",
              str(with_cpg))
        check(with_cpg["cpg"] == "used", "cpg назван `used`")

        mixed = callers_verdict(3, 2, cpg_used=True)
        check(mixed["proven"] is False, "смесь stated и derived — не доказано")
        check("--hard" in mixed["proven_reason"],
              "причина подсказывает `--hard`", mixed["proven_reason"])

        by_name = callers_verdict(2, 0, cpg_used=True, name_links=1)
        check(by_name["proven"] is False,
              "обращение к имени без привязки снимает доказанность",
              str(by_name))

        print("\n=== 2. Ответ операции несёт вердикт ===")
        root = make_project(tmp, FILES)
        cfg, outcome = index_project(root, joern=False)
        check(bool(cfg), "корпус проиндексирован", str(outcome))
        if cfg:
            data = run_json(["-p", cfg, "query", "callers", "--name", "target_fn"])
            result = data.get("result") or {}
            check("proven" in result, "в ответе есть `proven`", str(result)[:200])
            check("cpg" in result, "в ответе есть `cpg`")
            check(result.get("proven") is False,
                  "на корпусе без CPG `proven` = false", str(result.get("proven")))
            check(result.get("cpg") == "none", "`cpg` = none", str(result.get("cpg")))
            check(isinstance(result.get("stated"), int) and isinstance(result.get("derived"), int),
                  "`stated` и `derived` — отдельные числа",
                  f"{result.get('stated')!r}/{result.get('derived')!r}")
            limits = " ".join(data.get("limits") or [])
            check("CPG" in limits, "причина названа в ограничениях ответа", limits[:200])

            print("\n=== 3. --hard отдаёт только `stated` и не притворяется доказанным ===")
            hard = run_json(["-p", cfg, "query", "callers", "--name", "target_fn", "--hard"])
            check(hard.get("error") in (None, ""), "ошибки нет", str(hard.get("error")))
            items = (hard.get("result") or {}).get("items") or []
            check(all(item.get("provenance") == "stated" for item in items),
                  "в `--hard` только подтверждённые разбором связи",
                  str([item.get("provenance") for item in items]))
            # Даже с непустым `--hard` вердикт остаётся `proven: false`: без CPG
            # `stated` — это «разбор нашёл обращение», а не «связь подтверждена».
            check((hard.get("result") or {}).get("proven") is False,
                  "без CPG `--hard` не объявляет ответ доказанным",
                  str((hard.get("result") or {}).get("proven")))
            done = run_cli(["-p", cfg, "query", "callers", "--name", "target_fn", "--hard"])
            check(done.returncode == 0, "код возврата 0 (пустота — не отказ)",
                  f"{done.returncode}: {done.stderr[-200:]}")
    finally:
        try:
            from ragraf.catalog import Catalog

            catalog = Catalog()
            data = catalog.load()
            for name, raw in list(data.get("entries", {}).items()):
                if "ragraf_w5_" in str(raw.get("root", "")):
                    data["entries"].pop(name, None)
            catalog.save()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)
    return finish(state)


if __name__ == "__main__":
    raise SystemExit(main())
