#!/usr/bin/env python
"""GraphRAG-Bench: подготовка источников бенчмарка к прогону через RAGRAF.

Шаг `prepare`: каждый источник (corpus_name) раскладывается в собственный
корпус — один документ .docx и конфиг — и индексируется. Разделение по
источникам повторяет официальный пример (`Examples/run_lightrag.py:89`,
`working_dir = base_dir/source`): у каждого корпуса своя лексика, как у
каждого индекса LightRAG.

Каталог состояния — песочный (`RAGRAF_CATALOG_DIR`): 21 корпус бенчмарка не
должен попадать в боевой реестр. Туда копируются файлы живого реестра и
лицензия (тот же список, что `LIVE_STATE` в `tools/check_all.py`), иначе
операции Pro/Enterprise видят Community и отказывают.

Запуск: python tools/bench/run_ragraf.py prepare [--source novel] [--no-index]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

LIVE_STATE = ("settings.json", "catalog.json", "registry_history.jsonl",
              "sources.json", "access_tokens.json", "db_access.json",
              "edition.license", "edition.license.sig")

#: Окно и шаг абзаца в документе: перекрытие 400 символов не даёт границе
#: окна разрезать предложение доказательства.
WINDOW, STEP = 4800, 4400


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path: pathlib.Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sources(bench_dir: pathlib.Path, only: str) -> list[tuple[str, pathlib.Path, pathlib.Path]]:
    """(имя, файл корпуса, файл вопросов). Корпус — список записей или словарь."""
    out = []
    for corpus_file in sorted((bench_dir / "Datasets" / "Corpus").glob("*.json")):
        name = corpus_file.stem
        questions = bench_dir / "Datasets" / "Questions" / f"{name}_questions.json"
        if (only and name != only) or not questions.is_file():
            continue
        out.append((name, corpus_file, questions))
    return out


def split_corpus(name: str, corpus_file: pathlib.Path) -> list[dict]:
    """Записи одного источника: novel — 20 романов, medical — один словарь."""
    data = read_json(corpus_file)
    rows = [data] if isinstance(data, dict) else list(data)
    return [{"corpus_name": str(row.get("corpus_name") or name),
             "context": str(row.get("context") or "")} for row in rows]


def write_docx(path: pathlib.Path, text: str) -> None:
    import docx  # python-docx: необязательная зависимость (pyproject: documents)

    document = docx.Document()
    for start in range(0, len(text), STEP):
        window = text[start:start + WINDOW]
        if window.strip():
            document.add_paragraph(window)
    document.save(str(path))


def sandbox_catalog(work: pathlib.Path) -> pathlib.Path:
    """Песочный реестр с копией файлов состояния живого (лицензия — в списке)."""
    target = work / "catalog"
    target.mkdir(parents=True, exist_ok=True)
    for name in LIVE_STATE:
        source = ROOT / "catalog" / name
        if source.is_file():
            shutil.copy2(source, target / name)
    return target


def render_config(root: pathlib.Path, project: str) -> str:
    """Конфиг по осмотру каталога: `init` отказывает каталогам с числом файлов
    меньше трёх, поэтому конфиг собирается прямо по результату осмотра
    (`init_corpus.inspect_project` + `init_corpus.render_config`)."""
    from ragraf import init_corpus

    return init_corpus.render_config(init_corpus.inspect_project(root), project=project)


def index_one(config: pathlib.Path, catalog: pathlib.Path) -> dict:
    env = dict(os.environ, RAGRAF_CATALOG_DIR=str(catalog))
    started = time.time()
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "ragraf.py"), "-p", str(config), "index"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return {"exit": proc.returncode, "seconds": round(time.time() - started, 1),
            "tail": (proc.stderr or proc.stdout).strip()[-400:]}


def main() -> int:
    parser = argparse.ArgumentParser(description="GraphRAG-Bench через RAGRAF")
    parser.add_argument("step", choices=["prepare", "run", "report"])
    parser.add_argument("--bench-dir", default=str(ROOT / ".work" / "graphrag-bench"))
    parser.add_argument("--work", default=str(pathlib.Path.home() / ".ragraf" / "bench-work"))
    parser.add_argument("--source", default="", help="только этот источник (novel, medical)")
    parser.add_argument("--no-index", action="store_true", help="prepare: только разложить документы")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--limit", type=int, default=0, help="run: вопросов на источник (0 — все)")
    parser.add_argument("--llm", action="store_true", help="run: получать ответы модели")
    parser.add_argument("--out", default="", help="run: каталог результатов")
    args = parser.parse_args()
    bench_dir, work = pathlib.Path(args.bench_dir), pathlib.Path(args.work)
    if args.step == "prepare":
        return prepare(args, bench_dir, work)
    if args.step == "run":
        return run(args, bench_dir, work)
    return report(work, args.out)


def prepare(args, bench_dir: pathlib.Path, work: pathlib.Path) -> int:
    catalog = sandbox_catalog(work)
    manifest_path = work / "manifest.json"
    manifest = read_json(manifest_path) if manifest_path.is_file() else {"corpora": {}}

    for name, corpus_file, questions_file in sources(bench_dir, args.source):
        for record in split_corpus(name, corpus_file):
            corpus_name = record["corpus_name"]
            if (corpus_name in manifest["corpora"]
                    and manifest["corpora"][corpus_name].get("indexed")
                    and not args.no_index):
                # Неудачная индексация повторяется: раньше запись «есть, но не
                # индексирована» тоже пропускалась, и корпус оставался без
                # индекса навсегда (замер 28.12.2026: 4 книги novel).
                continue
            target = work / "corpora" / corpus_name
            target.mkdir(parents=True, exist_ok=True)
            docx = target / f"{corpus_name}.docx"
            if not docx.exists():
                write_docx(docx, record["context"])
            config_path = work / "configs" / f"{corpus_name}.yaml"
            config_path.parent.mkdir(parents=True, exist_ok=True)
            config_path.write_text(render_config(target, corpus_name), encoding="utf-8", newline="\n")
            entry = {"docx": str(docx), "config": str(config_path),
                     "sha256_docx": sha256_file(docx), "indexed": False}
            if not args.no_index:
                result = index_one(config_path, catalog)
                entry["index"] = result
                entry["indexed"] = result["exit"] == 0
            manifest["corpora"][corpus_name] = entry
            manifest_path.parent.mkdir(parents=True, exist_ok=True)
            manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False),
                                     encoding="utf-8", newline="\n")
            print(f"{corpus_name}: {'индексирован' if entry['indexed'] else 'не индексирован'} "
                  f"({entry.get('index', {}).get('seconds', 0)} с)")
    done = sum(1 for item in manifest["corpora"].values() if item.get("indexed"))
    print(f"корпусов: {len(manifest['corpora'])}, индексировано: {done}")
    return 0 if done or args.no_index else 1


def run(args, bench_dir: pathlib.Path, work: pathlib.Path) -> int:
    """Шаг run: вопросы → контекст → ответ → файл оценок и sidecar."""
    from ragraf import config as config_mod, llm
    from ragraf.facade import Facade

    manifest = read_json(work / "manifest.json")
    catalog = work / "catalog"
    os.environ["RAGRAF_CATALOG_DIR"] = str(catalog)
    # Ключ провайдера лежит в хранилище РАБОЧЕГО каталога: песочный реестр
    # стенда (`LIVE_STATE`) намеренно не копирует `secrets.sqlite` — иначе
    # секреты размножались бы по песочницам. Провайдеру `local` хранилище не
    # нужно, поэтому раньше это не проявлялось: с `openai` прогон писал
    # `answered: 0` с кодом `no_key` (замер 07.12.2026).
    client = llm.LLMClient(config=llm.load_config(), vault=_live_vault())
    llm_state = client.status()
    out_dir = pathlib.Path(args.out) if args.out else work / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    total = 0
    for name, corpus_file, questions_file in sources(bench_dir, args.source):
        # Манифест keyed по corpus_name (Novel-30752, Medical), а не по имени
        # файла источника: один файл может содержать много корпусов.
        names = [record["corpus_name"] for record in split_corpus(name, corpus_file)]
        entries = [(corpus_name, manifest["corpora"].get(corpus_name)) for corpus_name in names]
        if not all(entry and entry.get("indexed") for _name, entry in entries):
            print(f"{name}: пропуск — корпус не подготовлен (prepare)")
            continue
        for corpus_name, entry in entries:
            entry = dict(entry, source_name=name, questions_file=str(questions_file))
            total += run_corpus(corpus_name, entry, client, llm_state, out_dir, args)
    return 0 if total else 1


def run_corpus(corpus_name: str, entry: dict, client, llm_state: dict,
               out_dir: pathlib.Path, args) -> int:
    """Прогон вопросов одного корпуса: контекст, ответ, файл оценок, sidecar."""
    from ragraf import config as config_mod
    from ragraf.facade import Facade

    cfg = config_mod.load(pathlib.Path(entry["config"]))
    facade = Facade(cfg, tool="dev", agent="RAGRAF-Bench", agent_kind="internal",
                    task="graphrag-bench-harness", telemetry=False, watch=False)
    queue = read_json(pathlib.Path(entry["questions_file"]))
    # Один файл вопросов может обслуживать несколько корпусов (novel: 20 книг,
    # 2 010 вопросов; `source` вопроса — имя книги). Без отбора каждая книга
    # прогоняла бы вопросы всех соседних книг.
    if any(str(q.get("source") or "") for q in queue):
        queue = [q for q in queue if str(q.get("source") or "") == corpus_name]
    if args.limit:
        queue = queue[:args.limit]
    rows, answered = [], 0
    started = time.time()
    index_rev = capability = None
    for question in queue:
        data = facade.op_doc_search(str(question.get("question") or ""), limit=args.top_k,
                                    with_text=True, text_width=6000)
        index_rev, capability = data.get("index_rev"), data.get("capability")
        hits = list((data.get("result") or {}).get("hits") or [])
        context = "\n\n".join(str(hit.get("snippet") or "") for hit in hits)
        answer, state = _answer(client, str(question.get("question") or ""), context, args.llm)
        answered += state == "ok"
        rows.append({"id": question.get("id"), "question": question.get("question"),
                     "source": corpus_name, "context": context,
                     "evidence": question.get("evidence"),
                     "question_type": question.get("question_type"),
                     "generated_answer": answer,
                     "ground_truth": question.get("answer")})
    out_path = out_dir / f"predictions_{corpus_name}.json"
    out_path.write_text(json.dumps(rows, indent=2, ensure_ascii=False),
                        encoding="utf-8", newline="\n")
    sidecar = {
        "source": corpus_name, "index_rev": index_rev, "capability": capability,
        "k": args.top_k, "questions": len(rows), "answered": answered,
        "llm": {"enabled": bool(args.llm), "state": llm_state.get("state"),
                "code": llm_state.get("code")},
        "proxy": _proxy(rows),
        "context_chars_mean": round(sum(len(r["context"]) for r in rows) / len(rows)) if rows else 0,
        "seconds": round(time.time() - started, 1),
    }
    out_path.with_suffix(".run.json").write_text(
        json.dumps(sidecar, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(f"{corpus_name}: вопросов {len(rows)}, отвечено {answered}, "
          f"контекст {sidecar['context_chars_mean']} симв., {sidecar['seconds']} с")
    return len(rows)


def _live_vault():
    """Хранилище секретов рабочего каталога (или None — тогда умолчание)."""
    from ragraf import vault as vault_mod

    db = ROOT / "catalog" / "secrets.sqlite"
    return vault_mod.Vault(db) if db.is_file() else None


def _answer(client, question: str, context: str, enabled: bool) -> tuple[str, str]:
    from ragraf import llm

    if not enabled:
        return "", "disabled"
    try:
        # Инструкция на языке вопросов, а не на русском: замер 07.12.2026 на
        # Medical — русская инструкция уводила 3–4 ответа из 20 в русский
        # язык при английских эталонах, и судья сравнивал бы разное.
        result = client.complete(question, input_text=context,
                                  system="Answer briefly, only from the context. "
                                         "Answer in the same language as the question.",
                                  purpose="graphrag-bench")
    except llm.LLMError as exc:
        return "", str(exc.code)
    return str(result.get("text") or ""), "ok"


def _proxy(rows: list[dict]) -> dict:
    """Собственные меры RAGRAF; метриками GraphRAG-Bench не являются."""
    from ragraf import bench

    def mean(values):
        values = [value for value in values if value is not None]
        return round(sum(values) / len(values), 3) if values else None

    return {
        # НЕ метрики GraphRAG-Bench (те считает LLM-судья): собственные меры
        # достаточности контекста. Важно: `evidence` в бенчмарке — не выписка, а
        # перефраз (замер 06.12.2026: предложение доказательства целиком не
        # встречается в исходном корпусе, 0 из 200 у Novel), поэтому дословное
        # совпадение здесь — только нижняя оценка.
        "ground_truth_verbatim_pct": round(100.0 * sum(
            1 for row in rows if bench.verbatim(str(row["ground_truth"] or ""), row["context"])) / len(rows), 1) if rows else None,
        "ground_truth_token_recall": mean([
            bench.token_recall(str(row["ground_truth"] or ""), row["context"]) for row in rows]),
        "evidence_word_overlap": mean([
            bench.token_recall(str(row["evidence"] or ""), row["context"]) for row in rows]),
    }


def report(work: pathlib.Path, out: str) -> int:
    out_dir = pathlib.Path(out) if out else work / "results"
    files = sorted(out_dir.glob("*.run.json"))
    if not files:
        print(f"прогонов нет: {out_dir}")
        return 1
    for file in files:
        data = read_json(file)
        print(f"{data['source']}: вопросов {data['questions']}, отвечено {data['answered']}, "
              f"контекст {data['context_chars_mean']} симв., {data['seconds']} с; "
              f"LLM {data['llm'].get('state')}")
        print(f"   {data['proxy']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
