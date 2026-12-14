"""Проверка федеративного поиска: RRF, бюджет, изоляция отказов, своя ревизия.

Задание 11.12.2026, §4 (этап 2). Свойства, которые нельзя нарушить молча:
  1. у каждого хита — свой `corpus` и `index_rev` его корпуса, конверт не
     объявляет одну ревизию на всех (`index_rev: null`);
  2. корпус, который не ответил, назван в `not_consulted` с причиной —
     молчаливого пропуска нет;
  3. ошибка одного корпуса не ломает остальные;
  4. порядок при повторе тот же (детерминизм).

Приманки:
  * корпус без индекса — `no_index`, другие отвечают;
  * корпус с расхождением суммы — `stale: true`, и ревизия НЕ меняется
    (чтение не пересобирает чужое);
  * корпус, падающий исключением, — изолирован в своём блоке;
  * бюджет 1 мс — все в `not_consulted`, `budget.exhausted: true`;
  * неизвестное имя — `unknown_corpus`.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-fanout-state-"))
(_STATE / "catalog").mkdir(parents=True, exist_ok=True)
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE / "catalog")
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import ensure as ensure_mod  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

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


def make_project(name: str, marker: str, *, files: int = 3) -> Path:
    root = _STATE / name
    root.mkdir(parents=True, exist_ok=True)
    (root / ".gitignore").write_text("probe\n", encoding="utf-8")
    (root / "core.py").write_text(
        f"def {marker}(value):\n    \"\"\"Маркер корпуса {name}.\"\"\"\n"
        f"    return value * 3\n", encoding="utf-8")
    for extra in range(files - 1):
        (root / f"extra_{extra}.py").write_text(
            f"def helper_{name}_{extra}(value):\n    return {marker}(value) - {extra}\n",
            encoding="utf-8")
    return root


print("=" * 78)
print("0. ЧЕТЫРЕ КОРПУСА: ДВА ЖИВЫХ, ОДИН БЕЗ ИНДЕКСА, ОДИН С РАСХОЖДЕНИЕМ")
print("=" * 78)
alpha_root = make_project("fan_alpha", "alpha_marker")
beta_root = make_project("fan_beta", "beta_marker")
gamma_root = make_project("fan_gamma", "gamma_marker")
empty_root = make_project("fan_empty", "empty_marker")
alpha = ensure_mod.ensure(alpha_root, create=True, index=True)
beta = ensure_mod.ensure(beta_root, create=True, index=True)
gamma = ensure_mod.ensure(gamma_root, create=True, index=True)
empty = ensure_mod.ensure(empty_root, create=True, index=False)
alpha_name = alpha.category or alpha_root.name
beta_name = beta.category or beta_root.name
gamma_name = gamma.category or gamma_root.name
empty_name = empty.category or empty_root.name
print(f"  alpha={alpha.rev_id} beta={beta.rev_id} gamma={gamma.rev_id} empty={empty.rev_id!r}")
check(bool(alpha.rev_id) and bool(beta.rev_id) and bool(gamma.rev_id),
      "три корпуса проиндексированы")
check(not empty.rev_id, "четвёртый корпус оставлен без индекса (приманка)")

# `ensure(index=False)` создаёт конфигурацию, но в реестр корпус не заводит.
# Для приманки «есть в реестре, индекса нет» запись делается той же точкой,
# которой её делает ensure с индексацией — иначе проверка ловила бы не то.
from ragraf.catalog import Catalog  # noqa: E402
from ragraf.config import load as _load_cfg  # noqa: E402

Catalog().register(empty_name, _load_cfg(str(empty.config)), str(empty.config))

# Расхождение суммы: файл меняется после индексации.
(beta_root / "extra_0.py").write_text(
    "def helper_fan_beta_0(value):\n    return value - 100\n", encoding="utf-8")

caller_cfg = load_config(str(alpha.config))
facade = Facade(caller_cfg, tool="probe", watch=False, telemetry=False)


def search(**kwargs) -> dict:
    return facade.op_search_corpora("marker", **kwargs)


print()
print("=" * 78)
print("1. ДВА КОРПУСА: СВОЙ ХИТ, СВОЯ РЕВИЗИЯ, RRF")
print("=" * 78)
payload = search(corpora=[alpha_name, beta_name], limit_per_corpus=3, budget_ms=15000)
body = payload.get("result") or {}
blocks = {block["corpus"]: block for block in body.get("corpora") or []}
check(payload.get("index_rev") is None,
      "у конверта НЕТ одной ревизии (иначе выдача одного корпуса за другой)",
      str(payload.get("index_rev")))
check(payload.get("found") is True, "ответ найден", str(payload.get("found")))
check(set(blocks) == {alpha_name, beta_name}, "оба корпуса в ответе", str(sorted(blocks)))
check(blocks[alpha_name]["index_rev"] == alpha.rev_id,
      "ревизия alpha — своя", blocks[alpha_name]["index_rev"])
check(blocks[beta_name]["index_rev"] == beta.rev_id,
      "ревизия beta — своя", blocks[beta_name]["index_rev"])
check(bool(blocks[alpha_name]["index_rev"]) and bool(blocks[beta_name]["index_rev"]),
      "у каждого блока названа ревизия (нумерация у корпусов своя)")
hits = [hit for block in blocks.values() for hit in block["hits"]]
check(bool(hits), "хиты есть", str(len(hits)))
check(all(hit.get("corpus") in blocks for hit in hits), "у каждого хита назван корпус")
check(all(hit.get("index_rev") == blocks[hit["corpus"]]["index_rev"] for hit in hits),
      "у каждого хита ревизия ЕГО корпуса")
check(all([hit["rank"] for hit in block["hits"]] == list(range(1, len(block["hits"]) + 1))
          for block in blocks.values()), "ранги внутри корпуса идут 1..N")
merged = body.get("merged") or []
check(bool(merged) and all("rrf" in hit for hit in merged),
      "слияние называет меру RRF", str(merged[:1]))
check([hit["rrf"] for hit in merged] == sorted((hit["rrf"] for hit in merged), reverse=True),
      "слияние отсортировано по RRF")
check((body.get("merge") or {}).get("rule") == "rrf", "правило слияния названо")

print()
print("=" * 78)
print("2. ПРИМАНКА: КОРПУС БЕЗ ИНДЕКСА")
print("=" * 78)
payload = search(corpora=[alpha_name, empty_name], limit_per_corpus=2, budget_ms=15000)
body = payload.get("result") or {}
names = {block["corpus"] for block in body.get("corpora") or []}
refused = {item["corpus"]: item["reason"] for item in body.get("not_consulted") or []}
check(alpha_name in names and bool(body.get("found")),
      "живой корпус ответил, несмотря на соседа без индекса", str(sorted(names)))
check(refused.get(empty_name) == "no_index",
      "корпус без индекса назван причиной no_index", str(refused))

print()
print("=" * 78)
print("3. ПРИМАНКА: РАСХОЖДЕНИЕ СУММЫ (stale) БЕЗ ПЕРЕИНДЕКСАЦИИ")
print("=" * 78)
rev_before = sys.modules["ragraf.fanout"].resolve([beta_name])[0][0].config
payload = search(corpora=[beta_name], limit_per_corpus=2, budget_ms=15000)
block = (payload.get("result") or {}).get("corpora", [{}])[0]
check(block.get("stale") is True, "расхождение названо stale=true", str(block.get("stale")))
check(block.get("index_rev") == beta.rev_id,
      "ревизия НЕ изменилась: чтение не пересобирает чужое", block.get("index_rev"))
beta_cfg = load_config(rev_before)
same = Facade(beta_cfg, tool="probe", watch=False, telemetry=False)
check(same.current_rev() == beta.rev_id, "индекс корпуса на диске тот же")
same.close()

print()
print("=" * 78)
print("4. ПРИМАНКА: КОРПУС, ПАДАЮЩИЙ ИСКЛЮЧЕНИЕМ")
print("=" * 78)


class ExplodingFacade:
    def __init__(self, path: str) -> None:
        self.cfg = type("Cfg", (), {"root": path})()

    def op_search(self, *args, **kwargs):
        raise RuntimeError("корпус сломан (приманка)")

    def op_freshness(self, *args, **kwargs):
        raise RuntimeError("свежесть сломана")

    def current_rev(self):
        return "rev-9999"

    def close(self) -> None:
        pass


def factory(path: str):
    if "fan_beta" in str(path):
        return ExplodingFacade(path)
    from ragraf.config import load as _load
    from ragraf.facade import Facade as _Facade

    return _Facade(_load(path), tool="probe", watch=False, telemetry=False)


payload = facade.op_search_corpora("marker", corpora=[alpha_name, beta_name],
                                   limit_per_corpus=2, budget_ms=15000, factory=factory)
body = payload.get("result") or {}
blocks = {block["corpus"]: block for block in body.get("corpora") or []}
check(bool(blocks.get(beta_name, {}).get("error")), "отказ падающего корпуса назван",
      str(blocks.get(beta_name, {}).get("error")))
check(bool(blocks.get(alpha_name, {}).get("hits")),
      "остальные корпуса ответили фактами", str(len(blocks.get(alpha_name, {}).get("hits") or [])))
check(payload.get("found") is True, "found остальных не пострадал")

print()
print("=" * 78)
print("5. ПРИМАНКА: БЮДЖЕТ")
print("=" * 78)
import time as _time  # noqa: E402


def slow_factory(path: str):
    # Задержка имитирует медленный корпус: с одним потоком следующие задачи
    # начнутся уже после срока, и бюджет обязан назвать их непрошенными.
    _time.sleep(0.05)
    from ragraf.config import load as _load
    from ragraf.facade import Facade as _Facade

    return _Facade(_load(path), tool="probe", watch=False, telemetry=False)


payload = facade.op_search_corpora(
    "marker", corpora=[alpha_name, beta_name, gamma_name],
    limit_per_corpus=2, budget_ms=20, workers=1, factory=slow_factory)
body = payload.get("result") or {}
budget = body.get("budget") or {}
refused = {item["corpus"]: item["reason"] for item in body.get("not_consulted") or []}
check(budget.get("exhausted") is True, "исчерпание бюджета названо", str(budget))
check("budget_exhausted" in refused.values(),
      "непрошенные названы причиной budget_exhausted", str(refused))
check(len(body.get("corpora") or []) >= 1,
      "что успели — в ответе", str(len(body.get("corpora") or [])))
check(payload.get("found") is True,
      "собранное не выбрасывается из-за остатка", str(payload.get("found")))

print()
print("=" * 78)
print("6. ПРИМАНКА: НЕИЗВЕСТНОЕ ИМЯ")
print("=" * 78)
payload = search(corpora=[alpha_name, "нет-такого-корпуса"], limit_per_corpus=1,
                 budget_ms=15000)
body = payload.get("result") or {}
refused = {item["corpus"]: item["reason"] for item in body.get("not_consulted") or []}
check(refused.get("нет-такого-корпуса") == "unknown_corpus",
      "неизвестное имя названо unknown_corpus", str(refused))
check(bool(body.get("found")), "известный корпус всё равно ответил")

print()
print("=" * 78)
print("7. ДЕТЕРМИНИЗМ ПОВТОРА")
print("=" * 78)
first = search(corpora=[alpha_name, beta_name], limit_per_corpus=2, budget_ms=15000)
second = search(corpora=[alpha_name, beta_name], limit_per_corpus=2, budget_ms=15000)
first_body = first.get("result") or {}
second_body = second.get("result") or {}
check([block["corpus"] for block in first_body.get("corpora") or []]
      == [block["corpus"] for block in second_body.get("corpora") or []],
      "порядок блоков при повторе тот же")
check([hit.get("path") for hit in first_body.get("merged") or []]
      == [hit.get("path") for hit in second_body.get("merged") or []],
      "порядок слияния при повторе тот же")

print()
print("=" * 78)
print("8. ИМЕНОВАННЫЙ НАБОР context")
print("=" * 78)
raw = Path(alpha.config).read_text(encoding="utf-8")
if "contexts:" not in raw:
    Path(alpha.config).write_text(
        raw + f"\ncontexts:\n  pair: [{alpha_name}, {beta_name}]\n", encoding="utf-8")
payload = search(context="pair", limit_per_corpus=1, budget_ms=15000)
body = payload.get("result") or {}
names = {block["corpus"] for block in body.get("corpora") or []}
check({alpha_name, beta_name} <= names, "набор раскрыт в оба корпуса", str(sorted(names)))

print()
print("=" * 78)
print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
print("=" * 78)
facade.close()
raise SystemExit(0 if FAIL == 0 else 1)
