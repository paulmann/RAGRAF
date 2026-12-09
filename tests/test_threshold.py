"""Проверка порога накопления правок и двухуровневой реиндексации.

Запуск: python tests/test_threshold.py

Что проверяется:
  1. при отсутствии правок реиндексация не требуется;
  2. единичная правка запускает БЫСТРЫЙ режим (без CPG);
  3. накопление ниже порога полного пересбора остаётся быстрым режимом;
  4. достижение порога полного пересбора переключает на полный режим;
  5. устаревший индекс (превышен временной предел) даёт полный режим
     даже при малом числе правок;
  6. быстрый режим индексации работает и не портит контрольную сумму;
  7. пороги читаются из конфигурации, а не зашиты в код;
  8. правки только документов не гонят полный пересбор: граф вызовов
     меняться не может (замер 09.12.2026 — сессия документации правила
     21 файл и получала Joern на 13–20 минут ради нуля рёбер);
  9. если журнал расхождений не читается, число правок кода неизвестно
     и работает прежнее правило: полный пересбор, а не догадка.

Проверка работает на ВРЕМЕННОМ корпусе: она правит файлы и запускает
индексацию, а делать это на рабочем проекте нельзя.
"""

from __future__ import annotations

import pathlib
import shutil
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import catalog as catalog_mod  # noqa: E402
from ragraf import corpus, util, watch  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402

PASS = 0
FAIL = 0
_TEST_CATALOG: pathlib.Path | None = None


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def _patch_catalog() -> None:
    """Реестр подменяется на временный: проверка не должна трогать рабочий."""
    original = catalog_mod.Catalog

    def factory(*args, **kwargs):
        if kwargs.get("path") is None and not args:
            kwargs["path"] = _TEST_CATALOG
        return original(*args, **kwargs)

    catalog_mod.Catalog = factory  # type: ignore[assignment]
    watch.Catalog = factory  # type: ignore[assignment]


def main() -> int:
    global _TEST_CATALOG
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_threshold_"))
    _TEST_CATALOG = tmp / "catalog" / "catalog.json"
    _patch_catalog()

    root = tmp / "proj"
    (root / "src").mkdir(parents=True)
    files = {
        "src/a.php": "<?php\nfunction t_a(): int { return 1; }\n",
        "src/b.php": "<?php\nfunction t_b(): int { return 2; }\n",
        "src/c.php": "<?php\nfunction t_c(): int { return 3; }\n",
    }
    for rel, text in files.items():
        (root / rel).write_text(text, encoding="utf-8", newline="\n")

    cfg_path = root / "ragraf.yaml"
    cfg_path.write_text(
        "project: threshold\n"
        f"root: {util.to_posix(root)}\n"
        "\n"
        "languages:\n  - php\n"
        "\n"
        "include:\n  - \"**/*.php\"\n"
        "\n"
        "exclude:\n  - \"**/.ragraf/**\"\n"
        "\n"
        "db:\n  enabled: false\n"
        "\n"
        "index:\n"
        "  retain_revs: 3\n"
        "  batch_size: 2000\n"
        "  joern_enabled: false\n"
        "  reindex_after_changes: 3\n"
        "  full_reindex_after_changes: 7\n"
        "  reindex_interval_minutes: 30\n"
        # Автоподбор выключается: этот тест проверяет МЕХАНИЗМ порогов (какой
        # режим выбирается при данном числе правок), а не их подбор. Иначе
        # автоподбор на лёгком временном корпусе законно снизит пороги и тест
        # будет проверять не то. Сам автоподбор проверяется отдельно —
        # tests/test_auto_thresholds.py.
        "  auto_thresholds: false\n",
        encoding="utf-8", newline="\n",
    )
    cfg = load_config(cfg_path)
    category = "threshold"

    try:
        # ---------------- 1. Пороги читаются из конфига ----------------
        print("\n=== 1. Пороги из конфигурации ===")
        check(cfg.index.reindex_after_changes == 3, "порог быстрой = 3",
              str(cfg.index.reindex_after_changes))
        check(cfg.index.full_reindex_after_changes == 7, "порог полного = 7",
              str(cfg.index.full_reindex_after_changes))
        check(cfg.index.reindex_interval_minutes == 30, "интервал = 30 мин",
              str(cfg.index.reindex_interval_minutes))

        # ---------------- 2. Первичная индексация ----------------
        print("\n=== 2. Первичная индексация ===")
        ok, rev, secs, note = watch.run_reindex(cfg, category, trigger="test", mode="full")
        check(ok, "индексация выполнена", note)
        check(bool(rev), "ревизия получена", rev)
        watch.invalidate_cache(category)

        # ---------------- 3. Без правок — пересбор не нужен ----------------
        print("\n=== 3. Без правок ===")
        mode, info = watch.choose_mode(cfg, rev, changed=False)
        check(mode == "none", "режим none: пересбор не требуется", f"режим={mode}")

        # ---------------- 4. Одна правка — быстрый режим ----------------
        print("\n=== 4. Одна правка: ожидается быстрый режим ===")
        target = root / "src" / "a.php"
        target.write_text(
            "<?php\nfunction t_a(): int { return 1; }\nfunction t_a2(): int { return 11; }\n",
            encoding="utf-8", newline="\n",
        )
        watch.invalidate_cache(category)
        fresh = watch.check(cfg, category, auto_reindex=True, force=True, use_cache=False)
        check(fresh.reindexed, "реиндексация выполнена", fresh.note)
        check(fresh.reindex_mode == "fast", "режим быстрый (без CPG)", fresh.reindex_mode)
        check(fresh.reindex_seconds < 20, "быстрый режим уложился в разумное время",
              f"{fresh.reindex_seconds:.1f} с")
        check(fresh.changes_threshold == 3, "порог быстрой передан в ответ",
              str(fresh.changes_threshold))
        check(fresh.full_threshold == 7, "порог полного передан в ответ",
              str(fresh.full_threshold))

        # ---------------- 5. Выбор режима по накоплению ----------------
        print("\n=== 5. Выбор режима при разном накоплении ===")
        original_measure = watch.measure_accumulation
        original_pending = watch.pending_changes
        # Правки кода: журнал отдаёт файлы .php, то есть пути, которые
        # разбираются деревом. Число берётся из подменённого measure.
        watch.pending_changes = lambda c, r: [(f"src/f{i}.php", "modify")
                                              for i in range(50)]
        for changes, expected in ((1, "fast"), (2, "fast"), (3, "fast"),
                                  (6, "fast"), (7, "full"), (15, "full")):
            watch.measure_accumulation = lambda c, r, _f=changes, _a=1: (_f, _a)
            try:
                mode, _ = watch.choose_mode(cfg, rev, changed=True)
            finally:
                watch.measure_accumulation = original_measure
            check(mode == expected, f"правок {changes} → режим {expected}",
                  f"получен {mode}")

        # ---------------- 5a. Только документы — быстрый режим ----------------
        # Замер 09.12.2026: сессия документации правила 21 файл (документы,
        # журналы, хэши источников) и получала полный пересбор с Joern —
        # 13–20 минут ради нуля изменений в графе вызовов. Порог полного
        # пересбора существует ради CPG, а CPG строится из кода.
        print("\n=== 5a. Правки только документов: полный пересбор не нужен ===")
        watch.pending_changes = lambda c, r: [(f"docs/i{i}.md", "modify")
                                              for i in range(30)]
        watch.measure_accumulation = lambda c, r: (30, 1)
        try:
            mode, info5 = watch.choose_mode(cfg, rev, changed=True)
        finally:
            watch.measure_accumulation = original_measure
        check(mode == "fast", "30 правок Markdown дают быстрый режим",
              f"режим={mode}")
        check(info5.get("code_changes") == 0, "правок кода насчитано 0",
              str(info5.get("code_changes")))
        check(info5.get("full_skipped") == "no_code_changes",
              "причина пропуска полного пересбора названа",
              str(info5.get("full_skipped")))
        check("граф вызовов" in str(info5.get("reason")),
              "причина объясняет, зачем быстрый режим",
              str(info5.get("reason")))

        # ------- 5b. Один файл кода в правках возвращает полный режим -------
        print("\n=== 5b. Один файл кода возвращает полный режим ===")
        watch.pending_changes = lambda c, r: [("docs/a.md", "modify"),
                                              ("docs/b.md", "modify"),
                                              ("src/a.php", "modify")]
        watch.measure_accumulation = lambda c, r: (9, 1)
        try:
            mode, info5b = watch.choose_mode(cfg, rev, changed=True)
        finally:
            watch.measure_accumulation = original_measure
        check(mode == "full", "правка кода при 9 правках даёт полный режим",
              f"режим={mode}")
        check(info5b.get("code_changes") == 1, "правок кода насчитано 1",
              str(info5b.get("code_changes")))

        # ------- 5c. Журнал не читается — прежнее правило -------
        print("\n=== 5c. Неизвестное число правок: сомнение в пользу полного ===")

        def _broken(c, r):
            raise RuntimeError("журнал недоступен")

        watch.pending_changes = _broken
        watch.measure_accumulation = lambda c, r: (30, 1)
        try:
            mode, info5c = watch.choose_mode(cfg, rev, changed=True)
        finally:
            watch.measure_accumulation = original_measure
            watch.pending_changes = original_pending
        check(mode == "full", "неизвестность даёт полный режим, а не догадку",
              f"режим={mode}")
        check("code_changes" not in info5c, "неизвестное число не выдаётся за 0",
              str(info5c.get("code_changes")))

        # ---------------- 6. Устаревший индекс — полный режим ----------------
        print("\n=== 6. Устаревший индекс: полный режим даже без накопления ===")
        watch.pending_changes = original_pending
        watch.measure_accumulation = lambda c, r: (1, cfg.index.reindex_interval_minutes + 5)
        try:
            mode, info = watch.choose_mode(cfg, rev, changed=True)
        finally:
            watch.measure_accumulation = original_measure
        check(mode == "full", "превышение интервала даёт полный режим", f"режим={mode}")
        check(info.get("interval_minutes") is True, "признак достижения интервала выставлен")

        # ------- 6a. Интервал истёк, но код не менялся -------
        print("\n=== 6a. Интервал истёк, код не менялся — быстрый режим ===")
        watch.pending_changes = lambda c, r: [("docs/x.md", "modify")]
        watch.measure_accumulation = lambda c, r: (1, cfg.index.reindex_interval_minutes + 5)
        try:
            mode, info6a = watch.choose_mode(cfg, rev, changed=True)
        finally:
            watch.measure_accumulation = original_measure
            watch.pending_changes = original_pending
        check(mode == "fast", "истёкший интервал без правок кода не гонит CPG",
              f"режим={mode}")
        check(info6a.get("full_skipped") == "no_code_changes",
              "причина пропуска названа и здесь", str(info6a.get("full_skipped")))

        # ---------------- 7. Быстрый режим не портит сумму ----------------
        print("\n=== 7. Быстрый режим не портит контрольную сумму ===")
        before = corpus.scan(cfg).corpus_hash
        ok, rev2, secs2, note2 = watch.run_reindex(cfg, category, trigger="test", mode="fast")
        check(ok, "быстрая индексация выполнена", note2)
        after = corpus.scan(cfg).corpus_hash
        check(before == after, "сумма до и после совпадает",
              f"{before[:12]} != {after[:12]}")
        # Режим Joern должен вернуться в исходное состояние.
        check(cfg.index.joern_enabled is False,
              "режим CPG восстановлен после прогона", str(cfg.index.joern_enabled))

        watch.invalidate_cache(category)
        post = watch.check(cfg, category, auto_reindex=False, force=True, use_cache=False)
        check(not post.changed, "после быстрой индексации расхождения нет")

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n=== ИТОГ ===")
    print(f"пройдено: {PASS}, провалено: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
