"""Проверка пула фасадов: LRU, TTL, потолок, поток-владелец.

Измеренный факт, ради которого пул сделан по потокам (задание 11.12.2026, §2):
передача фасада в другой поток даёт 53 ошибки из 54 —
`SQLite objects created in a thread can only be used in that same thread`
(`src/ragraf/store.py:52`, `check_same_thread` не отключён и отключать нельзя).

Приманки (без них проверка ничего не стоит):
  * второй поток на тот же корпус получает ДРУГОЙ фасад (а не чужой);
  * вытеснение ЗАКРЫВАЕТ фасад, а не забывает его;
  * LRU вытесняет давний, а не только что запрошенный;
  * просроченный по TTL закрывается, свежий — нет;
  * `release` закрывает и убирает, повторное обращение открывает снова;
  * отказ фабрики не оставляет пустого места в пуле.
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf.pool import FacadePool  # noqa: E402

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


class FakeFacade:
    """Поддельный фасад: запоминает закрытие и умеет сказать свой поток."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.closed = False
        self.owner = threading.get_ident()

    def close(self) -> None:
        self.closed = True


def pool_with(clock=None, **kwargs) -> tuple[FacadePool, list[FakeFacade]]:
    made: list[FakeFacade] = []

    def factory(path: str) -> FakeFacade:
        facade = FakeFacade(path)
        made.append(facade)
        return facade

    pool = FacadePool(factory=factory, clock=clock, **kwargs)
    return pool, made


print("=" * 78)
print("1. ОДИН ПОТОК — ОДИН ФАСАД НА КОРПУС")
print("=" * 78)
pool, made = pool_with()
a1 = pool.facade("C:/probe/a.yaml")
a2 = pool.facade("C:/probe/a.yaml")
check(a1 is a2, "повторный запрос того же корпуса — тот же объект")
check(len(made) == 1, "фабрика вызвана один раз", f"создано: {len(made)}")
stats = pool.stats()
check(stats["opens"] == 1 and stats["hits"] == 1, "наблюдение: одно открытие, одно попадание",
      str({k: stats[k] for k in ("opens", "hits", "closes")}))
check(set(stats) >= {"threads", "hot", "evictions", "opens", "closes"},
      "stats() отдаёт обещанные поля", str(sorted(stats)))

print()
print("=" * 78)
print("2. ДРУГОЙ ПОТОК — СВОЙ ФАСАД (ВЛАДЕНИЕ)")
print("=" * 78)
seen: dict[str, object] = {}
seen_threads: list[int] = []
barrier = threading.Barrier(2)


def worker(name: str) -> None:
    seen[name] = pool.facade("C:/probe/a.yaml")
    # Замер ПОСЛЕ того, как оба потока зарегистрировались: иначе счётчик
    # отражает порядок старта, а не состав пула.
    barrier.wait(timeout=10)
    seen_threads.append(pool.stats()["threads"])


first = pool.facade("C:/probe/a.yaml")
t1 = threading.Thread(target=worker, args=("t1",))
t2 = threading.Thread(target=worker, args=("t2",))
t1.start(); t2.start(); t1.join(); t2.join()
check(seen["t1"] is not first and seen["t2"] is not first,
      "поток получает СВОЙ фасад, а не фасад чужого потока")
check(seen["t1"] is not seen["t2"], "два потока не делят один объект")
check(len(made) == 3, "создано по одному на поток", f"создано: {len(made)}")
check(max(seen_threads) == 3, "stats() из потока видит три потока",
      str(seen_threads))
import gc  # noqa: E402

gc.collect()
check(pool.stats()["threads"] <= 3,
      "завершённые потоки не удерживаются пулом", str(pool.stats()["threads"]))

print()
print("=" * 78)
print("3. LRU: ВЫТЕСНЯЕТСЯ ДАВНИЙ, ЗАКРЫВАЕТСЯ ВСЕГДА")
print("=" * 78)
pool, made = pool_with(max_per_thread=2)
first = pool.facade("C:/probe/a.yaml")
second = pool.facade("C:/probe/b.yaml")
third = pool.facade("C:/probe/c.yaml")
check(first.closed and not second.closed and not third.closed,
      "вытеснен самый давний; свежие остались",
      f"a={first.closed} b={second.closed} c={third.closed}")
check(pool.stats()["evictions"] == 1, "вытеснение посчитано", str(pool.stats()["evictions"]))
again = pool.facade("C:/probe/a.yaml")
check(again is not first and not again.closed, "вытесненный корпус открывается заново")
check(pool.stats()["open"] == 2, "в пуле не больше потолка", str(pool.stats()["open"]))

print()
print("=" * 78)
print("4. ПОТОЛОК ПО ПАМЯТИ")
print("=" * 78)
pool, made = pool_with(max_per_thread=64, max_mb=560)
opened = [pool.facade(f"C:/probe/{i}.yaml") for i in range(5)]
open_now = pool.stats()["open"]
check(open_now < 5, "потолок памяти вытесняет лишние фасады", f"открыто: {open_now}")
check(not opened[-1].closed, "последний запрошенный остаётся открытым")

print()
print("=" * 78)
print("5. TTL: ПРОСРОЧЕННЫЙ ЗАКРЫВАЕТСЯ, СВЕЖИЙ НЕТ")
print("=" * 78)
now = [1000.0]
pool, made = pool_with(clock=lambda: now[0], ttl_sec=10)
old = pool.facade("C:/probe/old.yaml")
now[0] = 1005.0
fresh = pool.facade("C:/probe/fresh.yaml")   # ленивое прореживание: old ещё свежий
now[0] = 1011.0                              # old простаивает 11 с, fresh — 6
swept = pool.sweep()
check(old.closed, "просроченный фасад закрыт прореживанием")
check(not fresh.closed, "свежий фасад не тронут")
check(swept["closed"] == 1, "прореживание называет число закрытых", str(swept))

print()
print("=" * 78)
print("6. release И ОТКАЗ ФАБРИКИ")
print("=" * 78)
pool, made = pool_with()
facade = pool.facade("C:/probe/x.yaml")
pool.release("C:/probe/x.yaml")
check(facade.closed, "release закрывает фасад")
check(pool.stats()["open"] == 0, "после release в пуле пусто")
reopened = pool.facade("C:/probe/x.yaml")
check(reopened is not facade, "повторное обращение открыло новый фасад")


def broken_factory(path: str):
    raise RuntimeError("конфиг не читается (приманка)")


broken = FacadePool(factory=broken_factory)
raised = ""
try:
    broken.facade("C:/probe/y.yaml")
except RuntimeError as exc:
    raised = str(exc)
check("приманка" in raised, "ошибка фабрики доходит до вызывающего", raised)
check(broken.stats()["open"] == 0, "после отказа пул не считает корпус открытым",
      str(broken.stats()["open"]))

print()
print("=" * 78)
print("7. ЖИВОЙ КОРПУС: ФАСАД ОТКРЫВАЕТСЯ И ЗАКРЫВАЕТСЯ")
print("=" * 78)
live_cfg = REPO / "config" / "ragraf.yaml"
pool = FacadePool(tool="dev", watch=False)
try:
    facade = pool.facade(str(live_cfg))
    check(facade.cfg.project == "ragraf", "живой фасад открыт на своём корпусе",
          str(facade.cfg.project))
    check(bool(facade.current_rev()), "фасад знает ревизию", str(facade.current_rev()))
finally:
    pool.close_all()
check(pool.stats()["open"] == 0, "close_all отпускает всё")

print()
print("=" * 78)
print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
print("=" * 78)
raise SystemExit(0 if FAIL == 0 else 1)
