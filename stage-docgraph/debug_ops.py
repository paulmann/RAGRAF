# -*- coding: utf-8 -*-
"""Разбор: кто с кем делит сущность в песочном корпусе с маркерами."""

from __future__ import annotations

import base64
import json
import os
import secrets
import sqlite3
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src"
sys.path.insert(0, str(SRC))

LONG = ("Абзац документа о выкладке, индексации и проверках. " * 5).strip()
DOC_A = (f"# Руководство\n\nМетка: MARKER-ALPHA. {LONG} RAGRAF хранит факты.\n\n"
         f"## Раздел\n\n{LONG} RAGRAF строит индекс.\n")
DOC_B = f"# Заметки\n\nМетка: MARKER-BETA. {LONG} RAGRAF отдаёт ответы.\n"
DOC_C = f"# Заметка\n\nМетка: MARKER-GAMMA. Только о выкладке. {LONG}\n"


class Transport:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, request: dict) -> dict:
        self.calls += 1
        messages = (request.get("json") or {}).get("messages") or []
        content = str(messages[-1].get("content") or "") if messages else ""
        text = content.rsplit("\n\n", 1)[-1] if "\n\n" in content else content
        quote = text[:60] if len(text) >= 60 else text
        other = text[60:140] if len(text) >= 140 else text[:40]
        name = ""
        for token in ("MARKER-ALPHA", "MARKER-BETA", "MARKER-GAMMA"):
            if token in text:
                name = token
                break
        if not name:
            name = "RAGRAF" if "RAGRAF" in text else "выкладка"
        print(f"  [транспорт {self.calls}] имя={name!r} начало текста={text[:60]!r}")
        payload = {"entities": [{"name": name, "kind": "system", "quote": quote},
                                {"name": f"Тема {self.calls}", "kind": "concept",
                                 "quote": other}],
                   "relations": [{"from": name, "to": f"Тема {self.calls}",
                                  "kind": "mentions", "quote": quote}]}
        body = {"choices": [{"message": {"content": json.dumps(payload,
                                                              ensure_ascii=False)}}]}
        return {"status": 200, "body": json.dumps(body, ensure_ascii=False)}


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_ops_debug_"))
    (tmp / "catalog").mkdir()
    os.environ["RAGRAF_CATALOG_DIR"] = str(tmp / "catalog")
    os.environ["RAGRAF_HOME"] = str(tmp / "home")
    os.environ["RAGRAF_CONFIG_DIR"] = str(tmp / "config")
    os.environ["RAGRAF_SECRETS_KEY"] = base64.b64encode(secrets.token_bytes(32)).decode()

    from ragraf import docgraph_extract as ex
    from ragraf import docgraph_ops as ops
    from ragraf import llm as llm_mod
    from ragraf import settings as settings_mod
    from ragraf.config import load as load_config
    from ragraf.indexer import Indexer
    from ragraf.init_corpus import create_config

    corpus = tmp / "corpus"
    (corpus / "docs").mkdir(parents=True)
    for name, text in (("guide.md", DOC_A), ("notes.md", DOC_B), ("solo.md", DOC_C)):
        (corpus / "docs" / name).write_text(text, encoding="utf-8", newline="\n")
    cfg_path, _ = create_config(corpus, project="probe",
                                config_path=corpus / "corpus.yaml")
    text = cfg_path.read_text(encoding="utf-8").replace("joern_enabled: true",
                                                        "joern_enabled: false")
    cfg_path.write_text(text, encoding="utf-8", newline="\n")
    cfg = load_config(cfg_path)
    indexer = Indexer(cfg, mode="fast")
    try:
        report = indexer.run(with_vectors=False)
    finally:
        indexer.close()
    rev = str(report.rev_id)

    values = dict(settings_mod.DEFAULTS)
    values.update({"llm_enabled": True, "llm_provider": "local", "llm_model": "fake",
                   "llm_prompt_version": "docgraph-v1", "llm_secret_name": ""})
    ex.run(cfg, rev, values=values,
           client=llm_mod.LLMClient(cfg, config=llm_mod.config_from_settings(values),
                                    transport=Transport()))

    conn = sqlite3.connect(str(cfg.lexvec_db))
    conn.row_factory = sqlite3.Row
    print("\nупоминания по документам:")
    for row in conn.execute(
            "SELECT path, entity_id, start_line, end_line FROM entity_mention "
            "WHERE rev_id = ? ORDER BY path, start_line", (rev,)):
        name = conn.execute("SELECT name FROM entity WHERE rev_id=? AND entity_id=?",
                            (rev, row["entity_id"])).fetchone()["name"]
        print(f"  {row['path']}:{row['start_line']}-{row['end_line']} {name!r}")
    print("\nсвязи solo.md:")
    data = ops.doc_relations(conn, rev, doc="docs/solo.md")
    for pair in data.get("pairs") or []:
        names = [via["name"] for via in pair["via_entities"]]
        print(f"  {pair['from']} ↔ {pair['to']} через {names}")
    print("связи guide.md:")
    data = ops.doc_relations(conn, rev, doc="docs/guide.md")
    for pair in data.get("pairs") or []:
        names = [via["name"] for via in pair["via_entities"]]
        print(f"  {pair['from']} ↔ {pair['to']} через {names}")
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
