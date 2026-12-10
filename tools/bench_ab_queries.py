#!/usr/bin/env python
"""Второй набор: пять запросов замера A/B 30.11.2026, на которых индекс провалился.

Зачем отдельный набор. Десять вопросов `bench_csharp_queries.py` — это набор,
на котором правила поиска ПОДБИРАЛИСЬ: попадание на нём доказывает, что правило
работает на своих примерах, а не что оно обобщается. Здесь — те же пять
запросов, что провалились в замере A/B (`_ab/COMPARE.md`,
`ANALYSIS-CONBAT-AB.md` §5.1), и проверяется не «нашли ли файл», а те свойства,
которые там были нарушены:

  * `search "bslc"`             — 20 из 20 хитов были копиями, канона в выдаче
                                  не было вовсе;
  * `symbol SPIS_YSTR_MEGARON`  — 10 определений, из них копии, канон не первым;
  * `search "версия прошивки"`  — вернулась документация вместо `VER_label`;
  * `callers OTHET_RIH`         — `stated=0`: ни одного доказанного вызова;
  * `search "политика разряда"` — документация вместо `DischargePolicy`.

Метрики берутся ровно те, которыми эти провалы описывались: доля копий в
выдаче, наличие канона, число доказанных (`stated`) связей. Набор независим от
десяти вопросов: здесь нет ни одного из них, кроме пересечения по смыслу
«политика разряда» (там вопрос Q03, здесь запрос A/B).

Запуск:
    python tools/bench_ab_queries.py -p config/conbat_bsl_wizard_1_91.yaml \
        --out .work/bench-ab.json --label ab-new
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402


def _paths(result: dict) -> list[str]:
    """Пути хитов верхнего уровня ответа (у операций разная вложенность)."""
    out: list[str] = []
    for item in result.get("result") or []:
        if isinstance(item, dict) and item.get("path"):
            out.append(str(item["path"]))
    return out


def _copies(result: dict) -> int:
    """Сколько хитов помечены копией (`copy_of`)."""
    return sum(1 for item in (result.get("result") or [])
               if isinstance(item, dict) and item.get("copy_of"))


def _stated(result: dict) -> tuple[int, int]:
    """(доказанных, всего) связей: `stated` против связей «по имени»."""
    total = 0
    proven = 0
    for item in (result.get("result") or []):
        if not isinstance(item, dict):
            continue
        total += 1
        if item.get("provenance") == "stated" or item.get("stated") is True:
            proven += 1
    return proven, total


def run(cfg_path: str, top: int = 10) -> dict:
    cfg = load_config(cfg_path)
    facade = Facade(cfg, watch=False)
    started = time.time()
    rows: list[dict] = []

    def record(name: str, result: dict, **extra) -> None:
        paths = _paths(result)
        rows.append({
            "name": name,
            "found": bool(result.get("found")),
            "hits": len(paths),
            "copies": _copies(result),
            "top": paths[:top],
            "limits": result.get("limits") or [],
            **extra,
        })

    # 1. search "bslc" — канон обязан быть в выдаче, копии не должны занимать всё.
    record("search:bslc", facade.op_search("bslc", limit=top))
    # 2. symbol SPIS_YSTR_MEGARON — определения, канон первым.
    record("symbol:SPIS_YSTR_MEGARON",
           facade.op_symbol("SPIS_YSTR_MEGARON", limit=top))
    # 3. search "версия прошивки" — должен привести к объявлениям VER_label.
    # Проверяется не строка в пути (VER_label — ИМЯ СИМВОЛА), а попадание в те
    # файлы, где это имя объявлено: так мерил и замер A/B.
    ver_paths = {str(r["path"]) for r in facade.graph.execute(
        "SELECT DISTINCT path FROM node WHERE rev_id = ? AND name = 'VER_label'"
        " AND path IS NOT NULL AND path <> ''", (facade.current_rev(),)).fetchall()}
    ver = facade.op_search("версия прошивки", limit=top)
    ver_hit = [p for p in _paths(ver) if p in ver_paths]
    record("search:версия прошивки", ver, ver_label_in_top=bool(ver_hit),
           ver_label_at=(_paths(ver).index(ver_hit[0]) + 1) if ver_hit else 0)
    # 4. callers OTHET_RIH — доказанные вызовы, а не связи по имени.
    callers = facade.op_callers("OTHET_RIH", limit=top)
    proven, total = _stated(callers)
    record("callers:OTHET_RIH", callers, stated=proven, links=total)
    # 5. search "политика разряда" — DischargePolicy, а не документация.
    dis = facade.op_search("политика разряда", limit=top)
    record("search:политика разряда", dis,
           discharge_in_top=any("DischargePolicy" in p for p in _paths(dis)))

    summary = {
        "index_rev": facade.current_rev(),
        "questions": len(rows),
        "copies_total": sum(r["copies"] for r in rows),
        "canon_absent": [r["name"] for r in rows if r["hits"] and r["copies"] == r["hits"]],
        "stated_total": sum(r.get("stated", 0) for r in rows),
        "links_total": sum(r.get("links", 0) for r in rows),
        "ver_label_found": any(r.get("ver_label_in_top") for r in rows),
        "discharge_found": any(r.get("discharge_in_top") for r in rows),
        "elapsed_ms": int((time.time() - started) * 1000),
        "rows": rows,
    }
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--label", default="")
    ap.add_argument("--top", type=int, default=10)
    args = ap.parse_args()
    data = run(args.project, args.top)
    data["label"] = args.label
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8", newline="\n")
    invented = data["links_total"] - data["stated_total"]
    print(f"[{args.label or 'run'}] rev={data['index_rev']} "
          f"копий в выдаче {data['copies_total']}, "
          f"связей {data['links_total']} (выдуманных {invented}), "
          f"VER_label {'найден' if data['ver_label_found'] else 'нет'}"
          f"{' рангом ' + str([r.get('ver_label_at') for r in data['rows'] if r.get('ver_label_at')][0]) if data['ver_label_found'] else ''}, "
          f"DischargePolicy {'найден' if data['discharge_found'] else 'нет'}")
    for row in data["rows"]:
        print(f"  {row['name']:<28} хитов {row['hits']:>2}, копий {row['copies']:>2}"
              f"  {row['top'][:2]}")
    if data["canon_absent"]:
        print("  ВЫДАЧА ЦЕЛИКОМ ИЗ КОПИЙ:", ", ".join(data["canon_absent"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
