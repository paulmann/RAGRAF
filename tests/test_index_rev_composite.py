"""Составной index_rev `code:rev-N/docs:rev-M` (code-docs-split, срез 6).

Запуск: python tests/test_index_rev_composite.py

Что проверяется:
  1. `inlets.composite_rev` и обратный разбор: одинаковая ревизия обоих входов
     остаётся составной записью; пустая сторона — `-`; пустая карта — пустая
     строка; без карты берётся последняя запечатанная ревизия для обоих входов.
  2. Живой временный корпус: полная сборка — `code:rev1/docs:rev1`; правка
     только документа — `code:rev1/docs:rev2` при `index_rev == rev2`
     (прежнее поле не меняет смысла: по нему читаются хранилища).
  3. Конверт операции (`op_index_status`) несёт `index_rev_composite` рядом с
     `index_rev`; в результате `index_status` — то же значение; пустой конверт
     (нет ревизии) поле не печатает — старые ответы не обрастают пустым ключом.
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import inlets, util  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Envelope, Facade  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402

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


def _write_config(root: pathlib.Path) -> pathlib.Path:
    cfg_path = root / "ragraf.yaml"
    cfg_path.write_text(
        "project: rev_composite\n"
        f"root: {util.to_posix(root)}\n"
        "\n"
        "languages:\n  - php\n  - markdown\n"
        "\n"
        'include:\n  - "**/*.php"\n  - "**/*.md"\n'
        "\n"
        'exclude:\n  - "**/.ragraf/**"\n'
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
        "  auto_thresholds: false\n",
        encoding="utf-8",
        newline="\n",
    )
    return cfg_path


def _run_index(cfg, mode: str):
    idx = Indexer(cfg, mode=mode)
    try:
        return idx.run(with_vectors=False)
    finally:
        idx.close()


def test_helpers() -> None:
    print("\n=== 1. Составная запись и разбор ===")
    same = inlets.composite_rev({"code": "rev-0004", "docs": "rev-0004"})
    check(same == "code:rev-0004/docs:rev-0004",
          "одинаковые ревизии остаются составной записью", same)
    split = inlets.composite_rev({"code": "rev-0004", "docs": "rev-0007"})
    check(split == "code:rev-0004/docs:rev-0007",
          "разные ревизии входов названы обе", split)
    check(inlets.parse_composite_rev(split) == {"code": "rev-0004", "docs": "rev-0007"},
          "обратный разбор даёт оба входа",
          str(inlets.parse_composite_rev(split)))
    check(inlets.parse_composite_rev(same) == {"code": "rev-0004", "docs": "rev-0004"},
          "обратный разбор одинаковых ревизий")
    check(inlets.composite_rev({"code": "rev-1"}, "") == "code:rev-1/docs:-",
          "пустая сторона пишется `-`", inlets.composite_rev({"code": "rev-1"}, ""))
    check(inlets.composite_rev({}, "rev-9") == "code:rev-9/docs:rev-9",
          "без карты оба входа называют последнюю запечатанную ревизию",
          inlets.composite_rev({}, "rev-9"))
    check(inlets.composite_rev({}, "") == "", "совсем без ревизий — пустая строка",
          inlets.composite_rev({}, ""))
    check(inlets.parse_composite_rev("") == {"code": "", "docs": ""},
          "пустая строка разбирается в пустые входы")
    check(inlets.parse_composite_rev("что-то/чужое") == {"code": "", "docs": ""},
          "чужой формат не даёт ложных ревизий")

    empty = Envelope(op="x", index_rev=None, capability="degraded", drift={},
                     provenance="none")
    check("index_rev_composite" not in empty.to_dict(),
          "пустая составная ревизия не печатается в конверте")
    filled = Envelope(op="x", index_rev="rev-2", capability="full", drift={},
                      provenance="index", index_rev_composite=split)
    out = filled.to_dict()
    check(out.get("index_rev") == "rev-2" and out.get("index_rev_composite") == split,
          "конверт несёт оба поля: одиночную и составную",
          str({k: out.get(k) for k in ("index_rev", "index_rev_composite")}))


def test_live(tmp: pathlib.Path) -> None:
    print("\n=== 2. Временный корпус: полная сборка и правка документа ===")
    root = tmp / "proj"
    (root / "src").mkdir(parents=True)
    (root / "docs").mkdir(parents=True)
    (root / "src" / "a.php").write_text(
        "<?php\nfunction rc_a(): int { return 1; }\n", encoding="utf-8", newline="\n")
    (root / "docs" / "guide.md").write_text(
        "# Guide\n\nПервая версия.\n", encoding="utf-8", newline="\n")
    cfg = load_config(_write_config(root))
    rep1 = _run_index(cfg, "full")
    check(rep1.ok, "полная сборка прошла", str(rep1.notes))
    rev1 = rep1.rev_id
    state = Facade(cfg, tool="test_rev_composite", telemetry=False, watch=False)
    env1 = state.op_index_status()
    composite1 = f"code:{rev1}/docs:{rev1}"
    check(env1.get("index_rev") == rev1,
          "index_rev конверта — последняя запечатанная ревизия", str(env1.get("index_rev")))
    check(env1.get("index_rev_composite") == composite1,
          "полная сборка: code и docs на одной ревизии", str(env1.get("index_rev_composite")))
    check((env1.get("result") or {}).get("index_rev_composite") == composite1,
          "index_status.result несёт ту же составную ревизию",
          str((env1.get("result") or {}).get("index_rev_composite")))
    check((env1.get("result") or {}).get("inlets", {}).get("code", {}).get("rev") == rev1
          and (env1.get("result") or {}).get("inlets", {}).get("docs", {}).get("rev") == rev1,
          "inlets.<вход>.rev называет те же ревизии")

    print("\n=== 3. Правка только документа: составная ревизия расходится ===")
    (root / "docs" / "guide.md").write_text(
        "# Guide\n\nВторая версия.\n", encoding="utf-8", newline="\n")
    rep2 = _run_index(cfg, "fast")
    check(rep2.ok, "doc-only пересборка прошла", str(rep2.notes))
    rev2 = rep2.rev_id
    check(rev2 != rev1, "doc-only пересборка дала новый номер ревизии", f"{rev1} / {rev2}")
    # Новый фасад: старый кэш паспорта не должен подменять новую ревизию.
    fresh = Facade(cfg, tool="test_rev_composite", telemetry=False, watch=False)
    env2 = fresh.op_index_status()
    composite2 = f"code:{rev1}/docs:{rev2}"
    check(env2.get("index_rev") == rev2,
          "index_rev по-прежнему последняя запечатанная ревизия", str(env2.get("index_rev")))
    check(env2.get("index_rev_composite") == composite2,
          "составная ревизия называет code и docs по отдельности",
          str(env2.get("index_rev_composite")))
    check(inlets.parse_composite_rev(str(env2.get("index_rev_composite")))
          == {"code": rev1, "docs": rev2},
          "составная ревизия разбирается обратно в ревизии входов")
    inlets_block = (env2.get("result") or {}).get("inlets") or {}
    check(inlets_block.get("code", {}).get("rev") == rev1
          and inlets_block.get("docs", {}).get("rev") == rev2,
          "inlets в статусе согласны с составной ревизией", str(inlets_block))
    check("code:" in composite2 and str(env2.get("index_rev_composite")) != str(env2.get("index_rev")),
          "составная строка отличается от одиночной (видно расхождение входов)",
          str(env2.get("index_rev_composite")))


def main() -> int:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_rev_composite_"))
    state = tmp / "state"
    state.mkdir()
    (state / "catalog.json").write_text(
        json.dumps({"version": 1, "entries": {}}), encoding="utf-8")
    old_state = os.environ.get("RAGRAF_CATALOG_DIR")
    os.environ["RAGRAF_CATALOG_DIR"] = str(state)
    try:
        test_helpers()
        test_live(tmp)
    finally:
        if old_state is None:
            os.environ.pop("RAGRAF_CATALOG_DIR", None)
        else:
            os.environ["RAGRAF_CATALOG_DIR"] = old_state
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
