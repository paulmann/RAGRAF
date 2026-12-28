"""Проверка: снимок `index_status` переживает запись телеметрии, а живая часть — свежая.

Измеренный дефект (11.12.2026, задание много-корпусного режима §2). Отпечаток
снимка включал `control.sqlite` и его `-wal`, а телеметрия пишет в
`control.sqlite` на КАЖДЫЙ вызов (`usage_call`). Следствие: снимок не
признавался годным ни разу — второй `index_status` стоил 3 660 мс вместо
4,6 мс без телеметрии, и карта ста корпусов стоила бы семь минут.

Свойство, которое проверяется: изменчивая часть `control` (размер файла, журнал
качества, сводка расхождений) считается ЖИВЬЁМ при каждом ответе, а снимок
обесценивает только то, что меняет сам индекс (`graph`, `lexvec` и их `-wal`).

Приманки (без них проверка ничего не стоит):
  * подмена сохранённых значений в снимке → ответ показывает ЖИВЫЕ, а не прошлые;
  * запись в `drift_entry` после снимка → она видна в ответе;
  * запись в `quality_run` после снимка → число прогонов выросло;
  * подмена ревизии в снимке → полный пересчёт, а не выдача чужого;
  * правка `graph.sqlite` (mtime/размер) → полный пересчёт.

Корпус — временный: живые корпуса не читаются и не меняются.
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import tempfile
import time
import uuid
from pathlib import Path

# Состояние прогона — в свой каталог ДО импорта модулей: реестр и конфигурации
# пишутся туда, а не в живой `catalog/` и `config/` проекта.
_STATE = Path(tempfile.mkdtemp(prefix="ragraf-status-state-"))
(_STATE / "catalog").mkdir(parents=True, exist_ok=True)
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE / "catalog")
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import ensure as ensure_mod  # noqa: E402
from ragraf.config import load  # noqa: E402
from ragraf.facade import STATUS_SNAPSHOT_VERSION, Facade  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def make_corpus() -> Path:
    root = _STATE / "corpus"
    root.mkdir(parents=True, exist_ok=True)
    (root / ".gitignore").write_text("probe\n", encoding="utf-8")
    (root / "alpha.py").write_text(
        "def alpha(x):\n    return x + 1\n\n\ndef beta(y):\n    return alpha(y)\n",
        encoding="utf-8")
    (root / "gamma.py").write_text(
        "from alpha import beta\n\n\ndef gamma(z):\n    return beta(z)\n",
        encoding="utf-8")
    (root / "README.md").write_text("# проба\n\nКорпус для проверки снимка статуса.\n",
                                    encoding="utf-8")
    return root


print("=" * 78)
print("0. ПОДГОТОВКА ВРЕМЕННОГО КОРПУСА")
print("=" * 78)
root = make_corpus()
outcome = ensure_mod.ensure(root, create=True, index=True)
print(f"  статус: {outcome.status}, ревизия: {outcome.rev_id}, конфиг: {outcome.config}")
check(outcome.status in ("created", "actual") and bool(outcome.rev_id),
      "корпус создан и проиндексирован", f"{outcome.status}: {outcome.reason}")
cfg = load(str(outcome.config))
rev = str(outcome.rev_id)

snapshot_path = Path(cfg.index_dir) / "index_status_snapshot.json"
snapshot_path.unlink(missing_ok=True)

#: Телеметрия ВКЛЮЧЕНА намеренно: именно её запись обесценивала снимок.
facade = Facade(cfg, tool="dev", watch=False, telemetry=True)

print()
print("=" * 78)
print("1. ВТОРОЙ ВЫЗОВ ИДЁТ ИЗ СНИМКА И УКЛАДЫВАЕТСЯ В 5 МС")
print("=" * 78)
full = facade.op_index_status()
check(full.get("source") != "snapshot", "первый вызов — полный расчёт",
      f"source={full.get('source')!r}")

timings: list[float] = []
cached: dict = {}
for _ in range(5):
    started = time.perf_counter()
    cached = facade.op_index_status()
    timings.append((time.perf_counter() - started) * 1000)
median_ms = round(statistics.median(timings), 2)
print(f"  замеры, мс: {[round(t, 2) for t in timings]}; медиана {median_ms}")
check(cached.get("source") == "snapshot", "второй вызов отдан снимком",
      f"source={cached.get('source')!r}")
check(bool(cached.get("snapshot_at")), "снимок называет время", str(cached.get("snapshot_at")))
check(median_ms <= 5.0, "медиана второго вызова ≤ 5 мс при включённой телеметрии",
      f"медиана {median_ms} мс")
check(cached.get("live") == ["drift", "quality.journal", "storage.stores.control",
                             "embedding"],
      "ответ называет, что обновлено живьём", str(cached.get("live")))

# Состав ответа тот же, что у полного расчёта: снимок — ускорение, а не другой ответ.
full_keys = set(full.get("result") or {})
cached_keys = set(cached.get("result") or {})
check(full_keys == cached_keys, "состав блоков ответа совпадает с полным расчётом",
      f"разница: {sorted(full_keys ^ cached_keys)}")

print()
print("=" * 78)
print("2. ЖИВАЯ ЧАСТЬ: ПОДМЕНА В СНИМКЕ НЕ ВИДНА В ОТВЕТЕ")
print("=" * 78)
raw = json.loads(snapshot_path.read_text(encoding="utf-8"))
check(int(raw.get("status_version") or 0) == STATUS_SNAPSHOT_VERSION,
      "снимок записан текущей версией формата", f"version={raw.get('status_version')}")
payload = raw["payload"]
payload["result"]["drift"] = {"files": 999, "symbols": 999, "entries": 999}
payload["result"]["quality"]["journal"]["runs"] = 999
payload["result"]["storage"]["stores"]["control"]["bytes"] = 1
payload["result"]["storage"]["stores"]["control"]["mb"] = 0.0
snapshot_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")

after_tamper = facade.op_index_status()
check(after_tamper.get("source") == "snapshot",
      "снимок с подменённой живой частью остаётся годным (тяжёлая часть цела)")
drift_live = ((after_tamper.get("result") or {}).get("drift") or {})
check(int(drift_live.get("entries") or -1) != 999,
      "сводка расхождений считана живьём, а не взята из снимка", str(drift_live))
journal = ((after_tamper.get("result") or {}).get("quality") or {}).get("journal") or {}
check(int(journal.get("runs") or -1) != 999,
      "журнал качества считан живьём", str(journal))
control_bytes = int(
    (((after_tamper.get("result") or {}).get("storage") or {}).get("stores") or {})
    .get("control", {}).get("bytes") or 0)
check(control_bytes != 1, "размер control.sqlite считан живьём, а не взят из снимка",
      f"bytes={control_bytes}")

print()
print("=" * 78)
print("3. ЗАПИСЬ В CONTROL ПОСЛЕ СНИМКА ВИДНА СРАЗУ")
print("=" * 78)
# Таблицы журнала качества в свежем корпусе ещё нет (она создаётся первым
# прогоном набора качества). Создаём ЕЁ ЖЕ схемой продукта, а не своей копией
# DDL: второй описание разошлось бы с первым молча.
from ragraf import quality as quality_mod  # noqa: E402

facade.control.conn.executescript(quality_mod.QA_DDL)
baseline = facade.op_index_status()
entries_before = int(((baseline.get("result") or {}).get("drift") or {}).get("entries") or 0)
runs_before = int(
    (((baseline.get("result") or {}).get("quality") or {}).get("journal") or {})
    .get("runs") or 0)
stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
facade.control.conn.execute(
    "INSERT INTO drift_entry (index_rev, ts, path, kind, detected_by, dedupe_key)"
    " VALUES (?, ?, ?, ?, ?, ?)",
    (rev, stamp, "probe/live-check.txt", "changed", "test", f"probe-{uuid.uuid4().hex}"))
facade.control.conn.execute(
    "INSERT INTO quality_run (ts, rev_id, capability, project, checks, findings,"
    " problems, label, payload) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
    (stamp, rev, "full", cfg.project, 1, 0, 0, "probe", "{}"))
facade.control.conn.commit()

fresh = facade.op_index_status()
fresh_drift = int(((fresh.get("result") or {}).get("drift") or {}).get("entries") or 0)
fresh_runs = int(
    (((fresh.get("result") or {}).get("quality") or {}).get("journal") or {})
    .get("runs") or 0)
check(fresh.get("source") == "snapshot", "ответ всё ещё со снимка", str(fresh.get("source")))
check(fresh_drift > entries_before,
      "новая запись в drift_entry видна без полного пересчёта",
      f"{entries_before} → {fresh_drift}")
check(fresh_runs == runs_before + 1,
      "новая строка quality_run видна без полного пересчёта",
      f"{runs_before} → {fresh_runs}")

print()
print("=" * 78)
print("4. ТЯЖЁЛАЯ ЧАСТЬ: ЧУЖАЯ РЕВИЗИЯ И ПРАВКА GRAPH ОБЕСЦЕНИВАЮТ СНИМОК")
print("=" * 78)
raw = json.loads(snapshot_path.read_text(encoding="utf-8"))
raw["rev"] = "rev-0000-чужой"
snapshot_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
foreign = facade.op_index_status()
check(foreign.get("source") != "snapshot",
      "снимок чужой ревизии отвергнут (полный пересчёт)", str(foreign.get("source")))
check(str(((foreign.get("result") or {}).get("rev") or {}).get("rev_id")) == rev,
      "ответ называет СВОЮ ревизию, а не чужую")

graph_path = Path(cfg.graph_db)
info = graph_path.stat()
os.utime(graph_path, ns=(info.st_atime_ns, info.st_mtime_ns + 1_000_000_000))
touched = facade.op_index_status()
check(touched.get("source") != "snapshot",
      "правка graph.sqlite обесценила снимок", str(touched.get("source")))

print()
print("=" * 78)
print("5. СНИМОК ПЕРЕЗАПИСАН И СНОВА ГОДЕН")
print("=" * 78)
again = facade.op_index_status()
check(again.get("source") == "snapshot",
      "после полного пересчёта снимок снова отдаётся", str(again.get("source")))
check(int(again.get("status_version") or 0) in (0, STATUS_SNAPSHOT_VERSION),
      "версия формата не сломана", str(again.get("status_version")))

print()
print("=" * 78)
print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
print(f"медиана второго вызова: {median_ms} мс (порог задания 5 мс)")
print("=" * 78)
raise SystemExit(0 if FAIL == 0 else 1)
