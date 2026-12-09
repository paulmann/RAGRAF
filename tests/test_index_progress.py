"""Прогресс переиндексации: агент видит стадию, файлы и процент.

Что закрепляется
    1. Индексатор пишет `progress.json` и ЗАКРЫВАЕТ его (`finished=true`,
       100 %, elapsed) — иначе «идёт» не отличить от «зависло навсегда».
    2. `index_status` отдаёт блок `progress` и признак `live`: цифры прошлого
       прогона не выдаются за текущие.
    3. Строка `status` в CLI называет стадию, файлы, процент и остаток.
    4. Живой прогресс не попадает в кэш-снимок статуса (он меняется ежесекундно).

Запуск: python tests/test_index_progress.py
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests" / "fixtures"))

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


TMP = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-progress-"))
(TMP / "catalog").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_CATALOG_DIR"] = str(TMP / "catalog")
os.environ["RAGRAF_HOME"] = str(TMP / "home")
os.environ["RAGRAF_CONFIG_DIR"] = str(TMP / "config")

from probe_corpus import index_project, make_project  # noqa: E402

from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

ROOT = make_project(TMP, {
    "src/a.php": "<?php\nfunction alpha_one() { return beta_two(); }\n",
    "src/b.php": "<?php\nfunction beta_two() { return 2; }\n",
    "src/c.php": "<?php\nfunction gamma_three() { return 3; }\n",
})
cfg_path, _report = index_project(ROOT, joern=False)
check(bool(cfg_path), "корпус проиндексирован", str(_report))
cfg = load_config(cfg_path)
facade = Facade(cfg, tool="probe", telemetry=False, watch=False)

print("=" * 78)
print("1. ФАЙЛ ПРОГРЕССА ПОСЛЕ ПРОГОНА")
print("=" * 78)

progress_path = pathlib.Path(cfg.index_dir) / "progress.json"
check(progress_path.exists(), "progress.json создан", str(progress_path))
data = json.loads(progress_path.read_text(encoding="utf-8"))
check(data.get("finished") is True, "прогон помечен завершённым", str(data.get("finished")))
check(data.get("percent") == 100.0, "процент 100", str(data.get("percent")))
check(int(data.get("files_total") or 0) >= 3, "всего файлов названо",
      str(data.get("files_total")))
check(int(data.get("files_done") or 0) == int(data.get("files_total") or 0),
      "сделано столько же, сколько всего", f"{data.get('files_done')}/{data.get('files_total')}")
check(data.get("stage") == "seal", "последняя стадия названа", str(data.get("stage")))
check(float(data.get("elapsed_sec") or 0) > 0, "время прогона названо",
      str(data.get("elapsed_sec")))
check(int(data.get("pid") or 0) > 0, "pid записан", str(data.get("pid")))

print("=" * 78)
print("2. СТАТУС ОТДАЁТ ПРОГРЕСС И РАЗЛИЧАЕТ ЖИВОЙ/ПРОШЛЫЙ")
print("=" * 78)

status = facade.op_index_status()
prog = (status.get("result") or {}).get("progress") or {}
check(bool(prog), "index_status вернул блок progress", str(list(status.keys()))[:120])
check(prog.get("finished") is True, "в статусе видно, что прогон завершён", str(prog.get("finished")))
check(prog.get("live") is False, "завершённый прогон не назван живым")

# Синтетический «живой» прогон: тот же файл, но pid наш и finished=false.
live = dict(data)
live.update({"finished": False, "pid": os.getpid(), "percent": 42.0,
             "files_done": 2, "files_total": 5, "stage": "ast",
             "eta_sec": 7.5, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
progress_path.write_text(json.dumps(live, ensure_ascii=False), encoding="utf-8")
status2 = facade.op_index_status()
prog2 = (status2.get("result") or {}).get("progress") or {}
check(prog2.get("live") is True, "живой прогон назван живым", str(prog2.get("live")))
check(prog2.get("percent") == 42.0, "процент живого прогона передан", str(prog2.get("percent")))
check(prog2.get("files_done") == 2 and prog2.get("files_total") == 5,
      "файлы живого прогона переданы",
      f"{prog2.get('files_done')}/{prog2.get('files_total')}")

# Мёртвый pid не должен выглядеть живым.
dead = dict(live)
dead["pid"] = 999999
progress_path.write_text(json.dumps(dead, ensure_ascii=False), encoding="utf-8")
prog3 = (facade.op_index_status().get("result") or {}).get("progress") or {}
check(prog3.get("live") is False, "мёртвый pid не считается живым", str(prog3.get("live")))

print("=" * 78)
print("3. СТРОКА CLI")
print("=" * 78)

from ragraf import cli  # noqa: E402

text = cli._index_status_line({"progress": {"stage": "ast", "files_done": 740,
                                            "files_total": 1698, "percent": 43.6,
                                            "eta_sec": 12.4, "live": True}})
check("ast" in text and "740/1698" in text and "43.6%" in text and "осталось" in text,
      "строка называет стадию, файлы, процент и остаток", text)
text2 = cli._index_status_line({"progress": {"stage": "seal", "finished": True,
                                             "percent": 100.0, "elapsed_sec": 52.4}})
check("завершён" in text2, "завершённый прогон назван", text2)

print()
print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
raise SystemExit(0 if FAIL == 0 else 1)
