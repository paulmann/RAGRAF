"""Режим `code` добирает код сквозь документы: запас кандидатов не съедается ими.

Дефект найден базой §4a 26.12.2026 (идея graph-justification-gate): после
добавления документов о поверхности инструментов вопрос R10 («поверхность
операций инструментов отпечаток состава») в режиме `code` при limit=10 отдал
2 хита вместо 3 — surface.py не дошёл до слияния, потому что запас кандидатов
`limit*3` (30) был занят документами, а фильтр материала стоит ПОСЛЕ слияния.
Теперь для `mode=code` запас тот же, что у фильтра вида чанка: max(limit*20, 200).

Проверяется:
  1. Фасад: корпус из 12 документов, повторяющих слова вопроса, и 3 файлов
     кода; `search(mode="code", limit=1)` находит файл кода (при прежнем
     запасе limit*3 = 3 документа заполнили бы весь запас), а в limits
     названо, сколько хитов другого материала скрыто.
  2. Без режима (`mode="auto"`) тот же запрос отдаёт документы — фильтр
     материала работает только в режиме code.
  3. Повтор детерминирован.

Набор герметичен: временный корпус, вектора выключены.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-codefetch-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_GATE_STATE"] = str(_STATE / "gate_state.json")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.init_corpus import create_config  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))


def make_project(root: Path) -> Path:
    (root / "src").mkdir(parents=True)
    (root / "docs").mkdir(parents=True)
    phrase = "поверхность операций инструментов отпечаток состава"
    # 12 документов повторяют слова вопроса — при старом запасе (limit*3=3 у
    # limit=1 или 30 у limit=10) они занимали кандидатов до фильтра material.
    for i in range(12):
        text = f"# Документ {i}\n\n{phrase}.\n\n" + (f"{phrase}. " * 6) + "\n"
        (root / "docs" / f"d{i}.md").write_text(text, encoding="utf-8", newline="\n")
    for name, body in (
        ("a.py", f'"""Поверхность операций инструментов: отпечаток состава."""\n\n\ndef surface_marker():\n    """{phrase}."""\n    return "{phrase}"\n'),
        ("b.py", "def helper_b():\n    return 1\n"),
        ("c.py", "def helper_c():\n    return 2\n"),
    ):
        (root / "src" / name).write_text(body, encoding="utf-8", newline="\n")
    cfg_path, _ = create_config(root, project="codefetch",
                                config_path=root / "codefetch.yaml")
    t = cfg_path.read_text(encoding="utf-8").replace(
        "joern_enabled: true", "joern_enabled: false")
    cfg_path.write_text(t, encoding="utf-8", newline="\n")
    return cfg_path


def paths(res: dict) -> list[str]:
    out = []
    for h in res.get("result") or []:
        if isinstance(h, dict) and h.get("path"):
            out.append(str(h["path"]))
    return out


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_codefetch_"))
    query = "поверхность операций инструментов отпечаток состава"
    try:
        print("=" * 78)
        print("1. РЕЖИМ CODE: КОД НАЙДЕН СКВОЗЬ ДОКУМЕНТЫ")
        print("=" * 78)
        cfg = load_config(make_project(tmp / "proj"))
        idx = Indexer(cfg)
        try:
            rep = idx.run(with_vectors=False, budget_seconds=120)
        finally:
            idx.close()
        check(rep.ok, "корпус собран", str(getattr(rep, "notes", ""))[:120])
        f = Facade(cfg, watch=False, telemetry=False)

        res = f.op_search(query, limit=1, mode="code")
        got = paths(res)
        check(len(got) == 1 and got[0] == "src/a.py",
              "mode=code, limit=1: найден файл кода, а не документ", str(got)[:120])
        check(any("режим code: скрыто хитов другого материала" in str(x)
                  for x in (res.get("limits") or [])),
              "в limits названо, сколько документов скрыто", str((res.get("limits") or [])[-2:]))
        res2 = f.op_search(query, limit=10, mode="code")
        check(paths(res2) == got, "limit=10 в режиме code: тот же состав кода (1 файл)",
              str(paths(res2))[:120])
        res3 = f.op_search(query, limit=1, mode="code")
        check(paths(res3) == got and res3.get("limits") == res.get("limits"),
              "повтор детерминирован")

        print("\n" + "=" * 78)
        print("2. БЕЗ РЕЖИМА (auto): ДОКУМЕНТЫ ВИДНЫ — ФИЛЬТР ТОЛЬКО У CODE")
        print("=" * 78)
        auto = f.op_search(query, limit=3, mode="auto")
        auto_paths = paths(auto)
        check(len(auto_paths) >= 1 and any(p.startswith("docs/") for p in auto_paths),
              "mode=auto: среди первых хитов есть документ (не отфильтрован)",
              str(auto_paths)[:140])
    finally:
        pass
    print(f"\nитог: пройдено {PASS}, провалено {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
