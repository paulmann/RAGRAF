"""Retrieval-метрики (retrieval-metrics): оценка контекста на провенансе.

Идея 03.12.2026 (GraphRAG-Bench, 7/10): RAGas-style оценка найденного
контекста без LLM-судьи — Context Relevance, Evidence Recall, Faithfulness —
на двух слоях (код и документы), замкнутая в quality-loop.

Проверяется:
  1. definition: CR/ER/F на попадании, промахе, приманках (хит без адреса →
     F=None, адрес за пределами файла → F=0, строка без символа → F=0);
  2. callpath: ER = доля эталонных вызывателей в доказанных связях;
     feature: CR/ER по путям-целям; docs: CR по путям, ER по фразам
     (нормализованное сравнение), F по locator;
  3. _retrieval_block: без ops — ok=false с причиной; сломанный файл набора —
     слой с причиной, второй считается;
  4. quality_loop.diff: расхождение retrieval-метрик на одной ревизии даёт
     verdict «расхождения» и retrieval_changed; без блока — прежний вердикт;
  5. интеграция: suite(ops=facade) несёт retrieval с обоими слоями, digest
     НЕ зависит от ops (retrieval исключён из digest, как cases);
  6. золотой bench/eval_docs.yaml: пути существуют, фразы находятся в файлах.

Набор герметичен: временный корпус и временный журнал; живой корпус только
читается (facade telemetry=False, watch=False).
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import sys
import tempfile

TMP = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-retrieval-"))
REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import bench as bench_mod  # noqa: E402
from ragraf import quality, quality_loop, store  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402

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


# --- временный корпус: файлы, на которые ссылается эталон -------------------
ROOT = TMP / "corpus"
(ROOT / "src").mkdir(parents=True)
(ROOT / "docs").mkdir(parents=True)
(ROOT / "bench").mkdir(parents=True)
(ROOT / "src" / "a.py").write_text(
    "def target_fn(x):\n    return x + 1\n\ndef caller_one():\n    return target_fn(1)\n",
    encoding="utf-8")
(ROOT / "src" / "b.py").write_text(
    "def caller_two():\n    return 2\n", encoding="utf-8")
(ROOT / "src" / "c.py").write_text("def other():\n    return 3\n", encoding="utf-8")
(ROOT / "docs" / "d.md").write_text(
    "# Документ\n\nЗдесь есть дословная фраза про важный маркер.\n",
    encoding="utf-8")
(ROOT / "bench" / "eval.yaml").write_text(
    """schema: 1
questions:
  - id: def-target
    kind: definition
    question: "где определена функция target_fn"
    expect:
      symbol: target_fn
      path: src/a.py
      line: 1
  - id: call-target
    kind: callpath
    question: "кто вызывает target_fn"
    expect:
      symbol: target_fn
      path: src/a.py
      callers:
        - "src/a.py:caller_one"
        - "src/b.py:caller_two"
  - id: feat-target
    kind: feature
    question: "как устроен target и caller"
    expect:
      paths:
        - src/a.py
        - src/b.py
        - src/c.py
""", encoding="utf-8")
(ROOT / "bench" / "eval_docs.yaml").write_text(
    """schema: 1
questions:
  - id: doc-marker
    kind: doc
    question: "где дословная фраза про важный маркер"
    expect:
      paths:
        - docs/d.md
      evidence:
        - "дословная фраза"
        - "маркер которого нет"
""", encoding="utf-8")
TRUTH = bench_mod.Truth(ROOT)


class StubOps:
    """Заглушка операций: ответы задаются словарём, вызовы записываются."""

    def __init__(self, *, search=None, symbol=None, callers=None, docs=None):
        self._search = search or {}
        self._symbol = symbol or {}
        self._callers = callers or {}
        self._docs = docs or {}

    def op_search(self, query="", limit=5, with_text=False, **kw):
        return {"result": list(self._search.get(query, [])[:limit])}

    def op_symbol(self, name="", **kw):
        return {"result": list(self._symbol.get(name, []))}

    def op_callers(self, fqn="", **kw):
        return {"result": self._callers.get(fqn, {"items": [], "name_links": []})}

    def op_doc_search(self, query="", limit=5, with_text=True, **kw):
        return {"result": {"hits": list(self._docs.get(query, [])[:limit])}}


class FakeSources:
    """Источники с корнем корпуса: _retrieval_block читает только cfg.root."""


try:
    from types import SimpleNamespace

    class _Cfg:
        root = str(ROOT)

    SRC = SimpleNamespace(control=SimpleNamespace(cfg=_Cfg()))

    print("=== 1. Definition: CR / ER / F и приманки ===")
    good_hits = [{"path": "src/a.py", "start_line": 1, "end_line": 2}]
    ops = StubOps(
        search={"где определена функция target_fn": good_hits},
        symbol={"target_fn": [{"path": "src/a.py", "start_line": 1, "end_line": 2}]})
    q = {"id": "def-target", "kind": "definition",
         "question": "где определена функция target_fn",
         "expect": {"symbol": "target_fn", "path": "src/a.py", "line": 1}}
    row = quality_loop._retrieval_code_question(ops, TRUTH, q, 5)
    check(row["context_relevance"] == 1.0, "попадание: CR=1.0", str(row))
    check(row["evidence_recall"] == 1.0, "попадание: ER=1.0", str(row))
    check(row["faithfulness"] == 1.0, "попадание: F=1.0", str(row))

    ops_miss = StubOps(
        search={"где определена функция target_fn": [
            {"path": "src/c.py", "start_line": 1, "end_line": 1}]},
        symbol={"target_fn": []})
    row = quality_loop._retrieval_code_question(ops_miss, TRUTH, q, 5)
    check(row["context_relevance"] == 0.0, "промах: CR=0.0", str(row))
    check(row["evidence_recall"] == 0.0, "промах: ER=0.0", str(row))
    # F по адресу src/c.py:1 — файл есть, строка непустая, но символа нет
    check(row["faithfulness"] == 0.0, "цитата без символа вопроса: F=0", str(row))

    ops_no_addr = StubOps(
        search={"где определена функция target_fn": [{"path": "", "start_line": None}]},
        symbol={"target_fn": []})
    row = quality_loop._retrieval_code_question(ops_no_addr, TRUTH, q, 5)
    check(row["faithfulness"] is None, "хит без адреса: F=None (не 1.0)", str(row))
    check(row["context_relevance"] == 0.0, "хит без адреса: CR=0")
    row = quality_loop._retrieval_code_question(
        StubOps(search={"где определена функция target_fn": []}, symbol={"target_fn": []}),
        TRUTH, q, 5)
    check(row["context_relevance"] is None and row["evidence_recall"] == 0.0,
          "пустая выдача: CR=None, ER=0", str(row))

    ops_far = StubOps(
        search={"где определена функция target_fn": [
            {"path": "src/a.py", "start_line": 999, "end_line": 999}]},
        symbol={"target_fn": []})
    row = quality_loop._retrieval_code_question(ops_far, TRUTH, q, 5)
    check(row["faithfulness"] == 0.0, "адрес за пределами файла: F=0", str(row))

    print()
    print("=== 2. Callpath, feature, docs ===")
    q_call = {"id": "call-target", "kind": "callpath",
              "question": "кто вызывает target_fn",
              "expect": {"symbol": "target_fn", "path": "src/a.py",
                         "callers": ["src/a.py:caller_one", "src/b.py:caller_two"]}}
    ops_call = StubOps(
        search={"кто вызывает target_fn": [
            {"path": "src/a.py", "start_line": 5, "end_line": 5},
            {"path": "src/c.py", "start_line": 1, "end_line": 1}]},
        callers={"src/a.py:target_fn": {"items": [{"path": "src/a.py"}],
                                        "name_links": []}})
    row = quality_loop._retrieval_code_question(ops_call, TRUTH, q_call, 5)
    check(row["evidence_recall"] == 0.5, "callpath: 1 из 2 вызывателей → ER=0.5",
          str(row["evidence_recall"]))
    check(row["context_relevance"] == 0.5, "callpath: CR = доля хитов в путях эталона",
          str(row["context_relevance"]))
    check(row["faithfulness"] == 1.0, "callpath: адреса резолвятся → F=1.0",
          str(row["faithfulness"]))

    q_feat = {"id": "feat-target", "kind": "feature",
              "question": "как устроен target и caller",
              "expect": {"paths": ["src/a.py", "src/b.py", "src/c.py"]}}
    ops_feat = StubOps(search={"как устроен target и caller": [
        {"path": "src/a.py", "start_line": 1, "end_line": 1},
        {"path": "src/b.py", "start_line": 1, "end_line": 1},
        {"path": "docs/d.md", "start_line": 1, "end_line": 1}]})
    row = quality_loop._retrieval_code_question(ops_feat, TRUTH, q_feat, 5)
    check(row["context_relevance"] == round(2 / 3, 4),
          "feature: CR = 2/3", str(row["context_relevance"]))
    check(row["evidence_recall"] == round(2 / 3, 4),
          "feature: ER = 2 из 3 путей", str(row["evidence_recall"]))

    q_doc = {"id": "doc-marker", "kind": "doc",
             "question": "где дословная фраза про важный маркер",
             "expect": {"paths": ["docs/d.md"],
                        "evidence": ["дословная фраза", "маркер которого нет"]}}
    ops_doc = StubOps(docs={"где дословная фраза про важный маркер": [
        {"path": "docs/d.md", "locator": "docs/d.md:3-3",
         "text": "Здесь есть дословная фраза про важный маркер."}]})
    row = quality_loop._retrieval_docs_question(ops_doc, TRUTH, q_doc, 5)
    check(row["context_relevance"] == 1.0, "docs: CR=1.0", str(row))
    check(row["evidence_recall"] == 0.5,
          "docs: ER = 1 из 2 фраз (нормализованное словоформа-сравнение)",
          str(row["evidence_recall"]))
    check(row["faithfulness"] == 1.0, "docs: locator разрешается → F=1.0",
          str(row["faithfulness"]))
    ops_doc_bad = StubOps(docs={"где дословная фраза про важный маркер": [
        {"path": "docs/d.md", "locator": "docs/d.md:99", "text": "x"}]})
    row = quality_loop._retrieval_docs_question(ops_doc_bad, TRUTH, q_doc, 5)
    check(row["faithfulness"] == 0.0, "docs: locator вне файла → F=0", str(row))
    check(quality_loop._retrieval_locator("docs/d.md:5-7") == ("docs/d.md", 5),
          "разбор locator диапазона")
    check(quality_loop._retrieval_locator("docs/d.md:5") == ("docs/d.md", 5),
          "разбор locator строки")
    check(quality_loop._retrieval_locator("без двоеточия") is None,
          "locator без адреса → None")

    print()
    print("=== 3. _retrieval_block: причина без ops, сломанный набор ===")
    block = quality_loop._retrieval_block(SRC, "rev-0001", ops=None)
    check(block["ok"] is False and "операции" in block["reason"],
          "без ops: ok=false с причиной", block["reason"][:80])
    block = quality_loop._retrieval_block(SRC, "rev-0001", ops=StubOps(
        search={"где определена функция target_fn": good_hits,
                "кто вызывает target_fn": [],
                "как устроен target и caller": []},
        symbol={"target_fn": [{"path": "src/a.py", "start_line": 1, "end_line": 2}]},
        docs={"где дословная фраза про важный маркер": []}))
    check(block["ok"] is True, "оба слоя посчитаны", str(block)[:200])
    check(block["layers"]["code"]["questions"] == 3 and
          block["layers"]["docs"]["questions"] == 1,
          "число вопросов по слоям",
          f"{block['layers']['code']['questions']}/{block['layers']['docs']['questions']}")
    bad_root = TMP / "badcorpus"
    (bad_root / "bench").mkdir(parents=True)
    (bad_root / "bench" / "eval.yaml").write_text("schema: 1\nquestions: []\n",
                                                   encoding="utf-8")
    bad_src = SimpleNamespace(control=SimpleNamespace(cfg=SimpleNamespace(root=str(bad_root))))
    block_bad = quality_loop._retrieval_block(bad_src, "rev-0001", ops=StubOps())
    check(block_bad["ok"] is False and block_bad["layers"]["docs"]["ok"] is False
          and "eval_docs.yaml" in block_bad["layers"]["docs"]["reason"],
          "нет файла набора: слой с причиной, не исключение", str(block_bad)[:200])

    print()
    print("=== 4. quality_loop.diff: retrieval-расхождение на одной ревизии ===")


    class Journal:
        def __init__(self, name):
            self.path = TMP / f"{name}.sqlite"
            self.conn = store.connect(self.path)
            store.init_control(self.conn)
            self.readonly = False
            self.cfg = None


    journal = Journal("journal")
    quality_loop.ensure_table(journal.conn)
    base = {"ok": True, "reason": "", "rev": "rev-0001", "capability": "full",
            "checks": [], "totals": {"checks": 0, "ok": 0, "warn": 0, "problem": 0,
                                     "unknown": 0}, "findings": [], "corpus": {},
            "limits": [], "measures": {"rev": "rev-0001", "chunks": {"total": 1}}}

    def payload(retrieval=None):
        data = dict(base)
        if retrieval is not None:
            data["retrieval"] = retrieval
        data["digest"] = quality.digest(
            {k: v for k, v in data.items() if k != "digest"})
        return json.dumps(data, ensure_ascii=False, sort_keys=True)

    def insert(row_id, retrieval):
        journal.conn.execute(
            "INSERT INTO quality_run(id, ts, rev_id, capability, project, checks,"
            " findings, problems, label, payload) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (row_id, "t", "rev-0001", "full", "probe", 0, 0, 0, "", payload(retrieval)))
        journal.conn.commit()

    r1 = {"ok": True, "layers": {"code": {"context_relevance": 0.5,
                                          "evidence_recall": 0.5,
                                          "faithfulness": 1.0}}}
    r2 = {"ok": True, "layers": {"code": {"context_relevance": 0.25,
                                          "evidence_recall": 0.5,
                                          "faithfulness": 1.0}}}
    insert(1, r1)
    insert(2, r2)
    src_j = quality.Sources(control=journal, graph=None, lexvec=None)
    out = quality_loop.diff(src_j, from_run=1, to_run=2)
    check(out["verdict"] == "расхождения",
          "изменение retrieval на одной ревизии → расхождения", str(out["verdict"]))
    check(len(out["retrieval_changed"]) == 1
          and out["retrieval_changed"][0]["metric"] == "context_relevance",
          "retrieval_changed называет метрику",
          str(out["retrieval_changed"]))
    insert(3, r1)
    out_same = quality_loop.diff(src_j, from_run=1, to_run=3)
    check(out_same["verdict"] == "без изменений",
          "те же retrieval-метрики → без изменений", str(out_same["verdict"]))
    insert(4, None)
    out_none = quality_loop.diff(src_j, from_run=1, to_run=4)
    check(out_none["verdict"] == "без изменений" and not out_none["retrieval_changed"],
          "прогон без блока retrieval: прежний набор проверок решает вердикт",
          str(out_none["verdict"]))

    print()
    print("=== 5. Золотой bench/eval_docs.yaml согласован с файлами ===")
    import yaml

    gold = yaml.safe_load((REPO / "bench" / "eval_docs.yaml").read_text(encoding="utf-8"))
    qs = list(gold.get("questions") or [])
    check(len(qs) >= 5, "документных вопросов не меньше 5", str(len(qs)))
    repo_truth = bench_mod.Truth(REPO)
    missing_paths = []
    bad_phrases = []
    for item in qs:
        for path in ((item.get("expect") or {}).get("paths") or []):
            if repo_truth.missing([path]):
                missing_paths.append(path)
            text = (REPO / path).read_text(encoding="utf-8", errors="replace")
            for phrase in ((item.get("expect") or {}).get("evidence") or []):
                if (bench_mod.token_recall_normalized(str(phrase), text) or 0.0) < 0.8:
                    bad_phrases.append(f"{item['id']}:{phrase}")
    check(not missing_paths, "все пути эталона существуют", str(missing_paths))
    check(not bad_phrases, "все фразы-свидетельства есть в файлах", str(bad_phrases))
    code_set = yaml.safe_load((REPO / "bench" / "eval.yaml").read_text(encoding="utf-8"))
    check(len(code_set.get("questions") or []) >= 10, "кодовый набор на месте",
          str(len(code_set.get("questions") or [])))

    print()
    print("=== 6. Интеграция: suite с ops и digest без зависимости от них ===")
    os.environ.pop("RAGRAF_MEASURE", None)
    cfg = load_config(str(REPO / "config" / "ragraf.yaml"))
    from ragraf.facade import Facade

    facade = Facade(cfg, tool="selftest", telemetry=False, watch=False)
    try:
        rev = facade.current_rev()
        if not rev:
            print("  [SKIP] у живого корпуса нет ревизии: интеграционная часть не проверена")
        else:
            live = quality.Sources.from_facade(facade)
            cap = facade.capability()
            without = quality_loop.suite(live, rev=rev, capability=cap)
            with_ops = quality_loop.suite(live, rev=rev, capability=cap, ops=facade)
            check(without["digest"] == with_ops["digest"],
                  "digest не зависит от retrieval (исключён из digest, как cases)",
                  f"{without['digest'][:12]} != {with_ops['digest'][:12]}")
            ret = with_ops.get("retrieval") or {}
            check(ret.get("ok") is True, "retrieval.ok=true на живом корпусе",
                  str(ret.get("reason"))[:120])
            layers = ret.get("layers") or {}
            code = layers.get("code") or {}
            docs = layers.get("docs") or {}
            check(bool(code.get("ok")) and bool(docs.get("ok")),
                  "оба слоя измерены",
                  f"code={code.get('ok')} docs={docs.get('ok')}")
            for name, layer in (("code", code), ("docs", docs)):
                for metric in ("context_relevance", "evidence_recall",
                               "faithfulness"):
                    val = layer.get(metric)
                    check(val is None or 0.0 <= float(val) <= 1.0,
                          f"{name}.{metric}: доля в [0,1] или None", str(val))
            check(without.get("retrieval", {}).get("ok") is False,
                  "без ops блок retrieval = ok=false с причиной")
            check(all(r.get("reason") == "" for r in (code.get("rows") or [])
                      if r.get("id") not in ()),
                  "ни один кодовый вопрос не упал с ошибкой",
                  str([r for r in (code.get("rows") or []) if r.get("reason")][:1]))
    finally:
        facade.close()
finally:
    shutil.rmtree(TMP, ignore_errors=True)


def test_fusion_tax() -> None:
    """fusion-tax-diagnostic: ранг гибрида против лучшего канала и вывод о весах."""
    from ragraf import fusiondiag

    hits = [{"path": "a.md"}, {"path": "a.md"}, {"path": "b.md"}]
    check(fusiondiag.first_rank(hits, {"a.md"}, 5) == 1,
          "ранг: повтор пути не считается вторым местом")
    check(fusiondiag.first_rank(hits, {"b.md"}, 5) == 2,
          "ранг: уникальные пути 1,2 — b.md второй")
    check(fusiondiag.first_rank(hits, {"b.md"}, 1) is None,
          "ранг: за пределом k эталон не найден")

    c1 = fusiondiag.classify_fusion(3, 1, None)
    check(c1["direction"] == "down" and c1["best_channel"] == "lexical"
          and c1["delta"] == 2,
          "классификация: гибрид 3 при лексике 1 — down", str(c1))
    c2 = fusiondiag.classify_fusion(2, None, 3)
    check(c2["direction"] == "up" and c2["best_channel"] == "vector",
          "классификация: гибрид 2 при векторе 3 — up", str(c2))
    check(fusiondiag.classify_fusion(1, 1, 1)["direction"] == "unchanged",
          "классификация: тот же ранг — unchanged")
    check(fusiondiag.classify_fusion(None, None, None)["direction"] == "unchanged",
          "классификация: ни один канал не нашёл — unchanged")

    rows = [
        {"id": "q1", "direction": "down", "lexical_rank": 1, "vector_rank": None,
         "hybrid_rank": 3, "best_rank": 1},
        {"id": "q2", "direction": "up", "lexical_rank": None, "vector_rank": 3,
         "hybrid_rank": 2, "best_rank": 3},
        {"id": "q3", "direction": "unchanged", "lexical_rank": 1, "vector_rank": 1,
         "hybrid_rank": 1, "best_rank": 1},
        {"id": "q4", "direction": "up", "lexical_rank": 4, "vector_rank": None,
         "hybrid_rank": 3, "best_rank": 4},
        {"id": "q5", "direction": "unchanged", "lexical_rank": None, "vector_rank": None,
         "hybrid_rank": None, "best_rank": None},
    ]
    summary = fusiondiag.diagnose(rows, k=5)
    check(summary["n"] == 5 and summary["up"] == 2 and summary["down"] == 1
          and summary["unchanged"] == 2,
          "сводка: up=2 down=1 unchanged=2", str((summary["up"], summary["down"], summary["unchanged"])))
    check(summary["regression_share"] == 0.2 and summary["regression_ids"] == ["q1"],
          "регрессии: 1/5=0.2 и id назван", str(summary["regression_share"]))
    check(summary["single_channel_queries"] == ["q1", "q2", "q4"]
          and summary["only_lexical"] == ["q1", "q4"]
          and summary["only_vector"] == ["q2"],
          "каналы: где эталон нашёл только один канал",
          str(summary["single_channel_queries"]))
    check(summary["coverage"] == {"lexical": 3, "vector": 2, "hybrid": 4},
          "покрытие каналов названо", str(summary["coverage"]))
    check(summary["p_value_sign_ranks"] == 1.0
          and summary["paired_test"]["up"] == 0 and summary["paired_test"]["down"] == 0
          and summary["bootstrap"]["delta_pp"] == 0.0,
          "p-значение по рангам и парный hit@k посчитаны",
          str((summary["p_value_sign_ranks"], summary["paired_test"], summary["bootstrap"])))
    decision = summary["decision"]
    check(decision["change"] is False
          and decision["weights"] == {"lex": 1.0, "vec": 1.0}
          and "лексика сильнее" in decision["reason"]
          and decision["proposed"] == {"lex": 1.2, "vec": 0.8},
          "решение: веса по умолчанию не меняются, предложение названо по данным",
          str(decision))
    no_vec = fusiondiag.diagnose([
        {"id": "x", "direction": "unchanged", "lexical_rank": 1,
         "vector_rank": None, "hybrid_rank": 1, "best_rank": 1}])
    check(no_vec["decision"]["change"] is False
          and "векторный канал не дал" in no_vec["decision"]["reason"],
          "без вектора: веса вслепую не меняются", str(no_vec["decision"]))


def test_multihop_bridge() -> None:
    """multi-hop-bridge-second-pass: sourceRecall, второй поиск и отрицательный случай."""
    from ragraf import multihop

    docs = {
        "docs/partners.md": "Технобанк — банк-партнёр. Партнёрский тариф уточняется отдельно.",
        "docs/tariffs.md": "Тариф для партнёров: 1%.",
        "docs/limit.md": "Лимит снятия наличных — 500 BYN.",
    }

    def terms(text):
        return {word[:5] for word in multihop._content_words(text)}

    def search(query, limit=3):
        words = terms(query)
        out = []
        for path, text in docs.items():
            overlap = len(words & terms(text))
            if overlap:
                out.append((overlap, path, text))
        out.sort(key=lambda item: (-item[0], item[1]))
        return [{"path": p, "snippet": t, "start_line": 1} for _, p, t in out[:limit]]

    q = "какой тариф снятия в банкомате Технобанка?"
    first = search(q, limit=1)
    cov0 = multihop.source_recall(["docs/partners.md", "docs/tariffs.md"], first)
    check(cov0["recall"] == 0.5 and cov0["all"] is False
          and cov0["missing"] == ["docs/tariffs.md"],
          "sourceRecall: найден один из двух — 0.5, all=false", str(cov0))
    check(multihop.source_recall(["docs/partners.md"], first)["all"] is True,
          "sourceRecall: один обязательный источник найден — all=true")
    queries = multihop.bridge_queries(q, first)
    check(bool(queries) and "Технобанк" in queries[0]
          and "партнёр" in queries[0].lower(),
          "мост: сущность и отношение из первого пассажа", str(queries))
    res = multihop.second_pass_search(
        q, first, search, required_sources=["docs/partners.md", "docs/tariffs.md"])
    check(res["triggered"] is True and res["sufficient"] is True
          and res["source_recall_after"]["all"] is True
          and res["source_recall_after"]["recall"] == 1.0,
          "второй проход: оба источника найдены", str(res)[:260])
    check(res["hits"][0] is first[0] and res["bridge_preserved"] is True,
          "мостовой пассаж первого прохода не потерян и остаётся первым")
    single_first = search("какой лимит снятия наличных?", limit=1)
    single = multihop.second_pass_search(
        "какой лимит снятия наличных?", single_first, search,
        required_sources=["docs/limit.md"])
    check(single["triggered"] is False and single["sufficient"] is True
          and single["hits"] == single_first,
          "одно-страничный вопрос: второй проход не запущен, точность не ухудшена",
          str(single)[:200])
    no_bridge = multihop.second_pass_search(
        "сколько стоит обслуживание карты?", [{"path": "docs/card.md",
                                               "snippet": "обслуживание карты 5 BYN"}],
        search)
    check(no_bridge["triggered"] is False and no_bridge["new_hits"] == [],
          "без моста: второй проход не запущен", str(no_bridge)[:180])
    questions = [
        {"id": "mh", "required_sources": ["docs/partners.md", "docs/tariffs.md"]},
        {"id": "sp", "required_sources": ["docs/limit.md"]},
    ]
    ev = multihop.evaluate_source_recall(questions, {"mh": res["hits"],
                                                      "sp": single_first})
    check(ev["n"] == 2 and ev["all_sources_questions"] == 2
          and ev["all_sources_share"] == 1.0 and ev["mean_recall"] == 1.0,
          "метрика набора: все обязательные источники в контексте", str(ev)[:220])


test_fusion_tax()
test_multihop_bridge()

print()
print(f"итог: пройдено {PASS}, провалено {FAIL}")
raise SystemExit(0 if FAIL == 0 else 1)
