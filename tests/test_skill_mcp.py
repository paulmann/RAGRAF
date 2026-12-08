# -*- coding: utf-8 -*-
"""Навыки поверх MCP: проводной контракт SEP-2640 на песочном корпусе.

Зачем набор. Расширение `io.modelcontextprotocol/skills` — это не «ещё один
инструмент», а обязательства: объявить расширение, отдать `skills/list` с ПОЛНЫМ
манифестом (иначе согласие клиента привязывается не к тому набору), ответить
`skills/get` даже для навыка вне листинга, отдавать файл только из манифеста и
честно отвечать `-32602` на неизвестный URI. Ни одно из этих утверждений нельзя
подтвердить чтением кода: они видны только в ответах сервера.

Набор герметичен: корпус, конфигурация, каталог реестра и «чужие» каталоги
навыков — во временном каталоге; живые навыки и живой реестр не читаются.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import shutil
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

PASS = 0
FAIL = 0


def check(condition: bool, title: str, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  [OK ] {title}")
    else:
        FAIL += 1
        print(f"  [FAIL] {title}" + (f"\n      {detail}" if detail else ""))


def sandbox() -> pathlib.Path:
    try:
        return pathlib.Path(tempfile.mkdtemp(prefix="ragraf-skillmcp-"))
    except OSError:
        base = REPO / ".ragraf" / "tmp" / "tests"
        base.mkdir(parents=True, exist_ok=True)
        return pathlib.Path(tempfile.mkdtemp(prefix="ragraf-skillmcp-", dir=base))


def make_skill(root: pathlib.Path, name: str, description: str = "probe skill",
               files: dict[str, str] | None = None) -> pathlib.Path:
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n\nBody of {name}.\n",
        encoding="utf-8", newline="\n")
    for rel, text in (files or {}).items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    return folder


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main() -> int:
    tmp = sandbox()
    os.environ["RAGRAF_CATALOG_DIR"] = str(tmp / "catalog")
    os.environ.setdefault("RAGRAF_GATE_MODE", "warn")
    try:
        from ragraf import init_corpus, mcp_server
        from ragraf.config import load as load_config

        corpus = tmp / "corpus"
        (corpus / "docs" / "skills").mkdir(parents=True)
        (corpus / "src").mkdir()
        (corpus / ".gitignore").write_text("probe\n", encoding="utf-8")
        (corpus / "src" / "mod.py").write_text("VALUE = 1\n", encoding="utf-8")
        make_skill(corpus / "docs" / "skills", "alpha", "alpha skill",
                   {"reference/guide.md": "# Guide\n", "scripts/run.py": "print(1)\n"})
        make_skill(corpus / "docs" / "skills", "beta", "beta skill")
        # Навык с расхождением имени: в листинг попасть не должен.
        mismatch = corpus / "docs" / "skills" / "gamma"
        mismatch.mkdir()
        (mismatch / "SKILL.md").write_text(
            "---\nname: Gamma Display\ndescription: mismatched\n---\nbody\n",
            encoding="utf-8")

        # «Чужой» харнесс: свой каталог навыков и один навык с тем же именем,
        # что у корпуса, — проверка коллизии имён.
        foreign = tmp / "foreign-skills"
        make_skill(foreign, "alpha", "alpha from harness")
        make_skill(foreign, "delta", "delta skill")
        integrations = corpus / "integrations"
        integrations.mkdir()
        (integrations / "index.json").write_text(json.dumps({
            "schema": 1,
            "products": [
                {"slug": "probeharness", "title": "Probe Harness",
                 "skills": {"native": "skill-md",
                            "roots": {"global": [str(foreign)], "project": []},
                            "config": {"path": "", "key": "", "format": ""},
                            "restart_required": True,
                            "measured_at": "2026-12-09"}},
                {"slug": "toolonly", "title": "Tool Only",
                 "skills": {"native": "tool-only",
                            "roots": {"global": [], "project": []},
                            "config": {"path": "", "key": "", "format": ""}}},
            ],
        }, ensure_ascii=False, indent=2), encoding="utf-8")

        cfg_path, _scan = init_corpus.create_config(
            corpus, project="skillmcp", config_path=corpus / "corpus.yaml")
        cfg_path.write_text(
            cfg_path.read_text(encoding="utf-8").replace(
                "joern_enabled: true", "joern_enabled: false"),
            encoding="utf-8", newline="\n")
        cfg = load_config(cfg_path)

        # Индекс нужен ради конверта ответа (ревизия), а не ради самих навыков.
        # Собирается без векторов и без CPG: проверяется проводной слой, а не
        # качество индексации.
        from ragraf.indexer import Indexer

        indexer = Indexer(cfg, mode="fast")
        try:
            report = indexer.run(with_vectors=False)
        finally:
            indexer.close()
        check(bool(report.ok), "песочный индекс собран", f"ok={report.ok}")

        server = mcp_server.McpServer(str(cfg_path), agent="probe",
                                      agent_kind="internal", watch=False)

        def call(method: str, params: dict | None = None):
            return server.handle({"jsonrpc": "2.0", "id": 1, "method": method,
                                  "params": params or {}}) or {}

        print("1. initialize: объявление расширения и числа")
        init = call("initialize", {"protocolVersion": "2025-06-18",
                                   "clientInfo": {"name": "probe", "version": "1"}})
        result = init.get("result") or {}
        caps = result.get("capabilities") or {}
        extensions = caps.get("extensions") or {}
        check(mcp_server.SKILLS_EXTENSION in extensions,
              "расширение навыков объявлено", str(list(extensions)))
        check(bool(caps.get("resources")),
              "возможность resources объявлена (требование расширения)")
        check((extensions.get(mcp_server.SKILLS_EXTENSION) or {}).get("directoryRead")
              is True, "directoryRead обещает resources/directory/read")
        info = result.get("serverInfo") or {}
        check(int(info.get("skills") or 0) >= 2, "serverInfo называет число навыков",
              str(info))
        check("corpus" in (info.get("skillSources") or []),
              "serverInfo называет источники", str(info.get("skillSources")))
        check("skill://" in (result.get("instructions") or ""),
              "указатель на skill:// есть в инструкциях")

        print("2. skills/list: полный манифест и хэши")
        listing = call("skills/list")
        skills = (listing.get("result") or {}).get("skills") or []
        names = sorted({item["uri"].split("/")[3] for item in skills
                        if item["uri"].startswith("skill://corpus/")})
        check(names == ["alpha", "beta"],
              "в листинге только публикуемые навыки корпуса", str(names))
        alpha = next(item for item in skills
                     if item["uri"] == "skill://corpus/alpha/SKILL.md")
        check(len(alpha["resources"]) == 3,
              "resources перечисляет все файлы навыка", str(alpha["resources"]))
        body = (corpus / "docs" / "skills" / "alpha" / "SKILL.md").read_bytes()
        first = alpha["resources"][0]
        check(first["uri"] == alpha["uri"], "первым идёт сам SKILL.md")
        check(first["digest"] == "sha256:" + hashlib.sha256(body).hexdigest(),
              "digest тела — sha256 сырых байт", first["digest"])
        check(first["size"] == len(body), "size совпадает с длиной файла")
        check(sum(int(r["size"]) for r in alpha["resources"]) ==
              sum(len((corpus / "docs" / "skills" / "alpha" / r["uri"]
                       .split("/alpha/", 1)[1]).read_bytes())
                  for r in alpha["resources"]),
              "сумма size равна объёму файлов")
        check(all(r["digest"].startswith("sha256:") and len(r["digest"]) == 71
                  for r in alpha["resources"]), "у каждого файла digest нужной формы")

        print("3. Пагинация: запись атомарна, курсор возвращается")
        old_page = mcp_server.SKILL_PAGE
        mcp_server.SKILL_PAGE = 2
        try:
            page1 = call("skills/list")
            page2 = call("skills/list",
                         {"cursor": (page1.get("result") or {}).get("nextCursor")})
            check(len((page1.get("result") or {})["skills"]) == 2,
                  "страница ограничена размером")
            check(bool((page1.get("result") or {}).get("nextCursor")),
                  "курсор продолжения выдан")
            check(bool((page2.get("result") or {}).get("skills")),
                  "вторая страница не пуста")
            bad = call("skills/list", {"cursor": "abc"})
            check((bad.get("error") or {}).get("code") == -32602,
                  "нечисловой курсор — ошибка вызова")
        finally:
            mcp_server.SKILL_PAGE = old_page

        print("4. skills/get: известный, чужой и неизвестный URI")
        got = call("skills/get", {"uri": "skill://corpus/alpha/SKILL.md"})
        entry = (got.get("result") or {}).get("skill") or {}
        check(entry.get("uri") == alpha["uri"], "запись совпадает с листингом")
        check(entry.get("_meta", {}).get(
                  "io.modelcontextprotocol.skills/source") == "corpus",
              "происхождение видно в записи", str(entry.get("_meta")))
        foreign_get = call("skills/get", {"uri": "skill://probeharness/delta/SKILL.md"})
        check(bool((foreign_get.get("result") or {}).get("skill")),
              "навык другого источника доступен по своему URI")
        unknown = call("skills/get", {"uri": "skill://corpus/nothing/SKILL.md"})
        check((unknown.get("error") or {}).get("code") == -32602,
              "неизвестный URI — -32602", str(unknown.get("error")))
        mismatch_get = call("skills/get", {"uri": "skill://corpus/gamma/SKILL.md"})
        check((mismatch_get.get("error") or {}).get("code") == -32602,
              "непубликуемый навык не отдаётся по skill://",
              str(mismatch_get.get("error")))

        print("5. resources/read: файл по URI, без активации")
        read = call("resources/read", {"uri": "skill://corpus/alpha/SKILL.md"})
        item = ((read.get("result") or {}).get("contents") or [{}])[0]
        check(item.get("mimeType") == "text/markdown", "MIME тела — text/markdown",
              str(item.get("mimeType")))
        check(str(item.get("text") or "").startswith("---"),
              "текст файла отдан целиком")
        check(item.get("_meta", {}).get(
                  "io.modelcontextprotocol.skills/activate") is False,
              "чтение не выдаёт себя за активацию навыка")
        ref = call("resources/read",
                   {"uri": "skill://corpus/alpha/reference/guide.md"})
        ref_item = ((ref.get("result") or {}).get("contents") or [{}])[0]
        check(ref_item.get("mimeType") == "text/markdown" and
              "# Guide" in str(ref_item.get("text")),
              "файл справки читается по своему URI")
        outside = call("resources/read", {"uri": "skill://corpus/alpha/nothing.md"})
        check((outside.get("error") or {}).get("code") == -32602,
              "файл вне манифеста не читается", str(outside.get("error")))
        traversal = call("resources/read",
                         {"uri": "skill://corpus/alpha/../alpha/SKILL.md"})
        check((traversal.get("error") or {}).get("code") == -32602,
              "обход пути через .. отклонён", str(traversal.get("error")))

        print("6. resources/directory/read: прямые дети и отказы")
        directory = call("resources/directory/read",
                         {"uri": "skill://corpus/alpha"})
        children = (directory.get("result") or {}).get("resources") or []
        names = [c["name"] for c in children]
        check(names == ["SKILL.md", "reference", "scripts"],
              "дети корня навыка", str(names))
        dirs = [c for c in children if c.get("mimeType") == "inode/directory"]
        check([c["name"] for c in dirs] == ["reference", "scripts"],
              "подкаталоги помечены inode/directory", str(dirs))
        nested = call("resources/directory/read",
                      {"uri": "skill://corpus/alpha/reference"})
        check([c["name"] for c in (nested.get("result") or {}).get("resources") or []]
              == ["guide.md"], "дети подкаталога")
        not_dir = call("resources/directory/read",
                       {"uri": "skill://corpus/alpha/SKILL.md"})
        check((not_dir.get("error") or {}).get("code") == -32602,
              "файл вместо каталога — -32602", str(not_dir.get("error")))

        print("7. Коллизия имён: два источника — два URI")
        alphas = [item for item in skills if item["uri"].endswith("/alpha/SKILL.md")]
        check(len(alphas) == 2, "оба навыка с именем alpha в листинге",
              str([i["uri"] for i in alphas]))
        check(len({item["uri"] for item in alphas}) == 2,
              "URI различаются источником, а не затеняют друг друга")

        print("8. Инструменты: состав и вызовы")
        tools = call("tools/list")
        names = {t["name"] for t in (tools.get("result") or {}).get("tools") or []}
        required = {"ragraf_skill_sources", "ragraf_skill_entry",
                    "ragraf_skill_export", "ragraf_skill_import",
                    "ragraf_skill_verify"}
        check(required <= names, "пять инструментов навыков объявлены",
              str(sorted(required - names)))
        handlers = server._handlers()
        check(required <= set(handlers), "у каждого объявленного есть обработчик",
              str(sorted(required - set(handlers))))
        call_result = call("tools/call", {"name": "ragraf_skill_entry",
                                          "arguments": {"uri": alpha["uri"]}})
        blocks = (call_result.get("result") or {}).get("content") or []
        payload = json.loads(blocks[1]["text"]) if len(blocks) > 1 else {}
        check(payload.get("found") is True and
              len((payload.get("result") or {}).get("resources") or []) == 3,
              "ragraf_skill_entry отдаёт манифест", str(payload.get("error")))
        sources = call("tools/call", {"name": "ragraf_skill_sources",
                                      "arguments": {}})
        payload = json.loads(sources["result"]["content"][1]["text"])
        ids = [s["id"] for s in payload.get("result") or []]
        check("corpus" in ids and "probeharness" in ids and "toolonly" in ids,
              "источники перечислены, включая клиента без навыков", str(ids))
        gamma = next((s for s in payload.get("result") or []
                      if s["id"] == "corpus"), {})
        check(any(w.get("skill") == "gamma" for w in gamma.get("warnings") or []),
              "причина непубликуемости навыка названа в источниках",
              str(gamma.get("warnings")))

        print("9. Нет корпуса: пустой листинг, а не падение")
        bare = mcp_server.McpServer(None, agent="probe", agent_kind="internal",
                                    watch=False)
        bare_init = bare.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                 "params": {"protocolVersion": "2025-06-18"}}) or {}
        bare_info = (bare_init.get("result") or {}).get("serverInfo") or {}
        check(int(bare_info.get("skills") or 0) == 0,
              "без корпуса число навыков 0")
        bare_list = bare.handle({"jsonrpc": "2.0", "id": 2, "method": "skills/list",
                                 "params": {}}) or {}
        check((bare_list.get("result") or {}).get("skills") == [],
              "без корпуса листинг пуст", str(bare_list.get("error")))

        server.close()
        print()
        print("=" * 78)
        print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
        print("=" * 78)
        return 0 if FAIL == 0 else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
