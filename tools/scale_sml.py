"""Три точки масштаба: чем вопрос дешевле отвечать — индексом или перебором (W9).

ЗАЧЕМ. Замер 30.11.2026 (корпус CONBAT, `_ab/COMPARE.md`) дал ОДНУ точку: начальный
код 21 633 строки, правка 7,5 % (рука A) и 11,9 % (рука B). По одной точке нельзя
утверждать «выгода растёт с размером кода» — но и проектировать дальше без этой
кривой нельзя: цена вопроса и доля копий в выдаче зависят от размера корпуса,
а не от предметной области.

ЧТО СЧИТАЕТСЯ. Для каждой точки — одни и те же вопросы и две руки:

  * `index` — `query search` (CLI, тот же инструмент, что у агента);
  * `grep`  — перебор `rg -n` по тому же корню (замена «руки B»).

На вопрос: время (мс), токены ФАКТИЧЕСКОГО вывода (tiktoken `o200k_base`,
считает `src/ragraf/measure.py`), число хитов в топ-5 и сколько из них копии.

ПОРОГ РЕШЕНИЯ (задан заданием, а не выбран после замера): если на точке L
отношение «перебор/индекс» НЕ ВЫШЕ, чем на M, гипотеза «выгода растёт с размером»
для текущего состояния отвергается, и приоритет — канон (W3), а не рост корпуса.

Запуск (одна точка за прогон, чтобы точки не мешали друг другу):

    python tools/scale_sml.py --point S --root <каталог> --questions questions.json
    python tools/scale_sml.py --point L --root <каталог> --questions questions.json \
        --no-corpus-config        # считать отношение без индексации

Файл вопросов: [{"id": "q1", "query": "политика разряда", "pattern": "DischargePolicy"}].
`pattern` нужен руке перебора: `rg` не понял бы естественный вопрос, а подменять
его «поиском по словам» значило бы сравнивать разные задачи.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import measure as measure_mod  # noqa: E402

CLI = REPO / "tools" / "ragraf.py"


def load_questions(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("questions") or []
    out = []
    for item in data:
        if not isinstance(item, dict):
            continue
        query = str(item.get("query") or "").strip()
        if not query:
            continue
        out.append({
            "id": str(item.get("id") or f"q{len(out) + 1}"),
            "query": query,
            "pattern": str(item.get("pattern") or query),
        })
    return out


def run_index_arm(cfg: str, question: dict, journal: Path, point: str) -> dict:
    """Рука индекса: один вызов CLI с журналом замера."""
    before = len(measure_mod.read(journal))
    env_note = journal
    args = [sys.executable, str(CLI), "--json", "-p", cfg, "query", "search", question["query"],
            "--limit", "5", "--phase", point, "--query-id", question["id"]]
    t0 = time.perf_counter()
    done = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(REPO),
                          env={**__import__("os").environ, "RAGRAF_MEASURE": str(env_note)})
    elapsed = (time.perf_counter() - t0) * 1000.0
    entries = measure_mod.read(journal)[before:]
    entry = entries[-1] if entries else {}
    payload = json.loads(done.stdout) if done.stdout.strip().startswith("{") else {}
    result = payload.get("result") or []
    copies = sum(1 for item in result if item.get("copy_of"))
    # Канон первым — это отдельное свойство от «сколько копий»: при трёх копиях
    # одного файла в топ-5 их будет много, и вопрос замера в том, стоит ли
    # канон впереди (W3), а не в том, исчезли ли копии.
    canon_first = bool(result) and not result[0].get("copy_of")
    return {
        "arm": "index",
        "ms": round(float(entry.get("ms") or elapsed), 1),
        "wall_ms": round(elapsed, 1),
        "tokens": int(entry.get("tokens") or 0),
        "tokens_method": entry.get("tokens_method") or "",
        "hits": len(result),
        "copies": copies,
        "canon_first": canon_first,
        "exit_code": done.returncode,
    }


def run_grep_arm(root: Path, question: dict) -> dict:
    """Рука перебора: `rg -n` по тому же корню (без индекса)."""
    rg = shutil.which("rg")
    t0 = time.perf_counter()
    if rg:
        # `.ragraf` — индекс, а не исходники: без исключения перебор читает
        # собственные базы и мерит их, а не код (замер 30.11.2026: 123 005
        # токенов на шаблоне `4K` — это бинарные базы индекса).
        done = subprocess.run([rg, "-n", "--no-heading", "--color", "never",
                               "-g", "!.ragraf/**", "-g", "!.git/**",
                               "-e", question["pattern"], str(root)],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        text = done.stdout or ""
    else:
        # Запасной путь без rg: тот же обход на Python. Медленнее, поэтому
        # способ исполнения называется — иначе числа двух прогонов несравнимы.
        import re

        rx = re.compile(question["pattern"])
        chunks = []
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            try:
                body = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for number, line in enumerate(body.splitlines(), 1):
                if rx.search(line):
                    chunks.append(f"{path}:{number}:{line}")
        text = "\n".join(chunks)
    elapsed = (time.perf_counter() - t0) * 1000.0
    # Симметричное правило: и индекс (`op_grep`), и перебор отдают строку
    # не длиннее 400 символов. Без этого одна минифицированная строка давала
    # 123 005 токенов в ответе (замер 30.11.2026, шаблон `4K`) — это не факт,
    # а объём файла, и сравнивать его с хитом индекса нельзя.
    text = "\n".join(line[:400] for line in (text or "").splitlines())
    tokens, method = measure_mod.count_tokens(text)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return {
        "arm": "grep",
        "ms": round(elapsed, 1),
        "wall_ms": round(elapsed, 1),
        "tokens": tokens,
        "tokens_method": method,
        "hits": len(lines),
        "copies": 0,
        "exit_code": 0 if lines else 1,
        "engine": "rg" if rg else "python",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="три точки масштаба: индекс против перебора")
    parser.add_argument("--point", required=True, choices=["S", "M", "L"])
    parser.add_argument("--root", required=True, help="корень корпуса точки")
    parser.add_argument("--questions", required=True, help="файл вопросов (JSON)")
    parser.add_argument("--out", default="", help="каталог артефакта (по умолчанию .work/scale-sml/<точка>)")
    parser.add_argument("--config", default="", help="конфиг корпуса (по умолчанию создаётся ensure)")
    parser.add_argument("--limit", type=int, default=0, help="ограничить число вопросов")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"нет каталога точки: {root}", file=sys.stderr)
        return 2
    questions = load_questions(Path(args.questions))
    if args.limit:
        questions = questions[:args.limit]
    if not questions:
        print("нет вопросов в файле", file=sys.stderr)
        return 2

    out_dir = Path(args.out) if args.out else REPO / ".work" / "scale-sml" / "artifacts" / args.point
    out_dir.mkdir(parents=True, exist_ok=True)
    journal = out_dir / "calls.jsonl"
    if journal.exists():
        journal.unlink()

    cfg = args.config
    if not cfg:
        from ragraf import ensure as ensure_mod

        outcome = ensure_mod.ensure(root, create=True, index=True)
        if outcome.status in ("error", "not_a_project"):
            print(f"корпус точки не заведён: {outcome.status}: {outcome.reason}",
                  file=sys.stderr)
            return 3
        cfg = str(outcome.config)
        print(f"корпус: {cfg} ({outcome.files} файлов, {outcome.status})")

    rows: list[dict] = []
    for question in questions:
        index_row = run_index_arm(cfg, question, journal, args.point)
        grep_row = run_grep_arm(root, question)
        for row in (index_row, grep_row):
            row.update({"point": args.point, "query_id": question["id"],
                        "query": question["query"]})
            rows.append(row)
            print(f"  {args.point}/{question['id']}/{row['arm']}: "
                  f"{row['tokens']} токенов, {row['ms']:.0f} мс, хитов {row['hits']}")
    path = out_dir / "metrics.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    # Сводка точки: отношения считаются по СУММЕ токенов, а не по среднему
    # отношению — иначе один дешёвый вопрос перевесил бы десять дорогих.
    total_index = sum(r["tokens"] for r in rows if r["arm"] == "index")
    total_grep = sum(r["tokens"] for r in rows if r["arm"] == "grep")
    ratio = round(total_grep / total_index, 3) if total_index else 0.0
    copies = sum(r["copies"] for r in rows if r["arm"] == "index")
    hits = sum(r["hits"] for r in rows if r["arm"] == "index")
    canon_first = sum(1 for r in rows if r["arm"] == "index" and r.get("canon_first"))
    summary = {
        "point": args.point,
        "root": str(root),
        "questions": len(questions),
        "tokens_index": total_index,
        "tokens_grep": total_grep,
        "ratio_grep_to_index": ratio,
        "copies_in_top5": copies,
        "hits_total": hits,
        "copies_share": round(copies / hits, 4) if hits else 0.0,
        "canon_first": canon_first,
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"\nточка {args.point}: индекс {total_index} токенов, перебор {total_grep}, "
          f"отношение {ratio}, копий в топ-5 {copies} из {hits}")
    print(f"артефакт: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
