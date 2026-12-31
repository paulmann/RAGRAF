#!/usr/bin/env python
"""Замер гейта переписывания запроса (карточка query-rewrite-gate, 28.12.2026).

Сравнивает на одном наборе вопросов и одной конфигурации:
  1. исходный запрос (базовая линия);
  2. детерминированную нормализацию + глоссарий/синонимы корпуса;
  3. LLM-rewrite настроенной сильной моделью (если доступна);
  4. LLM-rewrite локальной моделью 4B/35B (если локальный провайдер доступен).

Метрики: попадание, recall@1/@3/@5/@10, средний ранг; для LLM-вариантов —
задержка и оценка токенов на запрос, признаки утечки (пути, числа,
идентификаторы, похожие на секреты строки и совпадения с хранилищем секретов
через `secretscan.find_in_text` — значения не печатаются).

Настройки поиска не меняются. Запуск:

    python tools/measure_query_rewrite.py -p config/ragraf.yaml \
        --questions .work/bench-questions-ragraf.json \
        --out .work/bench-query-rewrite-gate-2026-12-28.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf import queryrewrite, rerank  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

SYSTEM = (
    "Ты переписываешь вопрос пользователя в короткий поисковый запрос по "
    "репозиторию кода. Верни ТОЛЬКО поисковый запрос одной строкой, без "
    "кавычек и пояснений. Не добавляй пути файлов, числа и имена, которых "
    "нет в вопросе."
)


def _clean_rewrite(text: str, original: str) -> str:
    line = str(text or "").strip().splitlines()
    out = line[0].strip().strip('"').strip("'").strip("`").strip() if line else ""
    if not out:
        return original
    return out[:400]


def _secret_scanner():
    """Функция сверки с хранилищем секретов (имя записи, не значение)."""
    try:
        from ragraf import secretscan
        from ragraf.vault import Vault

        vault = Vault()
        return lambda text: secretscan.find_in_text(vault, text)
    except Exception as exc:  # noqa: BLE001 — хранилище недоступно -> названо
        return lambda _text: ("", f"unavailable: {type(exc).__name__}")


def _local_probe() -> dict:
    """Проверить, отвечает ли локальный OpenAI-совместимый провайдер (Ollama)."""
    import urllib.request

    try:
        req = urllib.request.Request("http://127.0.0.1:11434/v1/models",
                                     headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=2.0) as resp:  # noqa: S310
            body = resp.read().decode("utf-8", "replace")
        data = json.loads(body or "{}")
        models = [str(m.get("id") or "") for m in data.get("data") or []
                  if isinstance(m, dict)]
        return {"available": bool(models), "models": models[:20],
                "reason": "" if models else "локальный провайдер не вернул моделей"}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "models": [],
                "reason": f"локальный провайдер 127.0.0.1:11434 недоступен: "
                          f"{type(exc).__name__}"}


def _make_llm_client(local_model: str = ""):
    from ragraf import llm as llm_mod

    cfg = llm_mod.load_config()
    if local_model:
        cfg = replace(cfg, enabled=True, provider="local", model=local_model,
                      base_url="http://127.0.0.1:11434/v1", secret_name="",
                      timeout_seconds=30.0, max_attempts=1, cache_enabled=False)
    else:
        cfg = replace(cfg, timeout_seconds=30.0, max_attempts=1, cache_enabled=False)
    state = llm_mod.describe(cfg)
    if not state.get("configured"):
        return None, str(state.get("reason") or state.get("code") or "not_configured")
    return llm_mod.LLMClient(config=cfg), ""


def _rewrite_with_llm(client, query: str) -> dict:
    started = time.perf_counter()
    try:
        result = client.complete(query, system=SYSTEM, purpose="query-rewrite")
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {getattr(exc, 'code', '')} {exc}"[:300],
                "text": "", "ms": int((time.perf_counter() - started) * 1000),
                "tokens_est": 0}
    ms = int((time.perf_counter() - started) * 1000)
    text = str((result or {}).get("text") or "")
    tokens = int((len(SYSTEM) + len(query) + len(text)) / 4)
    return {"ok": True, "text": _clean_rewrite(text, query), "ms": ms,
            "tokens_est": tokens, "cached": bool((result or {}).get("cached"))}


def _evaluate_variant(facade: Facade, questions: list[dict], rewriter,
                      top: int, mode: str, rewrite_ms: list[int],
                      rewrite_tokens: list[int], leaks: dict,
                      secret_scan) -> dict:
    rows: list[dict] = []
    ranks: list[int] = []
    for q in questions:
        original = q["query"]
        try:
            rewritten = rewriter(original)
        except Exception as exc:  # noqa: BLE001
            rewritten = original
            leak = {"leak": False, "error": f"{type(exc).__name__}: {exc}"}
        else:
            leak = (queryrewrite.detect_leak(original, rewritten, secret_scan)
                    if rewritten != original else {"leak": False, "paths": [],
                                                   "numbers": [], "identifiers": [],
                                                   "secret_like": False,
                                                   "secret_name": "",
                                                   "secret_status": "unchanged"})
        t0 = time.perf_counter()
        res = facade.op_search(rewritten, limit=top, mode=mode)
        search_ms = int((time.perf_counter() - t0) * 1000)
        paths = [str(h.get("path") or "") for h in (res.get("result") or [])
                 if isinstance(h, dict)]
        # op_search отдаёт до fetch кандидатов (буфер под дедупликацию), а не
        # ровно limit — для честного «попадания в топ» режем по top, как это
        # делает bench_corpus_questions.py.
        rank = rerank.rank_of_paths(paths[:top], q.get("expect") or [])
        ranks.append(rank)
        if leak.get("leak"):
            leaks["count"] += 1
            leaks["rows"].append({"id": q.get("id"), "original": original,
                                  "rewritten": rewritten,
                                  "signals": {k: leak.get(k) for k in
                                              ("paths", "numbers", "identifiers",
                                               "secret_like", "secret_name",
                                               "secret_status")}})
        rows.append({
            "id": q.get("id"), "original": original, "rewritten": rewritten,
            "rank": rank, "search_ms": search_ms,
            "leak": bool(leak.get("leak")), "top": paths[:3],
        })
    summary = rerank.metrics(ranks)
    summary.update({
        "variant": "",
        "rewrite_ms_mean": (round(sum(rewrite_ms) / len(rewrite_ms), 1)
                            if rewrite_ms else 0.0),
        "tokens_est_mean": (round(sum(rewrite_tokens) / len(rewrite_tokens), 1)
                            if rewrite_tokens else 0.0),
        "leaks": leaks,
        "rows": rows,
    })
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml",
                    help="конфиг корпуса")
    ap.add_argument("--questions", default=".work/bench-questions-ragraf.json")
    ap.add_argument("--out", default=".work/bench-query-rewrite-gate-2026-12-28.json")
    ap.add_argument("--label", default="ragraf")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--modes", default="auto,code")
    ap.add_argument("--local-model", default="",
                    help="какая модель Ollama для локального rewrite (по умолчанию первая chat)")
    ap.add_argument("--no-llm", action="store_true",
                    help="не вызывать внешнюю сильную модель (локальная остаётся)")
    args = ap.parse_args()

    payload = json.loads(Path(args.questions).read_text(encoding="utf-8"))
    questions = payload.get("questions") or []
    cfg = load_config(args.project)
    facade = Facade(cfg, watch=False)
    rev = facade.current_rev()
    secret_scan = _secret_scanner()

    local = _local_probe()
    strong_client, strong_reason = (None, "--no-llm") if args.no_llm else _make_llm_client()
    local_name = str(args.local_model or "").strip()
    if not local_name:
        for candidate in local.get("models") or []:
            if "embed" not in candidate.lower():
                local_name = candidate
                break
        if not local_name and local.get("models"):
            local_name = str(local["models"][0])
    local_client, local_reason = (None, "локальный провайдер недоступен") if not local["available"] else _make_llm_client(
        local_model=local_name)
    if local_client is None and local["available"]:
        local_reason = local_reason or "локальная модель не настроена"

    results: dict = {}
    for mode in [m.strip() for m in args.modes.split(",") if m.strip()]:
        mode_results: dict = {}

        # 1. Исходный запрос.
        leaks = {"count": 0, "rows": []}
        base = _evaluate_variant(facade, questions, lambda q: q, args.top, mode,
                                 [], [], leaks, secret_scan)
        base["variant"] = "original"
        mode_results["original"] = base

        # 2. Детерминированная нормализация + глоссарий.
        det = {}
        for q in questions:
            rw = queryrewrite.deterministic_rewrite(q["query"], str(cfg.root))
            det[q.get("id", q["query"])] = rw
        leaks = {"count": 0, "rows": []}
        det_res = _evaluate_variant(
            facade, questions,
            lambda q: queryrewrite.deterministic_rewrite(q, str(cfg.root))["query"],
            args.top, mode, [], [], leaks, secret_scan)
        det_res["variant"] = "deterministic"
        det_res["rewrites"] = det
        mode_results["deterministic"] = det_res

        # 3. LLM-rewrite сильной моделью.
        if strong_client is not None:
            ms: list[int] = []
            tokens: list[int] = []
            errors: list[dict] = []
            cache: dict[str, str] = {}

            def strong_rewriter(text: str) -> str:
                if text in cache:
                    return cache[text]
                out = _rewrite_with_llm(strong_client, text)
                if not out["ok"]:
                    errors.append({"id": text, "error": out["error"]})
                    cache[text] = text
                    return text
                ms.append(out["ms"])
                tokens.append(out["tokens_est"])
                cache[text] = out["text"]
                return out["text"]

            leaks = {"count": 0, "rows": []}
            llm_res = _evaluate_variant(facade, questions, strong_rewriter,
                                        args.top, mode, [], [], leaks, secret_scan)
            # Задержки/токены уже записаны в rewriter; проставим средние.
            llm_res["rewrite_ms_mean"] = round(sum(ms) / len(ms), 1) if ms else 0.0
            llm_res["tokens_est_mean"] = round(sum(tokens) / len(tokens), 1) if tokens else 0.0
            llm_res["variant"] = "llm_strong"
            llm_res["model"] = getattr(strong_client, "config", None).model if getattr(strong_client, "config", None) else ""
            llm_res["errors"] = errors
            mode_results["llm_strong"] = llm_res
        else:
            mode_results["llm_strong"] = {
                "variant": "llm_strong", "available": False,
                "reason": strong_reason or "сильная модель не настроена",
            }

        # 4. Локальная модель через OpenAI-совместимый провайдер (Ollama).
        name = "llm_local"
        if local_client is None:
            mode_results[name] = {
                "variant": name, "available": False,
                "reason": local_reason if not local["available"]
                else "локальная модель не обнаружена",
                "local_probe": local,
            }
        else:
            ms = []
            tokens = []
            cache = {}

            def local_rewriter(text: str) -> str:
                if text in cache:
                    return cache[text]
                out = _rewrite_with_llm(local_client, text)
                if out["ok"]:
                    ms.append(out["ms"])
                    tokens.append(out["tokens_est"])
                    cache[text] = out["text"]
                    return out["text"]
                cache[text] = text
                return text

            leaks = {"count": 0, "rows": []}
            loc_res = _evaluate_variant(facade, questions, local_rewriter,
                                        args.top, mode, [], [], leaks, secret_scan)
            loc_res["rewrite_ms_mean"] = round(sum(ms) / len(ms), 1) if ms else 0.0
            loc_res["tokens_est_mean"] = round(sum(tokens) / len(tokens), 1) if tokens else 0.0
            loc_res["variant"] = name
            loc_res["model"] = local_name
            mode_results[name] = loc_res
        results[mode] = mode_results

    data = {
        "card": "query-rewrite-gate",
        "date": "2026-12-28",
        "label": args.label,
        "corpus": cfg.project,
        "index_rev": rev,
        "questions_file": str(args.questions),
        "questions": len(questions),
        "top": args.top,
        "settings": {"modes": [m.strip() for m in args.modes.split(",") if m.strip()],
                     "rewrite_default": "off",
                     "llm_provider": "configured external" if strong_client else "unavailable",
                     "local_provider": local},
        "results": results,
        "gate_defaults": queryrewrite.gate_decision(),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"[query-rewrite-gate] {cfg.project} rev={rev} вопросов {len(questions)}")
    for mode, variants in results.items():
        print(f"  mode={mode}")
        for name, res in variants.items():
            if res.get("available") is False:
                print(f"    {name}: НЕДОСТУПНО — {res.get('reason')}")
                continue
            print(f"    {name}: найдено {res.get('found')}/{res.get('questions')} "
                  f"recall@1 {res['recall_at']['1']} @3 {res['recall_at']['3']} "
                  f"@5 {res['recall_at']['5']} @10 {res['recall_at']['10']} "
                  f"ср.ранг {res.get('mean_rank')} ms {res.get('rewrite_ms_mean')} "
                  f"утечки {res.get('leaks', {}).get('count')}")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
