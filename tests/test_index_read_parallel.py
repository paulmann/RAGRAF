"""Проверка §7 п.8: индексация одного корпуса не мешает чтению другого.

Задание 11.12.2026. Порог приёмки: **0 отказов и 0 ожиданий замка на чтении**.

Почему это отдельная проверка, а не следствие «оно и так работает». Замок
индексации — ПО КОРПУСУ (`catalog.corpus_lock`), и чтение его не берёт вовсе.
Но это утверждение о коде, а приёмка требует замера: во время живой пересборки
одного корпуса чтение другого обязано отвечать фактами, не падать на блокировке
SQLite и не ждать замка.

Что считается ожиданием замка
    Попытка читателя взять замок корпуса. Счётчик ставится на
    `Catalog.acquire_corpus_lock` и `Catalog.corpus_lock`: за время чтения он
    обязан остаться нулевым. Это сильнее, чем «быстро ответил»: чтение,
    которое берёт замок, рано или поздно встанет в очередь за пересборкой.

Приманка
    Пересборка настоящая и заметная: файлы меняются перед прогоном, ревизия
    корпуса A обязана смениться — иначе замер ничего не стоит.
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-par-state-"))
(_STATE / "catalog").mkdir(parents=True, exist_ok=True)
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE / "catalog")
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import ensure as ensure_mod  # noqa: E402
from ragraf.catalog import Catalog  # noqa: E402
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


def make_project(name: str, files: int, tag: str) -> Path:
    root = _STATE / name
    root.mkdir(parents=True, exist_ok=True)
    (root / ".gitignore").write_text("probe\n", encoding="utf-8")
    for index in range(files):
        (root / f"mod_{index:03d}.py").write_text(
            f"def {tag}_fn_{index}(value):\n"
            f"    \"\"\"{tag} функция номер {index}.\"\"\"\n"
            f"    return value + {index}\n", encoding="utf-8")
    return root


print("=" * 78)
print("0. ДВА КОРПУСА: A ПЕРЕСОБИРАЕТСЯ, B ЧИТАЕТСЯ")
print("=" * 78)
root_a = make_project("par_alpha", 600, "alpha")
root_b = make_project("par_beta", 12, "beta")
out_a = ensure_mod.ensure(root_a, create=True, index=True)
out_b = ensure_mod.ensure(root_b, create=True, index=True)
check(bool(out_a.rev_id) and bool(out_b.rev_id), "оба корпуса проиндексированы",
      f"{out_a.status}/{out_b.status}")
cfg_b = load_config(str(out_b.config))

# Читатель открывает фасад ДО пересборки: соединения уже подняты, и именно
# такое чтение раньше упиралось бы в замок, если бы оно его брало.
reader = Facade(cfg_b, tool="probe", watch=False, telemetry=False)
warm = reader.op_search("beta функция", limit=3)
check(bool(warm.get("found")), "до пересборки чтение отвечает", str(warm.get("found")))

lock_calls: list[str] = []
real_corpus_lock = Catalog.corpus_lock
real_acquire = Catalog.acquire_corpus_lock


def spy_corpus_lock(self, category, *args, **kwargs):  # noqa: ANN001, ANN003
    lock_calls.append(f"corpus_lock:{threading.current_thread().name}")
    return real_corpus_lock(self, category, *args, **kwargs)


def spy_acquire(self, category, *args, **kwargs):  # noqa: ANN001, ANN003
    lock_calls.append(f"acquire:{threading.current_thread().name}")
    return real_acquire(self, category, *args, **kwargs)


Catalog.corpus_lock = spy_corpus_lock  # type: ignore[assignment]
Catalog.acquire_corpus_lock = spy_acquire  # type: ignore[assignment]

# Меняем файлы корпуса A — пересборка станет настоящей и заметной.
for index in range(0, 600, 1):
    path = root_a / f"mod_{index:03d}.py"
    path.write_text(path.read_text(encoding="utf-8") + f"\ndef extra_{index}():\n    return {index}\n",
                    encoding="utf-8")

started = time.perf_counter()
index_error: list[str] = []
done = threading.Event()


def rebuild() -> None:
    try:
        ensure_mod.ensure(root_a, create=False, index=True, force_reindex=True)
    except Exception as exc:  # noqa: BLE001 — причина называется в отчёте
        index_error.append(f"{type(exc).__name__}: {exc}")
    finally:
        done.set()


thread = threading.Thread(target=rebuild, name="indexer-a")
thread.start()
attempts = 0
failures: list[str] = []
latencies: list[float] = []
while not done.is_set() and time.perf_counter() - started < 300:
    if attempts >= 40:
        break
    tick = time.perf_counter()
    try:
        payload = reader.op_search("beta функция", limit=3)
        latencies.append((time.perf_counter() - tick) * 1000)
        if not payload.get("found"):
            failures.append("не найдено")
    except Exception as exc:  # noqa: BLE001 — отказ чтения и есть измеряемое
        failures.append(f"{type(exc).__name__}: {exc}")
    attempts += 1
    time.sleep(0.05)
thread.join(timeout=300)
elapsed = time.perf_counter() - started

Catalog.corpus_lock = real_corpus_lock  # type: ignore[assignment]
Catalog.acquire_corpus_lock = real_acquire  # type: ignore[assignment]

# Замок корпуса берёт ПИСАТЕЛЬ (поток indexer-a) и только он; попытки
# читателя — это всё, что пришло из других потоков.
reader_lock_calls = [item for item in lock_calls if not item.endswith("indexer-a")]
print(f"  пересборка шла {elapsed:.1f} с; чтений за это время: {attempts}; "
      f"отказов: {len(failures)}; попыток взять замок: {len(reader_lock_calls)}")
if latencies:
    print(f"  время чтения: медиана {sorted(latencies)[len(latencies)//2]:.0f} мс, "
          f"худшее {max(latencies):.0f} мс")

check(not index_error, "пересборка не упала", "; ".join(index_error))
check(attempts >= 5, "во время пересборки успело пройти несколько чтений", str(attempts))
check(not failures, "0 отказов чтения во время пересборки", "; ".join(failures[:3]))
check(not reader_lock_calls,
      "0 попыток взять замок корпуса на чтении", str(reader_lock_calls[:3]))

after = Catalog().get(str(out_a.category or root_a.name))
revision = getattr(after, "rev_id", "") if after is not None else ""
check(bool(revision) and revision != out_a.rev_id,
      "ревизия корпуса A действительно сменилась (пересборка была настоящей)",
      f"{out_a.rev_id} → {revision}")

final = reader.op_search("beta функция", limit=3)
check(bool(final.get("found")), "после пересборки чужое чтение по-прежнему отвечает")
reader.close()

print()
print("=" * 78)
print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
print("=" * 78)
raise SystemExit(0 if FAIL == 0 else 1)
