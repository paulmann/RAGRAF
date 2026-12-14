#!/usr/bin/env python
"""Перенос правил поиска на другой корпус: те же правила, другой код.

Зачем. Все правила поиска (вес канала терминов, канал имён, вес вида файла,
канон по плотности родителя) выбраны на одном корпусе C#. Пока это так, максимум,
что можно утверждать, — «на своих десяти вопросах 10/10»; переносится ли правило
или это подгонка, решает только прогон на другом корпусе БЕЗ изменения значений.

Набор вопросов задаётся файлом JSON:

    {"corpus": "чем это", "questions": [
        {"id": "S01", "ask": "как спросил бы человек",
         "query": "запрос в индекс", "expect": ["подстрока пути", ...]}, ...]}

Ожидание — подстрока пути (как в bench_csharp_queries.py): вопрос засчитан, если
в первых `--top` хитах `search` встретился путь, содержащий любую из подстрок.

Что печатается: recall@1/@3/@5/@10, средний ранг попадания, доля не-кода в
топ-10 и сколько не-кода стоит выше правильного ответа. Ни одного изменения
настроек инструмент не делает: он только читает индекс.

Запуск:
    python tools/bench_corpus_questions.py -p config/md.scribe.yaml \
        --questions .work/bench-questions-scribe.json --out .work/bench-x.json --label scribe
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


def _paths(result: dict) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    for item in result.get("result") or []:
        if isinstance(item, dict) and item.get("path"):
            out.append((str(item["path"]).replace("\\", "/"), int(item.get("start_line") or 0)))
    return out


def _run(cfg_path: str, questions: list[dict], top: int, mode: str = "auto") -> dict:
    cfg = load_config(cfg_path)
    facade = Facade(cfg, watch=False)
    started = time.time()
    rows: list[dict] = []
    for q in questions:
        t0 = time.perf_counter()
        res = facade.op_search(q["query"], limit=top, mode=mode)
        ms = int((time.perf_counter() - t0) * 1000)
        hits = _paths(res)
        best = 0
        best_path = ""
        for pos, (path, _line) in enumerate(hits[:top], start=1):
            if any(str(e).replace("\\", "/") in path for e in q["expect"]):
                best, best_path = pos, path
                break
        noncode = sum(1 for path, _ in hits[:top] if not is_parse_lang(path))
        above = sum(1 for path, _ in hits[: best - 1] if not is_parse_lang(path)) if best else 0
        rows.append({
            "id": q["id"], "ask": q.get("ask") or q["query"], "query": q["query"],
            "expect": q["expect"], "rank": best, "path": best_path, "ms": ms,
            "hits": len(hits), "noncode_top": noncode, "noncode_above": above,
            "top": [p for p, _ in hits[:3]],
        })
    ranks = [r["rank"] for r in rows]
    matched = [r for r in ranks if r > 0]
    return {
        "corpus": cfg.project,
        "index_rev": facade.current_rev(),
        "capability": facade.capability() if hasattr(facade, "capability") else None,
        "questions": len(rows),
        "found": len(matched),
        "recall_at": {str(k): sum(1 for r in ranks if 0 < r <= k) for k in (1, 3, 5, 10)},
        "mean_rank": round(sum(matched) / len(matched), 2) if matched else 0.0,
        "noncode_top": sum(r["noncode_top"] for r in rows),
        "noncode_above": sum(r["noncode_above"] for r in rows),
        "elapsed_ms": int((time.time() - started) * 1000),
        "rows": rows,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", required=True, help="конфиг корпуса")
    ap.add_argument("--questions", required=True, help="JSON с набором вопросов")
    ap.add_argument("--out", default="")
    ap.add_argument("--label", default="")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--mode", default="auto", choices=["auto", "code", "docs", "themes"],
                    help="режим поиска: базовая таблица меряет auto и code")
    args = ap.parse_args()
    payload = json.loads(Path(args.questions).read_text(encoding="utf-8"))
    data = _run(args.project, payload.get("questions") or [], args.top, args.mode)
    data["label"] = args.label
    data["corpus_note"] = payload.get("corpus", "")
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8", newline="\n")
    rec = data["recall_at"]
    print(f"[{args.label or 'run'}] {data['corpus']} rev={data['index_rev']} "
          f"попаданий {data['found']}/{data['questions']}")
    print(f"  recall @1 {rec['1']} · @3 {rec['3']} · @5 {rec['5']} · @10 {rec['10']} · "
          f"средний ранг {data['mean_rank']} · не-код {data['noncode_top']} "
          f"(выше ответа {data['noncode_above']})")
    for row in data["rows"]:
        mark = "+" if row["rank"] else "-"
        shown = row["path"] or ", ".join(row["top"][:2])
        print(f"  {mark} {row['id']} {row['ask'][:46]:<46} ранг {row['rank']}  {shown}")
    return 0 if data["found"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
