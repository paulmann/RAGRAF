# -*- coding: utf-8 -*-
"""Контроль избыточности контекста ответа (redundancy-control-context).

Проверяется:
  1. unit select_distinct: копии по косинусу снимаются, различное остаётся,
     порядок и лимит соблюдены, dup_of_rank верный;
  2. тот же путь + пересечение строк — дубль; тот же путь без пересечения — нет;
  3. без векторов: идентичный текст (Jaccard ≥ 0.8) снимается, похожий — остаётся;
  4. context_trace: снятый дубль имеет cut="redundant" и dup_of;
  5. живой песочный корпус (две одинаковые копии docs/dup_a.md и docs/dup_b.md,
     индекс без векторов → запасной признак Jaccard): op_answer по умолчанию
     оставляет один пассаж, называет снятый дубль в redundancy.dropped и limits,
     served_context помечает его cut="redundant"; с passage_dedup=False кэш-ключ
     свой и оба пассажа в промпте; приманка — различные документы об одной теме
     контролем не срезаются.
"""

from __future__ import annotations

import base64
import json
import os
import pathlib
import secrets
import shutil
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import generate as gen  # noqa: E402
from ragraf import redundancy as red  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def _c(cid: str, path: str, text: str = "", start=None, end=None) -> dict:
    return {"chunk_id": cid, "path": path, "text": text,
            "start_line": start, "end_line": end}


def test_select_distinct_cosine() -> None:
    a = _c("c1", "src/a.py", "альфа текст")
    b = _c("c2", "src/b.py", "бета текст")
    c = _c("c3", "src/c.py", "гамма текст")
    vectors = {"c1": [1.0, 0.0, 0.0], "c2": [0.99, 0.1, 0.0], "c3": [0.0, 1.0, 0.0]}
    kept, dropped = red.select_distinct([a, b, c], 5, vectors)
    check([k["chunk_id"] for k in kept] == ["c1", "c3"],
          "копия по косинусу (0.995) снята, различное (cos 0) остаётся",
          str([k["chunk_id"] for k in kept]))
    check(len(dropped) == 1 and dropped[0]["chunk_id"] == "c2"
          and dropped[0]["dup_of_rank"] == 1 and dropped[0]["dup_of_rank"] == 1
          and dropped[0]["by"] == "cosine" and dropped[0]["dup_of_path"] == "src/a.py",
          "снятый дубль называет ранг, путь и признак cosine", str(dropped))
    kept2, dropped2 = red.select_distinct([a, b, c], 1, vectors)
    check([k["chunk_id"] for k in kept2] == ["c1"] and dropped2 == [],
          "лимит 1: сверх лимита не считается дублем и снятым не называется",
          f"{kept2} {dropped2}")
    same_vec = {"c1": [1.0, 0.0, 0.0], "c9": [1.0, 0.0, 0.0]}
    kept3, dropped3 = red.select_distinct([a, a | {"chunk_id": "c9"}], 5, same_vec)
    check(len(kept3) == 1 and dropped3 and dropped3[0]["chunk_id"] == "c9"
          and dropped3[0]["by"] == "cosine",
          "одинаковый вектор у двух chunk_id — дубль cosine", str(dropped3))
    kept4, dropped4 = red.select_distinct([], 5, vectors)
    check(kept4 == [] and dropped4 == [], "пустой список — пустой ответ")
    # различный текст, но с похожей темой: cos 0.80 < 0.92 — остаётся
    v = {"c1": [1.0, 0.0], "c2": [0.8, 0.6]}
    kept5, dropped5 = red.select_distinct([a, b], 5, v)
    check(len(kept5) == 2 and not dropped5, "cos 0.80 ниже порога — оба остаются")


def test_lines_and_fallback() -> None:
    p1 = _c("x1", "src/same.py", "текст один", 10, 20)
    p2 = _c("x2", "src/same.py", "другой текст", 15, 25)
    kept, dropped = red.select_distinct([p1, p2], 5, {})
    check(len(kept) == 1 and dropped and dropped[0]["by"] == "lines",
          "тот же путь + пересечение строк → дубль lines", str(dropped))
    p3 = _c("x3", "src/same.py", "соседний текст", 21, 30)
    kept2, dropped2 = red.select_distinct([p1, p3], 5, {})
    check(len(kept2) == 2 and not dropped2,
          "тот же путь без пересечения строк — не дубль", str(dropped2))
    text = "уникальный регламент архивирования отчётов холодное хранилище копий"
    d1 = _c("d1", "docs/a.md", text)
    d2 = _c("d2", "docs/b.md", text)
    d3 = _c("d3", "docs/c.md", "совершенно другой документ про сборку выпуска")
    kept3, dropped3 = red.select_distinct([d1, d2, d3], 5, {})
    check([k["chunk_id"] for k in kept3] == ["d1", "d3"]
          and dropped3 and dropped3[0]["by"] == "jaccard",
          "без векторов идентичный текст снят Jaccard, различный остался",
          f"{[k['chunk_id'] for k in kept3]} {dropped3}")
    short1 = _c("s1", "docs/a.md", "и в на да")
    short2 = _c("s2", "docs/b.md", "и в на да")
    kept4, dropped4 = red.select_distinct([short1, short2], 5, {})
    check(len(kept4) == 2 and not dropped4,
          "короткие служебные слова не делают текст дублем")
    check(red.cosine(None, [1.0]) is None and red.cosine([0.0, 0.0], [1.0, 0.0]) is None,
          "нет вектора / нулевая норма — косинус None")
    check(red.jaccard(set(), {"a"}) == 0.0, "пустое множество слов — Jaccard 0")


def test_context_trace_redundant() -> None:
    hits = [
        {"chunk_id": "c1", "path": "src/a.py", "start_line": 1, "end_line": 9, "score": 10.0},
        {"chunk_id": "c2", "path": "src/b.py", "start_line": 1, "end_line": 9, "score": 9.0},
        {"chunk_id": "c3", "path": "src/c.py", "start_line": 1, "end_line": 9, "score": 8.0},
    ]
    selected = [_c("c1", "src/a.py", "текст один", 1, 9),
                _c("c2", "src/b.py", "текст один", 1, 9)]
    passages = [selected[0]]
    prompt = gen.build_prompt("вопрос", passages)
    trace = gen.context_trace(hits, selected, passages, prompt,
                              [{"chunk_id": "c2", "dup_of_rank": 1, "by": "cosine"}])
    rows = {row["chunk_id"]: row for row in trace}
    check(rows["c1"]["in_prompt"] is True and rows["c1"]["cut"] == "",
          "оставленный пассаж в промпте целиком", str(rows["c1"]))
    check(rows["c2"]["cut"] == "redundant" and rows["c2"]["dup_of"] == 1
          and rows["c2"]["in_prompt"] is False,
          "снятый дубль: cut=redundant, dup_of=1, не в промпте", str(rows["c2"]))
    check(rows["c3"]["cut"] == "passages",
          "хит без пассажа остаётся cut=passages", str(rows["c3"]))


def test_live_sandbox() -> int:
    saved_env = {k: os.environ.get(k) for k in (
        "RAGRAF_CATALOG_DIR", "RAGRAF_HOME", "RAGRAF_CONFIG_DIR",
        "RAGRAF_SECRETS_KEY", "RAGRAF_AGENT", "RAGRAF_EDITION_LICENSE",
        "RAGRAF_EDITION_PUBKEY", "RAGRAF_EDITION", "RAGRAF_EDITION_BASELINE")}
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_redundancy_"))
    try:
        (tmp / "catalog").mkdir()
        os.environ["RAGRAF_CATALOG_DIR"] = str(tmp / "catalog")
        os.environ["RAGRAF_HOME"] = str(tmp / "home")
        os.environ["RAGRAF_CONFIG_DIR"] = str(tmp / "config")
        os.environ["RAGRAF_SECRETS_KEY"] = base64.b64encode(
            secrets.token_bytes(32)).decode("ascii")
        os.environ["RAGRAF_AGENT"] = "test-redundancy"

        from ragraf import edition as edition_mod
        from ragraf import llm as llm_mod
        from ragraf import signing
        from ragraf.config import load as load_config
        from ragraf.facade import Facade
        from ragraf.indexer import Indexer
        from ragraf.init_corpus import create_config

        key = tmp / "key.txt"
        signing.ensure_key(key)
        license_file = tmp / "red.license"
        license_file.write_bytes(json.dumps(
            {"schema": 1, "edition": "enterprise", "licensee": "проверка",
             "expires_at": "2099-12-31"}, ensure_ascii=False, indent=2).encode("utf-8"))
        signing.sign_file(license_file, key)
        os.environ[edition_mod.LICENSE_ENV] = str(license_file)
        os.environ[edition_mod.PUBKEY_ENV] = signing.public_key_b64(key)
        os.environ.pop(edition_mod.DECLARED_ENV, None)
        os.environ.pop(edition_mod.BASELINE_ENV, None)

        dup_text = (
            "# Регламент архива\n\n"
            "Уникальный регламент архивирования хранит копии отчётов в холодном "
            "хранилище и сверяет подписи партий.\n\n"
            "Повторная выгрузка архива идёт по расписанию и пишет журнал партий.\n")
        corpus = tmp / "corpus"
        files = {
            "src/a.py": "def alpha():\n    return 1\n",
            "src/b.py": "def beta():\n    return 2\n",
            "src/c.py": "def gamma():\n    return 3\n",
            "docs/dup_a.md": dup_text,
            "docs/dup_b.md": dup_text,
            "docs/other.md": (
                "# Заметки о сборке\n\n"
                "Сборка запускается скриптом выпуска и проверяет теги.\n"),
        }
        for rel, body in files.items():
            path = corpus / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8", newline="\n")
        cfg_path, _scan = create_config(corpus, project="redprobe",
                                        config_path=corpus / "corpus.yaml")
        text = cfg_path.read_text(encoding="utf-8").replace(
            "joern_enabled: true", "joern_enabled: false")
        cfg_path.write_text(text, encoding="utf-8", newline="\n")
        cfg = load_config(cfg_path)
        indexer = Indexer(cfg, mode="fast")
        try:
            indexer.run(with_vectors=False)
        finally:
            indexer.close()

        original_llm = llm_mod.LLMClient

        class FakeLLM:
            prompts: list[str] = []

            def status(self):
                return {"configured": True, "state": "local", "code": "",
                        "reason": "", "model": "stub"}

            def complete(self, prompt, **kwargs):
                type(self).prompts.append(prompt)
                import re as _re

                match = _re.search(r"\[\d+\]\s+(\S+):(\d+)", prompt)
                addr = (f"{match.group(1)}:{match.group(2)}" if match else "docs/dup_a.md:1")
                return {"text": f"Регламент архива описан так ({addr}).",
                        "model": "stub", "cached": False}

        llm_mod.LLMClient = FakeLLM
        fc = Facade(cfg, tool="selftest", telemetry=False, watch=False)
        q = "регламент архивирования отчётов холодное хранилище"
        try:
            first = fc.op_answer(q, limit=5, max_passages=5)
            red1 = first.get("redundancy") or {}
            check(red1.get("applied") is True and red1.get("vectors") is False,
                  "контроль применён, векторов нет — запасной признак Jaccard", str(red1))
            dropped = red1.get("dropped") or []
            check(len(dropped) == 1 and dropped[0].get("by") == "jaccard",
                  "один дубль снят по Jaccard", str(dropped))
            kept_names = {str(x) for x in ((first.get("result") or {}).get("passages") or [])}
            check(len(kept_names) == 1 and any(n.startswith("docs/dup_") for n in kept_names),
                  "в промпт остался один пассаж из двух копий", str(kept_names))
            limits = " ".join(str(x) for x in first.get("limits") or [])
            check("контроль избыточности" in limits and "1" in limits,
                  "limits называет снятый дубликат", limits[:160])
            trace = first.get("served_context") or []
            red_rows = [row for row in trace if row.get("cut") == "redundant"]
            check(len(red_rows) == 1 and red_rows[0].get("dup_of") == 1,
                  "served_context: снятый хит помечен cut=redundant, dup_of=1",
                  str(red_rows))
            prompt = FakeLLM.prompts[-1] if FakeLLM.prompts else ""
            check(("docs/dup_a.md" in prompt) != ("docs/dup_b.md" in prompt),
                  "в промпте ровно одна из двух копий")
            again = fc.op_answer(q, limit=5, max_passages=5)
            check((again.get("cache") or {}).get("hit") is True,
                  "повтор с контролем берётся из кэша по тому же ключу",
                  str(again.get("cache")))

            fc.passage_dedup = False
            try:
                off = fc.op_answer(q, limit=5, max_passages=5)
            finally:
                fc.passage_dedup = None
            red2 = off.get("redundancy") or {}
            check(red2.get("applied") is False and not red2.get("dropped"),
                  "passage_dedup=False выключает контроль", str(red2))
            names_off = {str(x).split(":")[0] for x in ((off.get("result") or {}).get("passages") or [])}
            check({"docs/dup_a.md", "docs/dup_b.md"} <= names_off,
                  "без контроля в промпте обе копии", str(names_off))
            prompt_off = FakeLLM.prompts[-1] if FakeLLM.prompts else ""
            check("docs/dup_a.md" in prompt_off and "docs/dup_b.md" in prompt_off,
                  "без контроля обе копии дошли до модели")

            # приманка: различные документы не срезаются контролем
            other = fc.op_answer("сборка скриптом выпуска теги", limit=5, max_passages=5)
            red3 = other.get("redundancy") or {}
            check(not red3.get("dropped"),
                  "приманка: различные документы об одной теме не сняты", str(red3))
        finally:
            llm_mod.LLMClient = original_llm
    finally:
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


def main() -> int:
    print(__doc__.splitlines()[0])
    test_select_distinct_cosine()
    test_lines_and_fallback()
    test_context_trace_redundant()
    test_live_sandbox()
    print()
    print("=" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    print("=" * 70)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
