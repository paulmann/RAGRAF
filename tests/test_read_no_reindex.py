"""W1: чтение не пересобирает индекс, но называет устаревание.

ЗАМЕР 30.11.2026 (`_ab/COMPARE.md`, корпус CONBAT): `task_set` — 25,6 с,
`symbol` — 36,5 с, девять пересборок (rev-0003 → rev-0012) за девять минут
работы агента. Причина: сторож при читающем вызове запускал переиндексацию ДО
ответа. Здесь закрепляется ПРОТИВОПОЛОЖНОЕ свойство:

  * читающий вызов не меняет `rev.json` и не двигает ревизию;
  * устаревание при этом НЕ скрывается: `stale: true` + причина в тексте;
  * пересбор выполняет явная команда (`--reindex-on-stale`, `ensure`);
  * `ensure` по-прежнему пересобирает и пишет прогон.

Проверка самостоятельная (`python tests/test_read_no_reindex.py`), состояние
реестра уводится в песочницу до импорта модулей.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-w1-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests" / "fixtures"))

from probe_corpus import finish, index_project, make_project, run_json  # noqa: E402
from probe_corpus import counter  # noqa: E402

FILES = {
    "src/alpha.py": "def probe_alpha(x):\n    return x\n\n\ndef probe_beta():\n    return probe_alpha(2)\n",
    "src/beta.py": "def probe_gamma():\n    return 3\n",
    # Третий файл нужен порогу "проект — это как минимум 3 файла кода":
    # без него `ensure` отвечает `not_a_project`, и проверка не начинает работу.
    "src/gamma.py": "def probe_delta():\n    return 5\n",
}


def rev_bytes(cfg: str) -> bytes:
    """Содержимое `rev.json` корпуса: по нему видно, менялась ли ревизия."""
    from ragraf import config as config_mod

    return Path(config_mod.load(cfg).rev_file).read_bytes()


def main() -> int:
    state, check = counter()
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_w1_"))
    try:
        root = make_project(tmp, FILES)
        cfg, outcome = index_project(root)
        check(bool(cfg), "корпус заведён и проиндексирован", str(outcome))
        if not cfg:
            return finish(state)

        print("\n=== 1. Свежий корпус: чтение отвечает и не пересобирает ===")
        before = rev_bytes(cfg)
        t0 = time.perf_counter()
        data = run_json(["-p", cfg, "query", "symbol", "--name", "probe_alpha"])
        seconds = time.perf_counter() - t0
        check(data.get("found") is True, "символ найден на свежем индексе",
              str(data.get("error") or data)[:200])
        check(not data.get("stale"), "свежий индекс не помечен устаревшим",
              str(data.get("stale_reason")))
        check(rev_bytes(cfg) == before, "вызов не изменил rev.json")
        print(f"  время вызова: {seconds * 1000:.0f} мс")

        print("\n=== 2. Правка файла: чтение НЕ пересобирает, но помечает stale ===")
        (root / "src" / "beta.py").write_text("def probe_gamma():\n    return 4\n",
                                              encoding="utf-8", newline="\n")
        before = rev_bytes(cfg)
        data = run_json(["-p", cfg, "query", "symbol", "--name", "probe_gamma"])
        check(rev_bytes(cfg) == before,
              "после правки читающий вызов ревизию НЕ сменил",
              "rev.json изменился — сторож пересобрал индекс на чтении")
        check(data.get("stale") is True, "ответ помечен `stale: true`",
              str(data.get("stale")))
        check(bool(data.get("stale_reason")), "причина устаревания названа",
              str(data.get("stale_reason")))
        human = run_json(["-p", cfg, "query", "symbol", "--name", "probe_gamma"])
        check(human.get("found") is True,
              "ответ по отставшему индексу всё равно отдан (не отказ)")

        print("\n=== 3. Явная команда пересобирает: --reindex-on-stale ===")
        before = rev_bytes(cfg)
        data = run_json(["-p", cfg, "query", "symbol", "--name", "probe_gamma",
                         "--reindex-on-stale"])
        after = rev_bytes(cfg)
        check(after != before, "флаг --reindex-on-stale сменил ревизию",
              "rev.json тот же: пересбор не выполнен")
        check(not data.get("stale"), "после пересбора ответ не помечен stale",
              str(data.get("stale_reason")))

        print("\n=== 4. ensure пересобирает и пишет прогон в реестр ===")
        (root / "src" / "alpha.py").write_text(
            "def probe_alpha(x):\n    return x + 1\n", encoding="utf-8", newline="\n")
        from ragraf import ensure as ensure_mod

        out = ensure_mod.ensure(root, create=False, index=True, force_reindex=True)
        check(out.status in ("reindexed", "actual"), "ensure не падает", out.status)
        check(out.status == "reindexed", "ensure пересобрал отставший индекс", out.status)
        from ragraf.catalog import Catalog

        entry = Catalog().get(out.category)
        check(entry is not None, "корпус есть в реестре", str(out.category))
        if entry is not None and entry.runs:
            last = entry.runs[0]
            trigger = last.get("trigger") if isinstance(last, dict) else getattr(last, "trigger", None)
            check(bool(trigger), "прогон записан в реестр", f"trigger={trigger!r}")
    finally:
        try:
            from ragraf.catalog import Catalog

            catalog = Catalog()
            data = catalog.load()
            for name, raw in list(data.get("entries", {}).items()):
                if "ragraf_w1_" in str(raw.get("root", "")):
                    data["entries"].pop(name, None)
            catalog.save()
        except Exception:  # noqa: BLE001 — уборка не должна скрывать итог
            pass
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)
    return finish(state)


if __name__ == "__main__":
    raise SystemExit(main())
