#!/usr/bin/env python
"""Замер попаданий на десяти опорных вопросах замера A/B (CONBAT BSL WIZARD).

Зачем отдельный измеритель
    Замер 30.11.2026 (`_ab/COMPARE.md`) показал: 4 из 5 содержательных запросов
    к индексу не дали факта. Повторять этот разбор глазами нельзя — нужен
    скрипт, который отвечает на один вопрос: «на сколько вопросов из десяти
    индекс называет ожидаемый файл в первых K хитах». Тогда «стало лучше»
    проверяется прогоном, а не впечатлением.

Что считается попаданием
    У каждого вопроса есть набор ожидаемых путей (каноническое дерево, а не
    копии прогонов). Вопрос засчитан, если в первых `--top` хитах любого
    канала (`search`, `symbol`, `grep`, `entity_card`) встретился ожидаемый
    путь. Дополнительно пишется, на какой позиции он встретился: позиция
    важнее факта, потому что агент читает первые строки.

Чего измеритель НЕ делает
    Не обращается к `rg` и не читает файлы: вопрос замера — про индекс.
    Стоимость считается в токенах по оценке `len(text)//4` (o200k_base дал бы
    точнее, но требует сети при первом запуске), и это названо в отчёте.

Запуск
    python tools/bench_csharp_queries.py --out .work/bench-old.json --label old
    python tools/bench_csharp_queries.py --out .work/bench-new.json --label new
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf.config import is_parse_lang  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

#: Ожидаемые адреса. Путь — подстрока (дерево может быть вложено), строка
#: необязательна: если она задана, попаданием считается только этот адрес
#: или файл целиком, но с оговоркой в `line_matched`.
QUESTIONS: list[dict] = [
    {
        "id": "Q01",
        "ask": "где формируется текст отчёта",
        "query": "формирование текста отчёта прибора",
        "expect": ["Source.15/Form1.ReportBody.cs", "Source.15/Form2.cs"],
        "symbol": "BuildReport",
        "symbols": ["BuildReport", "ReportTextModel", "ReportInputFromControls"],
    },
    {
        "id": "Q02",
        "ask": "как кодируется команда включения",
        "query": "команда включения испытания WRITE_COMMAND",
        "expect": ["Source.15/Form2.cs", "Source.15/Devices/DeviceProfile.cs"],
        "symbol": "StartCommand",
    },
    {
        "id": "Q03",
        "ask": "где политика разряда",
        "query": "политика разряда ток и режим",
        "expect": ["Source.15/DischargePolicy.cs"],
        "symbol": "DischargePolicy",
    },
    {
        "id": "Q04",
        "ask": "как читается заголовок файла bsl",
        "query": "чтение заголовка файла bsl контейнер",
        "expect": ["Source.15/Devices/BslContainer.cs", "Source.15/Devices/BslFileCodec.cs"],
        "symbol": "BslContainer",
    },
    {
        "id": "Q05",
        "ask": "чем 4K 1.62 отличается от 4K 1.93",
        "query": "различие версий 4K 1.62 и 1.93 команды",
        "expect": ["_work/decompiled", "Source.15/Devices"],
        "symbol": "WRITE_COMMAND",
    },
    {
        "id": "Q06",
        "ask": "где пределы измерений",
        "query": "пределы измерений ограничение тока напряжения",
        "expect": ["Source.15/ComLimitPolicy.cs", "Source.15/MeasurementResult.cs",
                   "Source.15/Form1.cs"],
        "symbol": "ComLimitPolicy",
    },
    {
        "id": "Q07",
        "ask": "где транспозиция",
        "query": "транспозиция таблицы результатов",
        "expect": ["Source.15/Transposition.cs"],
        "symbol": "Transposition",
    },
    {
        "id": "Q08",
        "ask": "как выбирается COM-порт",
        "query": "выбор COM порта список устройств",
        "expect": ["Source.15/COM.cs", "Source.15/SerialPortLink.cs"],
        "symbol": "PortNamesProvider",
    },
    {
        "id": "Q09",
        "ask": "где проверка лицензии",
        "query": "проверка лицензии серийный номер прибора",
        "expect": ["Source.15/LicencePolicy.cs", "Source.15/Form1.cs"],
        "symbol": "LicencePolicy",
    },
    {
        "id": "Q10",
        "ask": "где версия прибора попадает в заголовок окна",
        "query": "версия прибора заголовок окна программы",
        "expect": ["Source.15/ProductInfo.cs", "Source.15/Form1.cs"],
        "symbol": "WindowTitleSuffix",
    },
]


def _tokens(text: str) -> int:
    """Грубая оценка токенов: 4 символа на токен (названа в отчёте)."""
    return max(1, len(text) // 4)


def _hits_of(result) -> list[dict]:
    """Привести выдачу любой операции к списку адресов.

    `entity_card` возвращает словарь с вложенными списками (`below.members`,
    `used_by.callers`), поэтому плоский обход `result` его не видел — карточка
    считалась пустой (замер: card 0 при живых ответах). Здесь обход рекурсивный,
    а адрес берётся там, где он есть: `path` + `line`/`start_line`.
    """
    out: list[dict] = []
    if not isinstance(result, dict):
        return out

    def walk(value) -> None:
        if isinstance(value, dict):
            path = value.get("path") or value.get("file") or ""
            if path:
                out.append({
                    "path": str(path),
                    "line": int(value.get("start_line") or value.get("line") or 0),
                    "kind": str(value.get("kind") or value.get("node_kind")
                                or value.get("source_kind") or ""),
                })
            for item in value.values():
                walk(item)
            return
        if isinstance(value, list):
            for item in value:
                walk(item)

    walk(result.get("result"))
    return out


def _match(hits: list[dict], expect: list[str], top: int) -> dict:
    """Найти ожидаемые пути в первых `top` хитах."""
    found: list[dict] = []
    for pos, hit in enumerate(hits[:top], start=1):
        for want in expect:
            if want.replace("\\", "/") in hit["path"].replace("\\", "/"):
                found.append({"expect": want, "rank": pos, "path": hit["path"],
                              "line": hit["line"]})
                break
    return {
        "matched": bool(found),
        "found": found,
        "best_rank": min((f["rank"] for f in found), default=0),
    }


def _hit_stats(hits: list[dict], expect: list[str], top: int) -> dict:
    """Попадание и соседство: recall@k и сколько не-кода стоит выше ответа.

    Зачем отдельно от `best_rank`. Замер 09.12.2026: перевод векторного запроса
    дал +1 попадание в топ-10 и +1 первое место, но ухудшил recall@5 (Q05
    съехал с 5 на 7). В двух прежних числах («попаданий в топ-10» и средний
    ранг по попавшим») это не видно: первое не отличает «нашли на девятом» от
    «не нашли», второе скрывает промахи. Поэтому считаются оба сразу.

    `noncode_above` считает слоты выше правильного ответа, занятые не кодом:
    именно они делают из найденного факта дорогой (агент читает сверху).
    """
    match = _match(hits, expect, top)
    best = match["best_rank"]
    above = 0
    if best:
        for hit in hits[: best - 1]:
            if not is_parse_lang(hit["path"]):
                above += 1
    match["noncode_above"] = above
    match["noncode_in_top"] = sum(1 for h in hits[:top] if not is_parse_lang(h["path"]))
    return match


def run(cfg_path: str, top: int = 10) -> dict:
    cfg = load_config(cfg_path)
    facade = Facade(cfg, watch=False)
    started = time.time()
    rows: list[dict] = []
    for q in QUESTIONS:
        row: dict = {"id": q["id"], "ask": q["ask"], "query": q["query"],
                     "expect": q["expect"]}
        t0 = time.perf_counter()
        res = facade.op_search(q["query"], limit=top, with_text=False)
        ms = int((time.perf_counter() - t0) * 1000)
        hits = _hits_of(res)
        row["search"] = {
            "ms": ms,
            "hits": len(hits),
            "tokens": _tokens(json.dumps(res, ensure_ascii=False)),
            "found": res.get("found"),
            **_hit_stats(hits, q["expect"], top),
            "top": [f"{h['path']}:{h['line']}" for h in hits[:top]],
            "limits": res.get("limits") or [],
        }
        t0 = time.perf_counter()
        sym = None
        sym_name = q["symbol"]
        best = None
        best_name = q["symbol"]
        for candidate in ([q["symbol"]] + list(q.get("symbols") or [])):
            probe = facade.op_symbol(candidate, limit=top)
            pm = _match(_hits_of(probe), q["expect"], top)
            if pm["matched"]:
                sym, sym_name, best = probe, candidate, pm
                break
            if sym is None and probe.get("found"):
                sym, sym_name, best = probe, candidate, pm
        if sym is None:
            sym = facade.op_symbol(q["symbol"], limit=top)
        ms = int((time.perf_counter() - t0) * 1000)
        shits = _hits_of(sym)
        row["symbol"] = {
            "ms": ms,
            "name": sym_name,
            "hits": len(shits),
            "tokens": _tokens(json.dumps(sym, ensure_ascii=False)),
            "found": sym.get("found"),
            **(best or _match(shits, q["expect"], top)),
            "top": [f"{h['path']}:{h['line']}" for h in shits[:top]],
        }
        # Карточка сущности есть только в новой сборке: отсутствие операции —
        # не ошибка замера, а признак старой версии (поле остаётся пустым).
        card = getattr(facade, "op_entity_card", None)
        if callable(card):
            t0 = time.perf_counter()
            try:
                cres = card(row["symbol"]["name"] or q["symbol"], limit=top)
                cms = int((time.perf_counter() - t0) * 1000)
                chits = _hits_of(cres)
                row["entity_card"] = {
                    "ms": cms, "hits": len(chits),
                    "tokens": _tokens(json.dumps(cres, ensure_ascii=False)),
                    "found": cres.get("found"),
                    **_match(chits, q["expect"], top),
                }
            except Exception as exc:  # noqa: BLE001 — карточка не обязательна
                row["entity_card"] = {"error": f"{type(exc).__name__}: {exc}"}
        row["hit"] = bool(row["search"]["matched"] or row["symbol"]["matched"]
                          or (row.get("entity_card") or {}).get("matched"))
        rows.append(row)

    hits = sum(1 for r in rows if r["hit"])
    search_ranks = [r["search"]["best_rank"] for r in rows]
    matched = [k for k in search_ranks if k > 0]
    recall_at = {str(k): sum(1 for r in search_ranks if 0 < r <= k)
                 for k in (1, 3, 5, 10)}
    cap = getattr(facade, "capability", None)
    if callable(cap):
        try:
            cap = cap()
        except Exception:  # noqa: BLE001 — метка не обязательна
            cap = None
    return {
        "index_rev": facade.current_rev(),
        "capability": cap,
        "top": top,
        "questions": len(rows),
        "hits": hits,
        "hit_rate": round(hits / max(1, len(rows)), 3),
        "search_only_hits": sum(1 for r in rows if r["search"]["matched"]),
        # recall@k и соседство (замер 09.12.2026): одна цифра «в топ-10»
        # скрывала и промахи, и регрессию порядка.
        "recall_at": recall_at,
        "mean_rank": round(sum(matched) / len(matched), 2) if matched else 0.0,
        "noncode_above": sum(r["search"].get("noncode_above", 0) for r in rows),
        "noncode_in_top": sum(r["search"].get("noncode_in_top", 0) for r in rows),
        "symbol_only_hits": sum(1 for r in rows if r["symbol"]["matched"]),
        "entity_card_hits": sum(1 for r in rows
                                if (r.get("entity_card") or {}).get("matched")),
        "elapsed_ms": int((time.time() - started) * 1000),
        "rows": rows,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", required=True,
                    help="конфиг корпуса (config/*.yaml)")
    ap.add_argument("--out", default="", help="куда записать JSON")
    ap.add_argument("--label", default="", help="метка прогона (old/new)")
    ap.add_argument("--top", type=int, default=10)
    args = ap.parse_args()
    data = run(args.project, args.top)
    data["label"] = args.label
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8", newline="\n")
    print(f"[{args.label or 'run'}] rev={data['index_rev']} "
          f"попаданий {data['hits']}/{data['questions']} "
          f"(search {data['search_only_hits']}, symbol {data['symbol_only_hits']}, "
          f"card {data['entity_card_hits']}) за {data['elapsed_ms']} мс")
    rec = data["recall_at"]
    print(f"  search recall: @1 {rec['1']} · @3 {rec['3']} · @5 {rec['5']} · "
          f"@10 {rec['10']} · средний ранг {data['mean_rank']} · "
          f"не-код в топ-{data['top']} {data['noncode_in_top']}, "
          f"выше ответа {data['noncode_above']}")
    for row in data["rows"]:
        mark = "+" if row["hit"] else "-"
        print(f"  {mark} {row['id']} {row['ask']}: "
              f"search={'да' if row['search']['matched'] else 'нет'}"
              f"(rank {row['search']['best_rank']}), "
              f"symbol={'да' if row['symbol']['matched'] else 'нет'}"
              f"(rank {row['symbol']['best_rank']})")
    return 0 if data["hits"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
