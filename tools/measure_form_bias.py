#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Form bias в ранжировании RAGRAF: аудит без правки поиска (form-bias-ranking).

Карточка 14j `form-bias-ranking` (arXiv:2612.24877): ретриверы систематически
предпочитают короткие пассажи длинным, свидетельство в начале документа,
буквальное совпадение терминов, определённый стиль. Здесь это измеряется на
выдачах самого RAGRAF: `op_search` top-k на наборе вопросов, текст каждого
хита — из `chunk_text`.

Что считается:
  * на хит — длина (символы), позиция первого слова вопроса (`term_pos`),
    доля слов вопроса (`lex_share`, та же основа 5 букв, что в
    `evidence.coverage`, но без округления), доля в префиксе `--prefix`
    (`prefix_share`), стиль (fence | table | heading | list | prose),
    `material` и `source_kind` из ответа поиска;
  * агрегаты — Spearman(rank, len), Spearman(score, len), Spearman(score,
    lex_share), Spearman(rank, term_pos), Spearman(score, prefix_share); длина
    ранга-1 против средней; по стилям и material — средний перцентиль ранга и
    нормированный скор (score / max score вопроса);
  * контроль формы (переранжирование ВЫДАННЫХ хитов, индекс не меняется):
      - `length_norm`: score / (max(len, 40) / median_len)**alpha (alpha=0.5);
      - `truncate`: score * clip((prefix_share + 0.05) / (lex_share + 0.05),
        0.1, 1.0) — свидетельство, найденное только за префиксом, теряет форму.
    Для каждого контроля: overlap@k со исходным порядком, число смен ранга-1,
    золотые метрики (recall@5/@10, MRR по `expect`-подстрокам пути) до/после.

Запуск:
    python tools/measure_form_bias.py -p config/ragraf.yaml \\
        --questions .work/bench-questions-ragraf.json \\
        --out .work/bench-form-bias-ragraf.json --label ragraf-auto
    python tools/measure_form_bias.py -p config/ragraf.yaml \\
        --eval bench/eval.yaml --mode code --out .work/bench-form-bias-eval.json

Ничего не меняет: только читает индекс (Facade(watch=False)) и пишет отчёт.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf.config import load as load_config  # noqa: E402
from ragraf.evidence import words as _question_words  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

#: Стили разметки в порядке приоритета: первый найденный — основной.
STYLES = ("fence", "table", "heading", "list", "prose")
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+\S")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+\S")


def _present(word: str, text: str) -> bool:
    """Слово есть в тексте: точно или по основе первых пяти букв (как в evidence)."""
    if not word:
        return False
    if word in text:
        return True
    if len(word) >= 6:
        return word[:5] in text
    return False


def word_share(question: str, text: str) -> float | None:
    """Доля значимых слов вопроса в тексте без округления; None — слов нет."""
    wanted = _question_words(question)
    if not wanted:
        return None
    body = str(text or "").lower()
    found = sum(1 for word in wanted if _present(word, body))
    return found / len(wanted)


def term_position(question: str, text: str) -> float | None:
    """Позиция первого вхождения слова вопроса (0..1 от длины); None — не найдено.

    Основа та же, что в `_present`: точное слово или первые пять букв. Позиция
    делится на длину текста — короткий пассаж с термином в начале даёт ~0,
    длинный с термином в конце — ~1.
    """
    wanted = _question_words(question)
    body = str(text or "").lower()
    if not wanted or not body:
        return None
    best: int | None = None
    for word in wanted:
        pos = body.find(word)
        if pos < 0 and len(word) >= 6:
            pos = body.find(word[:5])
        if pos >= 0 and (best is None or pos < best):
            best = pos
    if best is None:
        return None
    return round(best / len(body), 4)


def text_style(text: str) -> dict[str, Any]:
    """Стиль разметки: основной из STYLES и флаги (fence/table/heading/list)."""
    body = str(text or "")
    lines = body.splitlines()
    has_fence = "```" in body
    has_table = sum(1 for line in lines if line.count("|") >= 2) >= 2
    has_heading = any(_HEADING.match(line) for line in lines)
    has_list = sum(1 for line in lines if _BULLET.match(line)) >= 2
    flags = {"fence": has_fence, "table": has_table,
             "heading": has_heading, "list": has_list}
    primary = "prose"
    for name in STYLES:
        if name in flags and flags[name]:
            primary = name
            break
    return {"style": primary, "style_flags": flags}


def hit_features(question: str, text: str, *, prefix: int = 400) -> dict[str, Any]:
    """Форма выданного пассажа относительно вопроса (без модели)."""
    body = str(text or "")
    chars = len(body)
    share = word_share(question, body)
    prefix_body = body[:max(1, int(prefix))]
    return {
        "chars": chars,
        "term_pos": term_position(question, body),
        "lex_share": None if share is None else round(share, 6),
        "prefix_share": None if share is None else round(
            word_share(question, prefix_body) or 0.0, 6),
        **text_style(body),
    }


def _ranks(values: list[float]) -> list[float]:
    """Ранги 1..n со средним при связях (детерминированно)."""
    n = len(values)
    order = sorted(range(n), key=lambda i: (values[i], i))
    out = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            out[order[k]] = avg
        i = j + 1
    return out


def spearman(xs: list[float], ys: list[float]) -> float | None:
    """Коэффициент Спирмена; None при n<3 или нулевой дисперсии одной из сторон."""
    if len(xs) != len(ys) or len(xs) < 3:
        return None
    rx, ry = _ranks([float(x) for x in xs]), _ranks([float(y) for y in ys])
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    dx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    dy = math.sqrt(sum((b - my) ** 2 for b in ry))
    if dx == 0 or dy == 0:
        return None
    return round(num / (dx * dy), 4)


def _mean(values: list[float]) -> float | None:
    clean = [float(v) for v in values if v is not None]
    if not clean:
        return None
    return round(sum(clean) / len(clean), 4)


def _gold_of(order: list[dict[str, Any]], expect: list[str]) -> dict[str, Any]:
    """Золотые метрики одного вопроса для данного порядка хитов."""
    if not expect:
        return {"rank": 0, "hit": False, "rr": 0.0}
    for pos, hit in enumerate(order, start=1):
        path = str(hit.get("path") or "").replace("\\", "/")
        if any(str(e).replace("\\", "/") in path for e in expect):
            return {"rank": pos, "hit": True, "rr": round(1.0 / pos, 4)}
    return {"rank": 0, "hit": False, "rr": 0.0}


def gold_summary(golds: list[dict[str, Any]]) -> dict[str, Any]:
    """Сводка золотых метрик по вопросам (recall@5/@10, MRR)."""
    n = len(golds)
    if not n:
        return {"questions": 0, "recall_at_5": 0, "recall_at_10": 0, "mrr": 0.0}
    return {
        "questions": n,
        "recall_at_5": sum(1 for g in golds if 0 < int(g["rank"]) <= 5),
        "recall_at_10": sum(1 for g in golds if 0 < int(g["rank"]) <= 10),
        "mrr": round(sum(float(g["rr"]) for g in golds) / n, 4),
    }


def apply_control(hits: list[dict[str, Any]], name: str, *,
                  alpha: float = 0.5, prefix: int = 400) -> list[dict[str, Any]]:
    """Переранжировать выданные хиты контролем формы; tie-break — исходный ранг.

    `length_norm` — score / (max(chars,40)/median_chars)**alpha:
    длинный пассаж не получает преимущество только за счёт длины (или наоборот).
    `truncate` — score * clip((prefix_share+0.05)/(lex_share+0.05), 0.1, 1.0):
    свидетельство, найденное только за префиксом `prefix`, теряет форму.
    """
    if not hits:
        return []
    if name == "length_norm":
        lens = sorted(max(1, int(h.get("chars") or 0)) for h in hits)
        median = float(lens[len(lens) // 2]) if lens else 1.0
        denom = max(median, 40.0)

        def key(h: dict[str, Any]) -> tuple[float, int]:
            chars = max(40.0, float(h.get("chars") or 0))
            score = float(h.get("score") or 0.0) / ((chars / denom) ** float(alpha))
            return (-score, int(h.get("rank") or 0))
    elif name == "truncate":
        def key(h: dict[str, Any]) -> tuple[float, int]:
            full = h.get("lex_share")
            pref = h.get("prefix_share")
            full_f = float(full) if full is not None else 0.0
            pref_f = float(pref) if pref is not None else 0.0
            ratio = (pref_f + 0.05) / (full_f + 0.05)
            ratio = min(1.0, max(0.1, ratio))
            score = float(h.get("score") or 0.0) * ratio
            return (-score, int(h.get("rank") or 0))
    else:
        raise ValueError(f"неизвестный контроль формы: {name!r}")
    return sorted(hits, key=key)


def _overlap(before: list[dict[str, Any]], after: list[dict[str, Any]],
             top: int) -> float:
    a = {(h.get("chunk_id"), h.get("path"), h.get("rank")) for h in before[:top]}
    b = {(h.get("chunk_id"), h.get("path"), h.get("rank")) for h in after[:top]}
    if not before and not after:
        return 1.0
    union = a | b
    return round(len(a & b) / len(union), 4) if union else 1.0


def summarize(questions_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Агрегаты bias по всем вопросам и хитам."""
    spears: dict[str, list[float]] = {
        "rank_len": [], "score_len": [], "score_lex": [],
        "rank_term": [], "score_prefix": [],
    }
    pooled_len: list[float] = []
    pooled_rank: list[float] = []
    pooled_score: list[float] = []
    pooled_lex: list[float] = []
    pooled_lex_score: list[float] = []
    rank1_len: list[float] = []
    mean_len: list[float] = []
    style_slot: dict[str, list[dict[str, Any]]] = {}
    material_slot: dict[str, list[dict[str, Any]]] = {}
    no_words = 0
    no_text = 0
    for row in questions_rows:
        hits = row.get("hits") or []
        no_words += int(row.get("no_words") or 0)
        no_text += int(row.get("no_text") or 0)
        lens = [float(h["chars"]) for h in hits]
        scores = [float(h["score"]) for h in hits]
        ranks = [float(h["rank"]) for h in hits]
        def _add(name: str, xs: list[float], ys: list[float]) -> None:
            val = spearman(xs, ys)
            if val is not None:
                spears[name].append(val)

        _add("rank_len", ranks, lens)
        _add("score_len", scores, lens)
        with_lex = [h for h in hits if h.get("lex_share") is not None]
        _add("score_lex", [float(h["score"]) for h in with_lex],
             [float(h["lex_share"]) for h in with_lex])
        with_term = [h for h in hits if h.get("term_pos") is not None]
        _add("rank_term", [float(h["rank"]) for h in with_term],
             [float(h["term_pos"]) for h in with_term])
        with_pref = [h for h in hits if h.get("prefix_share") is not None]
        _add("score_prefix", [float(h["score"]) for h in with_pref],
             [float(h["prefix_share"]) for h in with_pref])
        if hits:
            rank1_len.append(lens[0])
            mean_len.append(sum(lens) / len(lens))
        top_score = max(scores) if scores else 1.0
        n = len(hits)
        for h in hits:
            h = dict(h)
            h["percentile"] = round(1.0 - (float(h["rank"]) - 1) / max(1, n - 1), 4)
            h["norm_score"] = round(float(h["score"]) / top_score, 4) if top_score else 0.0
            style_slot.setdefault(str(h.get("style") or "prose"), []).append(h)
            material_slot.setdefault(str(h.get("material") or "?"), []).append(h)
        pooled_len.extend(lens)
        pooled_rank.extend(ranks)
        pooled_score.extend(scores)
        for h in hits:
            if h.get("lex_share") is not None:
                pooled_lex.append(float(h["lex_share"]))
                pooled_lex_score.append(float(h["score"]))

    def _bucket(slot: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for name in sorted(slot):
            items = slot[name]
            out[name] = {
                "hits": len(items),
                "mean_percentile": _mean([h["percentile"] for h in items]),
                "mean_norm_score": _mean([h["norm_score"] for h in items]),
                "mean_chars": _mean([float(h["chars"]) for h in items]),
            }
        return out

    return {
        "spearman_means": {k: _mean(v) for k, v in spears.items()},
        "spearman_counts": {k: len(v) for k, v in spears.items()},
        "rank1_len_vs_mean_ratio": (
            round(sum(rank1_len) / sum(mean_len), 4)
            if mean_len and sum(mean_len) > 0 else None),
        "by_style": _bucket(style_slot),
        "by_material": _bucket(material_slot),
        "pooled_spearman": {
            "rank_len": spearman(pooled_rank, pooled_len),
            "score_len": spearman(pooled_score, pooled_len),
            "score_lex": spearman(pooled_lex_score, pooled_lex),
        },
        "no_words": no_words,
        "no_text": no_text,
    }


def load_eval(path: str) -> list[dict[str, Any]]:
    """Вопросы bench/eval.yaml: id, question, expect (path/paths)."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out: list[dict[str, Any]] = []
    for item in data.get("questions") or []:
        expect = item.get("expect") or {}
        paths = list(expect.get("paths") or [])
        if expect.get("path"):
            paths.insert(0, str(expect["path"]))
        out.append({
            "id": str(item.get("id") or ""),
            "query": str(item.get("question") or ""),
            "expect": [str(p).replace("\\", "/") for p in paths],
        })
    return out


def load_json_questions(path: str) -> list[dict[str, Any]]:
    """Вопросы JSON-набора (query/expect — формат bench_corpus_questions)."""
    data = json.loads(Path(path).read_text(encoding="utf-8")) or {}
    out: list[dict[str, Any]] = []
    for q in data.get("questions") or []:
        out.append({
            "id": str(q.get("id") or ""),
            "query": str(q.get("query") or q.get("ask") or ""),
            "expect": [str(p).replace("\\", "/") for p in (q.get("expect") or [])],
        })
    return out


def run(facade: Any, items: list[dict[str, Any]], *, top: int = 10,
        mode: str = "auto", alpha: float = 0.5, prefix: int = 400) -> dict[str, Any]:
    """Полный проход: поиск top-k, признаки формы, агрегаты, контроли."""
    rev = facade.current_rev()
    questions_rows: list[dict[str, Any]] = []
    controls_acc: dict[str, dict[str, Any]] = {
        "length_norm": {"overlap": [], "rank1_changed": 0,
                        "before": [], "after": []},
        "truncate": {"overlap": [], "rank1_changed": 0,
                     "before": [], "after": []},
    }
    for item in items:
        query = item["query"]
        res = facade.op_search(query, limit=top, mode=mode)
        raw = [h for h in (res.get("result") or []) if isinstance(h, dict)]
        ids = [str(h.get("chunk_id") or "") for h in raw if h.get("chunk_id")]
        texts = facade.lexvec.chunk_texts(rev, ids) if ids else {}
        hits: list[dict[str, Any]] = []
        no_text = 0
        for pos, h in enumerate(raw, start=1):
            text = texts.get(str(h.get("chunk_id") or ""), "")
            if not text:
                no_text += 1
            feats = hit_features(query, text, prefix=prefix)
            hits.append({
                "rank": pos,
                "chunk_id": str(h.get("chunk_id") or ""),
                "path": str(h.get("path") or ""),
                "start_line": int(h.get("start_line") or 0),
                "score": float(h.get("score") or 0.0),
                "source_kind": str(h.get("source_kind") or ""),
                "material": h.get("material") or "",
                **feats,
            })
        q_words = _question_words(query)
        row: dict[str, Any] = {
            "id": item.get("id") or "",
            "query": query,
            "expect": list(item.get("expect") or []),
            "hits": hits,
            "no_text": no_text,
            "no_words": 0 if q_words else 1,
        }
        questions_rows.append(row)
        expect = list(item.get("expect") or [])
        if expect:
            before = _gold_of(hits, expect)
            for name, kw in (("length_norm", {"alpha": alpha}),
                             ("truncate", {"prefix": prefix})):
                order = apply_control(hits, name, **kw)
                slot = controls_acc[name]
                slot["overlap"].append(_overlap(hits, order, top))
                if hits and order and order[0].get("chunk_id") != hits[0].get("chunk_id"):
                    slot["rank1_changed"] += 1
                slot["before"].append(before)
                slot["after"].append(_gold_of(order, expect))
        else:
            for name in ("length_norm", "truncate"):
                order = apply_control(hits, name, alpha=alpha, prefix=prefix)
                slot = controls_acc[name]
                slot["overlap"].append(_overlap(hits, order, top))
                if hits and order and order[0].get("chunk_id") != hits[0].get("chunk_id"):
                    slot["rank1_changed"] += 1

    controls: dict[str, Any] = {}
    for name, slot in controls_acc.items():
        gold_used = bool(slot["before"])
        controls[name] = {
            "params": ({"alpha": alpha} if name == "length_norm"
                       else {"prefix": prefix}),
            "overlap_at_k_mean": _mean(slot["overlap"]),
            "rank1_changed": int(slot["rank1_changed"]),
            "questions": len(questions_rows),
            "gold_before": gold_summary(slot["before"]) if gold_used else None,
            "gold_after": gold_summary(slot["after"]) if gold_used else None,
        }
    return {
        "corpus": getattr(getattr(facade, "cfg", None), "project", "") or "",
        "index_rev": rev,
        "mode": mode,
        "top": top,
        "questions_count": len(questions_rows),
        "metrics": summarize(questions_rows),
        "controls": controls,
        "questions": questions_rows,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-p", "--project", required=True, help="конфиг корпуса")
    ap.add_argument("--questions", default="", help="JSON-набор (query/expect)")
    ap.add_argument("--eval", dest="eval_path", default="", help="bench/eval.yaml")
    ap.add_argument("--mode", default="auto", choices=["auto", "code", "docs", "themes"])
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--alpha", type=float, default=0.5)
    ap.add_argument("--prefix", type=int, default=400)
    ap.add_argument("--out", default="")
    ap.add_argument("--label", default="")
    ap.add_argument("--json", action="store_true", help="печать JSON целиком")
    args = ap.parse_args(argv)
    items: list[dict[str, Any]] = []
    if args.questions:
        items.extend(load_json_questions(args.questions))
    if args.eval_path:
        items.extend(load_eval(args.eval_path))
    if not items:
        print("нужен набор вопросов: --questions или --eval", file=sys.stderr)
        return 2
    cfg = load_config(args.project)
    facade = Facade(cfg, tool="measure_form_bias", telemetry=False, watch=False)
    try:
        data = run(facade, items, top=args.top, mode=args.mode,
                   alpha=args.alpha, prefix=args.prefix)
    finally:
        facade.close()
    data["label"] = args.label
    data["questions_source"] = {"questions": args.questions, "eval": args.eval_path}
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8", newline="\n")
    if args.json:
        print(text)
        return 0
    met = data["metrics"]
    sp = met["spearman_means"]
    print(f"[{args.label or 'run'}] rev={data['index_rev']} вопросов "
          f"{data['questions_count']} top={data['top']} mode={data['mode']}")
    print("  Spearman(среднее по вопросам): rank~len "
          f"{sp['rank_len']} · score~len {sp['score_len']} · "
          f"score~lex_share {sp['score_lex']} · rank~term_pos {sp['rank_term']} · "
          f"score~prefix_share {sp['score_prefix']}")
    print(f"  длина ранга-1 / средняя: {met['rank1_len_vs_mean_ratio']} · "
          f"no_words {met['no_words']} · no_text {met['no_text']}")
    print("  по стилям (доля, средний перцентиль, норм. скор, ср. длина):")
    for name, slot in met["by_style"].items():
        print(f"    {name:<8} {slot['hits']:>3}  {slot['mean_percentile']}  "
              f"{slot['mean_norm_score']}  {slot['mean_chars']}")
    print("  по material:")
    for name, slot in met["by_material"].items():
        print(f"    {name:<8} {slot['hits']:>3}  {slot['mean_percentile']}  "
              f"{slot['mean_norm_score']}  {slot['mean_chars']}")
    for name, ctl in data["controls"].items():
        print(f"  контроль {name} {ctl['params']}: overlap@k {ctl['overlap_at_k_mean']} · "
              f"смена ранга-1 {ctl['rank1_changed']}/{ctl['questions']} · "
              f"gold до {ctl['gold_before']} → после {ctl['gold_after']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
