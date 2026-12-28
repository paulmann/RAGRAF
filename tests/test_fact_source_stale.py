"""Дрейф источника факта: файл-ссылка новее stated_at → факт отдаётся как stale.

Идея `stale-model-drift-signal` (27.12.2026). Проверяется поведение:

  1. Файл на месте и не новее момента утверждения → `stale=false` (проверено).
  2. Файл изменён после `stated_at` (mtime позже) → `stale=true` с причиной.
  3. Файла больше нет → `stale=true` («источник не найден»).
  4. Внешний URL, пустая ссылка, не заданное время утверждения, неизвестный
     корень корпуса → `stale=null` с причиной (не догадка «свежо»).
  5. Ссылка с хвостом `:строка`/`:start-end` проверяет сам файл.
  6. Признак есть в обоих путях recall (обычный и `order_by=relevance`),
     прежние поля провенанса на месте, повтор чтения детерминирован.

Запуск: python tests/test_fact_source_stale.py
"""
from __future__ import annotations

import atexit
import os
import pathlib
import shutil
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import facts, store  # noqa: E402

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


TMP = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-fact-stale-"))
atexit.register(lambda: shutil.rmtree(TMP, ignore_errors=True))


class Control:
    """Контрольное хранилище без cfg (корень корпуса не известен)."""

    def __init__(self, name: str) -> None:
        self.path = TMP / f"{name}.sqlite"
        self.conn = store.connect(self.path)
        store.init_control(self.conn)


def main() -> int:
    root = TMP / "corpus"
    (root / "docs").mkdir(parents=True)
    doc = root / "docs" / "a.md"
    doc.write_text("# Правило\n\nТекст правила.\n", encoding="utf-8")
    base = 1_600_000_000.0
    os.utime(doc, (base, base))

    control = Control("stale")
    fs = facts.FactStore(control, root=root)

    # 1. Файл не новее момента утверждения → stale=false
    fresh = fs.store(subject="правило А", predicate="действует",
                     value="с 2024 года", namespace="проект",
                     source_kind="document", source_ref="docs/a.md",
                     stated_at=base + 100, author="owner", now=base + 100)
    got = {f["fact_id"]: f for f in fs.recall(now=base + 100)["facts"]}
    f_fresh = got.get(fresh["fact_id"]) or {}
    check(f_fresh.get("stale") is False,
          "файл не новее stated_at → stale=false", str(f_fresh.get("stale")))
    check("не менялся" in str(f_fresh.get("stale_reason") or ""),
          "причина называет: файл не менялся", str(f_fresh.get("stale_reason")))
    check((f_fresh.get("provenance") or {}).get("source_ref") == "docs/a.md"
          and (f_fresh.get("provenance") or {}).get("source_kind") == "document",
          "прежние поля провенанса на месте", str(f_fresh.get("provenance")))

    # 2. Файл изменён после утверждения → stale=true
    os.utime(doc, (base + 500, base + 500))
    got = {f["fact_id"]: f for f in fs.recall(now=base + 600)["facts"]}
    f_stale = got.get(fresh["fact_id"]) or {}
    check(f_stale.get("stale") is True,
          "mtime файла позже stated_at → stale=true", str(f_stale.get("stale")))
    check("изменён после утверждения" in str(f_stale.get("stale_reason") or ""),
          "причина называет изменение после утверждения",
          str(f_stale.get("stale_reason")))

    # 3. Файла нет → stale=true («не найден»)
    gone = fs.store(subject="правило Б", predicate="действует",
                    value="удалённый файл", namespace="проект",
                    source_kind="document", source_ref="docs/gone.md",
                    stated_at=base + 100, author="owner", now=base + 100)
    f_gone = {f["fact_id"]: f for f in fs.recall(now=base + 600)["facts"]}.get(gone["fact_id"]) or {}
    check(f_gone.get("stale") is True and "не найден" in str(f_gone.get("stale_reason") or ""),
          "исчезнувший источник → stale=true с причиной «не найден»",
          str((f_gone.get("stale"), f_gone.get("stale_reason"))))

    # 4. URL / пустая ссылка / без времени / без корня → stale=null
    url = fs.store(subject="правило В", predicate="опубликовано",
                   value="по ссылке", namespace="проект",
                   source_kind="stated", source_ref="https://example.com/rule",
                   stated_at=base + 100, author="owner", now=base + 100)
    f_url = {f["fact_id"]: f for f in fs.recall(now=base + 600)["facts"]}.get(url["fact_id"]) or {}
    check(f_url.get("stale") is None and "URL" in str(f_url.get("stale_reason") or ""),
          "внешний URL → stale=null с причиной",
          str((f_url.get("stale"), f_url.get("stale_reason"))))

    legacy = fs.store(subject="правило Г", predicate="замечено",
                      value="без источника вовсе", namespace="проект",
                      now=base + 100)
    f_legacy = {f["fact_id"]: f for f in fs.recall(now=base + 600)["facts"]}.get(legacy["fact_id"]) or {}
    check(f_legacy.get("stale") is None and "ссылки на источник нет" in str(f_legacy.get("stale_reason") or ""),
          "legacy без source_ref → stale=null с причиной",
          str((f_legacy.get("stale"), f_legacy.get("stale_reason"))))

    notime = fs.store(subject="правило Д", predicate="действует",
                      value="без времени", namespace="проект",
                      source_kind="document", source_ref="docs/a.md",
                      author="owner", now=base + 100)
    f_notime = {f["fact_id"]: f for f in fs.recall(now=base + 600)["facts"]}.get(notime["fact_id"]) or {}
    check(f_notime.get("stale") is None
          and "время утверждения" in str(f_notime.get("stale_reason") or ""),
          "stated_at=0 → stale=null с причиной «время не задано»",
          str((f_notime.get("stale"), f_notime.get("stale_reason"))))

    # 5. Ссылка с хвостом :строка → проверяется файл
    os.utime(doc, (base, base))
    locator = fs.store(subject="правило Е", predicate="в строке",
                       value="ссылка со строкой", namespace="проект",
                       source_kind="document", source_ref="docs/a.md:1-3",
                       stated_at=base + 100, author="owner", now=base + 100)
    f_loc = {f["fact_id"]: f for f in fs.recall(now=base + 600)["facts"]}.get(locator["fact_id"]) or {}
    check(f_loc.get("stale") is False,
          "source_ref=docs/a.md:1-3 → проверяется файл (stale=false)",
          str((f_loc.get("stale"), f_loc.get("stale_reason"))))

    # 6. Корень корпуса неизвестен → stale=null (не догадка)
    fs_no_root = facts.FactStore(control, root=None)
    f_noroot = {f["fact_id"]: f for f in fs_no_root.recall(now=base + 600)["facts"]}.get(locator["fact_id"]) or {}
    check(f_noroot.get("stale") is None
          and "корень корпуса неизвестен" in str(f_noroot.get("stale_reason") or ""),
          "корня корпуса нет → stale=null с причиной",
          str((f_noroot.get("stale"), f_noroot.get("stale_reason"))))

    # 7. Расширенный путь recall (order_by=relevance) тоже отдаёт stale
    ext = fs.recall(query="ссылка", order_by="relevance", now=base + 600)
    with_key = [f for f in ext["facts"] if f["fact_id"] == locator["fact_id"]]
    check(bool(with_key) and "stale" in with_key[0] and "stale_reason" in with_key[0],
          "расширенный recall (relevance) отдаёт stale и stale_reason",
          str(sorted(with_key[0].keys())[:6] if with_key else "нет факта"))

    # 8. Детерминизм: два чтения с одним `now` дают одно
    a = [(f["fact_id"], f["stale"], f["stale_reason"]) for f in fs.recall(now=base + 600)["facts"]]
    b = [(f["fact_id"], f["stale"], f["stale_reason"]) for f in fs.recall(now=base + 600)["facts"]]
    check(a == b, "два recall с одним now дают одинаковые stale/stale_reason")

    print()
    print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
