"""Проверка очереди индексации и машинного JVM-гейта.

Этап 4 задания 11.12.2026 (§4). Два свойства, которые нельзя нарушить молча:
  1. ОДНОВРЕМЕННЫХ прогонов индексации на машине не больше предела
     (`RAGRAF_INDEX_SLOTS`, по умолчанию 2), и отказ называет, кто держит слоты;
  2. JVM-гейт — МАШИННЫЙ (`catalog/locks/jvm-limit.lock`), а не в каталоге
     корпуса: иначе сто корпусов поднимают сто JVM.

Приманки:
  * третий прогон при пределе 2 — отказ с причиной, а не тихий запуск;
  * освобождение слота даёт его ждущему;
  * `RAGRAF_INDEX_SLOTS=1` действительно поднимает строгость;
  * `Indexer.run` проходит через очередь (слот занят на время прогона и снят
    после, даже если прогон упал);
  * `ensure_all(stale_only=True)` не пересобирает свежий корпус.
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-queue-state-"))
(_STATE / "catalog").mkdir(parents=True, exist_ok=True)
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE / "catalog")
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import ensure as ensure_mod  # noqa: E402
from ragraf import indexqueue  # noqa: E402
from ragraf.catalog import Catalog  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.joern_server import _machine_gate_path  # noqa: E402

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


print("=" * 78)
print("1. ПРЕДЕЛ ОДНОВРЕМЕННЫХ ПРОГОНОВ — ДВА")
print("=" * 78)
check(indexqueue.slots_limit() == 2, "по умолчанию два слота",
      str(indexqueue.slots_limit()))
first = indexqueue.slot(timeout=1)
first.__enter__()
second = indexqueue.slot(timeout=1)
second.__enter__()
held = indexqueue.status()["held"]
check(len(held) == 2, "оба слота заняты и видны", str(held))
check(all(item.get("pid") == os.getpid() for item in held),
      "владелец слота назван (pid)", str([item.get("pid") for item in held]))

third = indexqueue.slot(timeout=0.6)
refused = ""
try:
    third.__enter__()
except indexqueue.IndexQueueBusy as exc:
    refused = str(exc)
check(bool(refused), "третий прогон отклонён", refused[:120])
check("заняты" in refused and "слот" in refused,
      "отказ называет занятые слоты, а не молчит", refused[:160])

second.__exit__(None, None, None)
third.__enter__()
check(third.index == 1, "освобождённый слот достался ждущему", str(third.index))
third.__exit__(None, None, None)
first.__exit__(None, None, None)
check(indexqueue.status()["held"] == [], "после освобождения слотов нет",
      str(indexqueue.status()))

print()
print("=" * 78)
print("2. НАСТРОЙКА ПРЕДЕЛА")
print("=" * 78)
os.environ["RAGRAF_INDEX_SLOTS"] = "1"
check(indexqueue.slots_limit() == 1, "предел 1 из окружения", str(indexqueue.slots_limit()))
one = indexqueue.slot(timeout=1)
one.__enter__()
strict = indexqueue.slot(timeout=0.4)
try:
    strict.__enter__()
    strict_refused = ""
except indexqueue.IndexQueueBusy as exc:
    strict_refused = str(exc)
one.__exit__(None, None, None)
check(bool(strict_refused), "при пределе 1 второй прогон отклонён", strict_refused[:120])
os.environ.pop("RAGRAF_INDEX_SLOTS", None)

print()
print("=" * 78)
print("3. МАШИННЫЙ JVM-ГЕЙТ, А НЕ КОРПУСНОЙ")
print("=" * 78)
catalog = Catalog()
jvm_path = catalog.machine_lock_path("jvm-limit")
check("locks" in jvm_path.parts and jvm_path.name == "jvm-limit.lock",
      "замок JVM лежит в catalog/locks", str(jvm_path))
corpus_dir = _STATE / "some_corpus" / ".ragraf"
resolved = _machine_gate_path(corpus_dir)
check(resolved == jvm_path, "joern_server берёт МАШИННЫЙ путь, а не каталог корпуса",
      f"{resolved} != {jvm_path}")
check(str(corpus_dir) not in str(resolved),
      "путь корпуса в замке JVM не участвует", str(resolved))

print()
print("=" * 78)
print("4. Indexer.run ПРОХОДИТ ЧЕРЕЗ ОЧЕРЕДЬ")
print("=" * 78)


class _Cfg:
    project = "queue-probe"
    ragraf_dir = _STATE / "probe" / ".ragraf"


class _ProbeIndexer(Indexer):
    """Indexer без настоящей индексации: проверяется обёртка очереди."""

    def __init__(self, block: threading.Event | None = None) -> None:  # noqa: D401
        self.cfg = _Cfg()
        self.block = block
        self.entered = threading.Event()

    def _run_locked(self, **kwargs):  # noqa: ANN003
        self.entered.set()
        if self.block is not None:
            self.block.wait(timeout=10)
        return "ok"


probe = _ProbeIndexer()
check(probe.run() == "ok", "прогон через очередь выполнен")
check(getattr(probe, "queue_slot", -1) in (0, 1), "слот назван в отчёте прогона",
      str(getattr(probe, "queue_slot", None)))
check(indexqueue.status()["held"] == [], "после прогона слот свободен")

block = threading.Event()
slow = _ProbeIndexer(block=block)
slow_refused: list[str] = []


def run_slow() -> None:
    try:
        slow.run()
    except Exception as exc:  # noqa: BLE001 — причина проверяется ниже
        slow_refused.append(f"{type(exc).__name__}: {exc}")


thread = threading.Thread(target=run_slow)
thread.start()
slow.entered.wait(timeout=10)
# Первый поток держит слот; займём второй, чтобы третий упёрся в предел.
blocker = indexqueue.slot(timeout=1)
blocker.__enter__()
third = _ProbeIndexer()
third_exc = ""
saved = indexqueue.DEFAULT_TIMEOUT_SEC
try:
    indexqueue_orig = indexqueue.slot

    def short_slot(**kwargs):  # noqa: ANN003
        kwargs.setdefault("timeout", 0.4)
        return indexqueue_orig(**kwargs)

    indexqueue.slot = short_slot  # type: ignore[assignment]
    try:
        third.run()
    except Exception as exc:  # noqa: BLE001
        third_exc = f"{type(exc).__name__}: {exc}"
finally:
    indexqueue.slot = indexqueue_orig  # type: ignore[assignment]
    blocker.__exit__(None, None, None)
    block.set()
    thread.join(timeout=10)
    indexqueue.DEFAULT_TIMEOUT_SEC = saved
check("IndexQueueBusy" in third_exc, "третий Indexer.run отклонён очередью",
      third_exc[:160])
check(indexqueue.status()["held"] == [], "после всех прогонов слоты свободны",
      str(indexqueue.status()))

print()
print("=" * 78)
print("5. ensure_all(stale_only) НЕ ПЕРЕСОБИРАЕТ СВЕЖИЙ КОРПУС")
print("=" * 78)
calls: list[str] = []


def fake_ensure(root, **kwargs):  # noqa: ANN001, ANN003
    calls.append(str(root))

    class _Outcome:
        status = "reindexed"
        reason = "приманка: пересборка вызвана"
        rev_id = "rev-0002"

    return _Outcome()


real_ensure = ensure_mod.ensure
fresh_root = _STATE / "fresh_project"
stale_root = _STATE / "stale_project"
for root in (fresh_root, stale_root):
    root.mkdir(parents=True, exist_ok=True)
    # `ensure` видит проект по маркеру (`.gitignore`) и с трёх файлов кода:
    # без маркера он не создаёт конфигурацию, без третьего файла называет
    # каталог `not_a_project`.
    (root / ".gitignore").write_text("probe\n", encoding="utf-8")
    for index in range(3):
        (root / f"a{index}.py").write_text(
            f"def a{index}():\n    return {index}\n", encoding="utf-8")

# Конфигурация берётся у самого продукта (`ensure(create=True, index=False)`):
# она содержит НАСТОЯЩИЙ корень песочницы. Своя копия конфига RAGRAF смотрела
# бы на живое дерево, и проверка ловила бы не пропуск свежего корпуса, а то,
# что быстрый путь считал не тот каталог.
for name, root in (("fresh_probe", fresh_root), ("stale_probe", stale_root)):
    created = ensure_mod.ensure(root, create=True, index=False)
    Catalog().register(name, load_config(str(created.config)), str(created.config))

# Свежему корпусу нужна ревизия: без неё дешёвая сверка не запускается (и это
# верно — корпус без ревизии надо индексировать), но тогда проверка ловила
# бы иное, а не пропуск свежего корпуса.
_fresh_entry = Catalog().get("fresh_probe")
if _fresh_entry is not None:
    _fresh_entry.rev_id = "rev-0001"
    Catalog().put(_fresh_entry)

# «Свежий» — отпечаток совпадает с записанным; «отставший» — ревизии нет.
from ragraf import watch as watch_mod  # noqa: E402

real_quick = watch_mod.quick_check
watch_mod.quick_check = lambda cfg, category=None: (  # type: ignore[assignment]
    object() if str(cfg.root).endswith("fresh_project") else None)
ensure_mod.ensure = fake_ensure  # type: ignore[assignment]
try:
    rows = ensure_mod.ensure_all(stale_only=True)
finally:
    ensure_mod.ensure = real_ensure  # type: ignore[assignment]
    watch_mod.quick_check = real_quick  # type: ignore[assignment]

by_name = {row["corpus"]: row for row in rows}
check(by_name.get("fresh_probe", {}).get("indexed") is False,
      "свежий корпус пропущен", str(by_name.get("fresh_probe")))
check(by_name.get("stale_probe", {}).get("indexed") is True,
      "отставший корпус пересобран", str(by_name.get("stale_probe")))
check(bool(calls) and all("stale_project" in item for item in calls),
      "пересборка вызвана только для отставшего", str(calls))

print()
print("=" * 78)
print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
print("=" * 78)
raise SystemExit(0 if FAIL == 0 else 1)
