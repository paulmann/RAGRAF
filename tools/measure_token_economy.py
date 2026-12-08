#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Замер стоимости ответа: grep / векторный чанк / гибридный поиск / символьный факт.

Зачем. Идея `token-economy-benchmark` (9/10, очередь идей, 22.11.2026) требует
трёх чисел на ФИКСИРОВАННОМ наборе запросов: сколько токенов стоит ответ,
полученный `rg`, векторным чанком и символьным фактом. Утверждение «компактный
факт с `файл:строка` вместо дампа файла» до замера — формулировка, после — число.

Что считается. Для каждого вопроса набора берётся ВЫВОД канала — ровно те байты,
которые получает агент, — и кодируется `tiktoken` (o200k_base, как в замере
`_ab/COMPARE.md`). Ни заголовки команд, ни собственные рассуждения агента в
число не входят: это стоимость ответа инструмента.

Каналы:

  * `grep`    — `rg -n --no-heading -e <шаблон>` по корню корпуса (без `.ragraf`);
  * `vector`  — ЧИСТО векторная выдача: топ-N чанков с их текстом из индекса.
                Отдельного режима «только вектор» у CLI нет (`search` гибридный),
                поэтому канал считается через тот же фасад и сериализуется в том
                же виде, что печатает CLI (поле `почему` и сниппет);
  * `hybrid`  — `query search "<вопрос>" --limit N --with-text`: то, что агент
                реально получает от CLI (BM25 + вектор + RRF);
  * `symbol`  — `query symbol --name <имя>`: точный факт о символе, если у
                вопроса есть имя.

Попадание. Для каждого вопроса в наборе объявлен ожидаемый путь (`expect`).
Канал «попал», если этот путь есть в его выдаче. Это второй столбец замера:
дешёвый ответ, не содержащий факта, экономией не является.

Воспроизводимость. Набор вопросов — файл JSON (`--queries`), не литералы в коде.
В отчёте печатаются ревизия корпуса, модель эмбеддингов и имя кодировки, поэтому
два прогона на неизменённом индексе дают те же числа.

Запуск:

    python tools/measure_token_economy.py \\
        --config config/conbat_bsl_wizard_1_91.yaml \\
        --queries tools/data/token_economy_conbat.json --limit 5
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragraf import store  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402

ENCODING_NAME = "o200k_base"


def _encoder():
    try:
        import tiktoken  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"tiktoken недоступен: {type(exc).__name__}: {exc}")
    return tiktoken.get_encoding(ENCODING_NAME)


def _tokens(enc, text: str) -> int:
    return len(enc.encode(text)) if text else 0


def _run(cmd: list[str], *, channel: str) -> str:
    """Ввод канала. Ненулевой код или пустой вывод — ОТКАЗ, а не «0 токенов».

    Первый прогон этого инструмента показал `search 0` и `symbol 0` и выглядел
    удачным замером: на самом деле CLi падал на разборе аргументов, а stderr не
    читался. Нулевая стоимость без ответа — это не экономия, а несостоявшийся
    замер, и он должен валить прогон, а не красоваться в таблице.
    """
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    out = proc.stdout or ""
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip().splitlines()[-3:]
        raise SystemExit(f"канал `{channel}` не отработал (код {proc.returncode}): "
                         + " | ".join(tail))
    if not out.strip():
        raise SystemExit(f"канал `{channel}` вернул пустой вывод: "
                         "это отказ, а не нулевая стоимость "
                         f"({' '.join(cmd[:4])}…)")
    return out


def _grep(root: pathlib.Path, pattern: str, limit: int) -> str:
    cmd = ["rg", "-n", "--no-heading", "--color", "never",
           "-g", "!.ragraf/**", "-g", "!**/.ragraf/**",
           "--max-count", str(max(int(limit) * 40, 40)),
           "-e", pattern, str(root)]
    # rg с кодом 1 значит «совпадений нет» — это законный ответ канала, а не отказ.
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    if proc.returncode not in (0, 1):
        tail = (proc.stderr or "").strip().splitlines()[-3:]
        raise SystemExit("канал `grep` не отработал (код "
                         f"{proc.returncode}): " + " | ".join(tail))
    return proc.stdout or ""


def _cli(config: pathlib.Path, *args: str) -> str:
    cmd = [sys.executable, str(ROOT / "tools" / "ragraf.py"),
           "-p", str(config), "query", *args]
    return _run(cmd, channel=args[0])


def _vector_channel(facade, rev: str, question: str, limit: int,
                    code_only: bool = False) -> str:
    """Чисто векторная выдача в том же виде, что печатает CLI для search."""
    from ragraf import formats as formats_mod

    vector = facade.embedder.embed_one(question)
    hits = facade.lexvec.search_vector(rev, vector, limit=limit if not code_only else limit * 5)
    texts = facade.lexvec.chunk_texts(rev, [str(h.chunk_id) for h in hits])
    lines: list[str] = []
    seen: set[str] = set()
    for hit in hits:
        if hit.path in seen:
            continue
        if code_only and formats_mod.group_of_material(str(hit.path)) != "code":
            continue
        seen.add(hit.path)
        span = f"{hit.start_line}-{hit.end_line}" if hit.start_line else "0-0"
        lines.append(f"  {hit.score:.4f}  {hit.path}:{span}")
        lines.append("      совпало по: вектор")
        raw = (texts.get(str(hit.chunk_id)) or "").splitlines()
        snippet = " ".join(raw[:2]).strip()
        if snippet:
            lines.append("      " + snippet[:160] + ("…" if len(snippet) > 160 else ""))
        if len(seen) >= limit:
            break
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Стоимость ответа по каналам")
    ap.add_argument("--config", required=True)
    ap.add_argument("--queries", required=True)
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--format", choices=["markdown", "json"], default="markdown")
    ap.add_argument("--no-grep", action="store_true", help="без канала rg")
    ap.add_argument("--code-only", action="store_true",
                    help="только файлы кода: hybrid зовётся с --mode code, "
                         "векторный канал фильтрует по реестру форматов")
    args = ap.parse_args()

    config = pathlib.Path(args.config)
    if not config.is_absolute():
        config = ROOT / config
    cfg = load_config(config)
    data = json.loads(pathlib.Path(args.queries).read_text(encoding="utf-8"))
    queries = data.get("queries") or []
    if not queries:
        raise SystemExit("набор вопросов пуст: замер невозможен")

    enc = _encoder()
    from ragraf.facade import Facade  # импорт после sys.path

    facade = Facade(cfg, watch=False)
    row, _newer = store.active_revision(facade.graph)
    if not row:
        raise SystemExit("в корпусе нет завершённой ревизии")
    rev = str(row["rev_id"])

    rows = []
    for item in queries:
        qid = item["id"]
        question = item["question"]
        expect = str(item.get("expect") or "")
        rec: dict[str, object] = {"id": qid, "question": question, "expect": expect}

        if not args.no_grep and item.get("grep"):
            out = _grep(pathlib.Path(cfg.root), str(item["grep"]), args.limit)
            rec["grep"] = {"tokens": _tokens(enc, out),
                           "hit": bool(expect and expect in out),
                           "bytes": len(out.encode("utf-8"))}

        vtext = _vector_channel(facade, rev, question, args.limit,
                                code_only=args.code_only)
        rec["vector"] = {"tokens": _tokens(enc, vtext),
                         "hit": bool(expect and expect in vtext),
                         "bytes": len(vtext.encode("utf-8"))}

        hargs = ["search", question, "--limit", str(args.limit), "--with-text"]
        if args.code_only:
            hargs += ["--mode", "code"]
        htext = _cli(config, *hargs)
        rec["hybrid"] = {"tokens": _tokens(enc, htext),
                         "hit": bool(expect and expect in htext),
                         "bytes": len(htext.encode("utf-8"))}

        if item.get("symbol"):
            stext = _cli(config, "symbol", "--name", str(item["symbol"]))
            rec["symbol"] = {"tokens": _tokens(enc, stext),
                             "hit": bool(expect and expect in stext),
                             "bytes": len(stext.encode("utf-8"))}
        rows.append(rec)

    def total(channel: str) -> tuple[int, int, int]:
        vals = [r[channel]["tokens"] for r in rows if channel in r]
        hits = [1 for r in rows if channel in r and r[channel]["hit"]]
        return sum(vals), len(vals), len(hits)

    channels = ["grep", "vector", "hybrid", "symbol"]
    report = {
        "corpus": {"project": cfg.project, "root": str(cfg.root), "rev": rev,
                   "files": int(row["file_count"] or 0),
                   "model": cfg.embedding.model, "encoding": ENCODING_NAME,
                   "limit": args.limit, "queries": len(rows),
                   "set": data.get("name") or pathlib.Path(args.queries).name},
        "totals": {ch: {"tokens": total(ch)[0], "queries": total(ch)[1],
                        "hits": total(ch)[2]} for ch in channels},
        "rows": rows,
    }

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    meta = report["corpus"]
    print(f"# Стоимость ответа: {meta['set']}")
    print()
    print(f"Корпус `{meta['project']}` ({meta['files']} файлов), ревизия `{meta['rev']}`, "
          f"модель `{meta['model']}`, кодировка `{meta['encoding']}`, "
          f"выдача по {meta['limit']} хитов, вопросов {meta['queries']}.")
    print()
    print("| Канал | Токенов всего | На вопрос | Попаданий |")
    print("| --- | --- | --- | --- |")
    titles = {"grep": "rg", "vector": "векторный чанк",
              "hybrid": "search (BM25+вектор, RRF)", "symbol": "symbol (точный факт)"}
    for ch in channels:
        t = report["totals"][ch]
        if not t["queries"]:
            continue
        per = t["tokens"] / t["queries"]
        print(f"| {titles[ch]} | {t['tokens']} | {per:.0f} | {t['hits']} из {t['queries']} |")
    print()
    print("| № | Вопрос | rg | вектор | search | symbol |")
    print("| --- | --- | --- | --- | --- | --- |")
    for r in rows:
        def cell(ch: str) -> str:
            if ch not in r:
                return "—"
            if int(r[ch]["tokens"]) == 0:
                # Пустой ответ канала — это не «дёшево», а «ничего не найдено».
                return "0∅"
            mark = "+" if r[ch]["hit"] else "−"
            return f"{r[ch]['tokens']}{mark}"
        print(f"| {r['id']} | {r['question']} | {cell('grep')} | {cell('vector')} | "
              f"{cell('hybrid')} | {cell('symbol')} |")
    print()
    print("Знак после числа: `+` — ожидаемый путь есть в выдаче канала, `−` — нет;"
          " `0∅` — канал ничего не вернул.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
