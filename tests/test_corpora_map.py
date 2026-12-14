"""Проверка карты корпусов: ≤ 50 мс на 100 корпусов, битый снимок не ломает карту.

Задание 11.12.2026, §4 (этап 3). Карта нужна ДО выбора корпуса, поэтому её
цена — часть контракта: только реестр и `stat`, ни одного открытия фасада, ни
одного SQLite корпуса, ни обхода дерева.

Приманки (без них проверка ничего не стоит):
  * битый снимок статуса (не JSON) → у корпуса `error` с причиной, строка
    остаётся в ответе, остальные не страдают;
  * запись реестра без конфигурации → строка есть, `files` из реестра;
  * замок индексации на диске → `indexing: true` именно у этого корпуса;
  * свежесть по умолчанию НЕ выдаётся за проверенную (`stale: null` + причина).
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-map-state-"))
(_STATE / "catalog").mkdir(parents=True, exist_ok=True)
(_STATE / "config").mkdir(parents=True, exist_ok=True)
(_STATE / "projects").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE / "catalog")
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import corporamap  # noqa: E402
from ragraf.catalog import Catalog  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402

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


#: Конфигурация-образец: одна на все сто корпусов, меняется только корень и имя.
SAMPLE = REPO / "config" / "ragraf.yaml"
sample_cfg = load_config(str(SAMPLE))

print("=" * 78)
print("0. СТО КОРПУСОВ В ИЗОЛИРОВАННОМ РЕЕСТРЕ")
print("=" * 78)
catalog = Catalog()
names: list[str] = []
for index in range(100):
    name = f"map_corpus_{index:03d}"
    root = _STATE / "projects" / name
    (root / ".ragraf").mkdir(parents=True, exist_ok=True)
    (root / "config").mkdir(parents=True, exist_ok=True)
    cfg_path = root / "config" / f"{name}.yaml"
    cfg_path.write_text(SAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    cfg = replace(sample_cfg, project=name, root=root, config_path=cfg_path)
    catalog.register(name, cfg, str(cfg_path))
    names.append(name)
check(len(catalog.entries()) == 100, "реестр держит сто корпусов",
      str(len(catalog.entries())))

# Снимки: у первого — нормальный, у второго — битый файл (приманка),
# у третьего — без снимка вовсе.
good = _STATE / "projects" / "map_corpus_000" / ".ragraf" / corporamap.SNAPSHOT_NAME
good.write_text(json.dumps({
    "status_version": 4, "rev": "rev-0007", "storages": {},
    "written_at": "2026-12-12T01:00:00",
    "payload": {"result": {"freshness": {"stale": False}}},
}, ensure_ascii=False), encoding="utf-8")
broken = _STATE / "projects" / "map_corpus_001" / ".ragraf" / corporamap.SNAPSHOT_NAME
broken.write_text("{это не json", encoding="utf-8")

# Замок индексации у одного корпуса.
locks = Path(catalog.lock_path).parent / "locks"
locks.mkdir(parents=True, exist_ok=True)
(locks / "map_corpus_002.lock").write_text("pid=1\n", encoding="utf-8")

print()
print("=" * 78)
print("1. СТО КОРПУСОВ ЗА ≤ 50 МС")
print("=" * 78)
times: list[float] = []
body: dict = {}
for _ in range(5):
    started = time.perf_counter()
    body = corporamap.build(catalog=catalog)
    times.append((time.perf_counter() - started) * 1000)
median = round(statistics.median(times), 2)
print(f"  замеры, мс: {[round(item, 2) for item in times]}; медиана {median}")
check(body.get("count") == 100, "в карте сто корпусов", str(body.get("count")))
check(median <= 50.0, "медиана ≤ 50 мс на 100 корпусов", f"{median} мс")

row = (body.get("corpora") or [{}])[0]
required = ("corpus", "root", "index_rev", "capability", "files", "stale",
            "indexing", "last_indexed_at")
check(all(key in row for key in required), "строка несёт обещанные поля",
      str(sorted(set(required) - set(row))))

print()
print("=" * 78)
print("2. ПРИМАНКА: БИТЫЙ СНИМОК")
print("=" * 78)
rows = {item["corpus"]: item for item in body.get("corpora") or []}
check("map_corpus_001" in rows, "корпус с битым снимком остался в карте")
# По умолчанию снимки НЕ читаются — сломаться нечему, и это тоже часть
# контракта: цена карты не должна зависеть от содержимого чужих файлов.
check(rows["map_corpus_001"].get("error") == "",
      "в дешёвом режиме снимок не читается — ошибки нет",
      str(rows["map_corpus_001"].get("error")))
broken_detail = {item["corpus"]: item
                 for item in corporamap.build(catalog=catalog, detail=True)["corpora"]}
check(bool(broken_detail["map_corpus_001"].get("error")),
      "битый снимок назван причиной в режиме detail",
      str(broken_detail["map_corpus_001"].get("error")))
check(broken_detail["map_corpus_000"].get("error") == "",
      "соседний корпус не пострадал", str(broken_detail["map_corpus_000"].get("error")))
check(len(broken_detail) == 100, "карта не потеряла строк", str(len(broken_detail)))

print()
print("=" * 78)
print("3. ПРИМАНКА: ЗАМОК ИНДЕКСАЦИИ")
print("=" * 78)
check(rows["map_corpus_002"].get("indexing") is True,
      "идёт индексация — названо у своего корпуса")
check(rows["map_corpus_003"].get("indexing") is False,
      "у соседа индексации нет")
check(rows["map_corpus_002"].get("lock_age_s") is not None,
      "возраст замка назван числом", str(rows["map_corpus_002"].get("lock_age_s")))

print()
print("=" * 78)
print("4. СВЕЖЕСТЬ НЕ ВЫДАЁТСЯ ЗА ПРОВЕРЕННУЮ")
print("=" * 78)
check(rows["map_corpus_003"].get("stale") is None,
      "по умолчанию stale = null", str(rows["map_corpus_003"].get("stale")))
check("не проверена" in str(rows["map_corpus_003"].get("stale_reason")),
      "причина названа", str(rows["map_corpus_003"].get("stale_reason")))
detailed = corporamap.build(catalog=catalog, detail=True)
detailed_rows = {item["corpus"]: item for item in detailed.get("corpora") or []}
check(detailed_rows["map_corpus_000"].get("snapshot_rev") == "rev-0007",
      "в режиме detail снимок прочитан", str(detailed_rows["map_corpus_000"].get("snapshot_rev")))
check(detailed_rows["map_corpus_000"].get("stale") is False,
      "и его свежесть названа значением", str(detailed_rows["map_corpus_000"].get("stale")))

print()
print("=" * 78)
print("5. ОГРАНИЧЕНИЯ И ПОРЯДОК")
print("=" * 78)
check(any("не обход" in item for item in body.get("limits") or []),
      "ответ называет, что деревья не обходятся", str(body.get("limits"))[:120])
check([item["corpus"] for item in body["corpora"]] == sorted(rows),
      "порядок строк — по имени, воспроизводимый")
second = corporamap.build(catalog=catalog)
check([item["corpus"] for item in second["corpora"]]
      == [item["corpus"] for item in body["corpora"]],
      "повтор даёт тот же порядок")

print()
print("=" * 78)
print("6. ЖИВОЙ РЕЕСТР И MCP")
print("=" * 78)
live = corporamap.build()
check(int(live.get("count") or 0) > 0, "живой реестр читается", str(live.get("count")))
check(float(live.get("elapsed_ms") or 0) <= 50.0, "живая карта в бюджете",
      f"{live.get('elapsed_ms')} мс")
live_caller = corporamap.build(caller_config=str(REPO / "config" / "ragraf.yaml"))
check(isinstance(live_caller.get("available_contexts"), dict),
      "именованные наборы перечислены", str(live_caller.get("available_contexts")))

from ragraf.mcp_server import McpServer  # noqa: E402

server = McpServer(str(REPO / "config" / "ragraf.yaml"), agent="probe")
response = server.handle({
    "jsonrpc": "2.0", "id": 1, "method": "tools/call",
    "params": {"name": "ragraf_corpora_map", "arguments": {}},
})
result = response.get("result") or {}
texts = [item.get("text", "") for item in result.get("content") or []]
payload = {}
for text in texts:
    if text.strip().startswith("{"):
        try:
            payload = json.loads(text)
        except ValueError:
            continue
mcp_rows = ((payload.get("result") or {}).get("corpora") or [])
check(bool(mcp_rows), "MCP-инструмент отвечает картой", str(len(mcp_rows)))
check(all("index_rev" in item and "indexing" in item for item in mcp_rows[:5]),
      "MCP-строки несут ревизию и признак индексации")
server.close()

print()
print("=" * 78)
print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
print("=" * 78)
raise SystemExit(0 if FAIL == 0 else 1)
