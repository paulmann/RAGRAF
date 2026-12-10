# -*- coding: utf-8 -*-
"""Вики RAGRAF: числа поверхности и состав операций приведены к измеренному.

Что правится (каждое — отдельное утверждение страницы):
1. `01-Problem-Statement.md` — «contract of 38 operations» → 54;
2. `03-Architecture.md` — две подписи «38 operations» → 54;
3. `06-MCP-Integration.md` — «The 40 tools» → 61, ответ `tools/list` → 61,
   плюс абзац с ТОЧНЫМ соответствием «инструмент ↔ операция» (48 из 61);
4. `Home.md` — две подписи «38 operations» / «40 tools» → 54 / 61;
5. `04-Operations-Reference.md` — шапка (54 / 61 / 50) и раздел «остальные
   операции» с однострочными назначениями из докстрок самого кода: страница
   описывает подробно 22 операции и не должна заявлять, что описывает все;
6. `ROADMAP.md` — страница вики заменяется текущим `community/ROADMAP.md`
   (она была старой копией и не содержала R-VIS-6/7 этапа И18).

Числа не выписаны в тексте скрипта, а ИЗМЕРЯЮТСЯ по коду: иначе скрипт сам
стал бы ещё одним местом, которое расходится с фактом.

Запуск: python patch_wiki_i19.py [--dry]   (WIKI_ROOT, PRODUCT_SRC)
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

WIKI = Path(os.environ.get("WIKI_ROOT", str(Path(os.environ.get("TEMP", ".")) / "ragraf-wiki")))
REPO = Path(os.environ.get("PRODUCT_REPO", r"C:\AutoClaw\RAGRAF"))
SRC = Path(os.environ.get("PRODUCT_SRC", str(REPO / "src")))

sys.path.insert(0, str(SRC))
from ragraf import mcp_server  # noqa: E402
from ragraf.facade import Facade  # noqa: E402
from ragraf.cli import OPS  # noqa: E402

TOOLS = [t["name"] if isinstance(t, dict) else t for t in mcp_server.TOOLS]
OPS_ALL = sorted(n[3:] for n in dir(Facade) if n.startswith("op_"))
TOOL_OPS = {t[len("ragraf_"):] if t.startswith("ragraf_") else t for t in TOOLS}
TOOLS_WITHOUT_OP = sorted(TOOL_OPS - set(OPS_ALL))
OPS_WITHOUT_TOOL = sorted(set(OPS_ALL) - TOOL_OPS)
SHARED = sorted(set(TOOLS) & {f"ragraf_{op}" for op in OPS_ALL})


def one_line(op: str) -> str:
    """Первая содержательная строка докстроки операции, без нумерации из кода."""
    doc = getattr(Facade, f"op_{op}").__doc__ or ""
    for line in doc.strip().splitlines():
        line = line.strip().rstrip(".")
        if not line or line.startswith((":param", ":return")):
            continue
        line = re.sub(r"^(?:\d+[a-z]?\.|[A-Z]\d+-\d+\.?|§\S+|\(\d+\))\s*", "", line)
        return line.replace("|", "\\|")[:150]
    return "(без описания в коде)"


def rewrite(path: Path, pairs: list[tuple[str, str]], dry: bool) -> bool:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        if text.count(old) != 1:
            print(f"  ОТКАЗ {path.name}: анкор {text.count(old)} раз: {old[:70]!r}")
            return False
    for old, new in pairs:
        text = text.replace(old, new)
    if dry:
        print(f"  [dry] {path.name}: правок {len(pairs)}")
    else:
        path.write_bytes(text.encode("utf-8"))
        print(f"  {path.name}: правок {len(pairs)}")
    return True


def main() -> int:
    dry = "--dry" in sys.argv
    ok = True

    print(f"измерено: операций {len(OPS_ALL)}, инструментов MCP {len(TOOLS)}, "
          f"CLI query-операций {len(OPS)}; инструментов без своей операции "
          f"{len(TOOLS_WITHOUT_OP)}, операций без инструмента {len(OPS_WITHOUT_TOOL)}")

    ok &= rewrite(WIKI / "01-Problem-Statement.md", [(
        "contract** of 38 operations",
        f"contract** of {len(OPS_ALL)} operations",
    )], dry)

    ok &= rewrite(WIKI / "03-Architecture.md", [
        ('E["38 operations<br/>+ envelope"]', f'E["{len(OPS_ALL)} operations<br/>+ envelope"]'),
        ("| L4 facade | 38 operations + envelope + drift gate |",
         f"| L4 facade | {len(OPS_ALL)} operations + envelope + drift gate |"),
    ], dry)

    mapping = (
        f"\n**Measured mapping (2026-10-26):** {len(TOOLS)} tools, {len(OPS_ALL)} facade operations. "
        f"{len(SHARED)} tools are their operation one-for-one; {len(TOOLS_WITHOUT_OP)} tools stand on their own "
        f"(`{'`, `'.join(TOOLS_WITHOUT_OP)}`); {len(OPS_WITHOUT_TOOL)} operations have no tool of their own "
        f"(`{'`, `'.join('ragraf_' + op for op in OPS_WITHOUT_TOOL)}`). Paid-level tools appear only at the "
        f"licence level that opens them (see the EULA in the repository).\n"
    )
    ok &= rewrite(WIKI / "06-MCP-Integration.md", [
        ("## 2. The 40 tools", f"## 2. The {len(TOOLS)} tools"),
        ("Expect: `serverInfo` in response 1; 40 tools in response 2.",
         f"Expect: `serverInfo` in response 1; {len(TOOLS)} tools in response 2."),
        ("All tools are the facade operations (same names, same envelope), prefixed `ragraf_`:",
         "Most tools are the facade operations (same names, same envelope), prefixed `ragraf_`;"
         + mapping),
    ], dry)

    ok &= rewrite(WIKI / "Home.md", [
        ("all 38 operations + the answer envelope",
         f"all {len(OPS_ALL)} operations + the answer envelope"),
        ("the core: facade (38 ops), MCP server (40 tools), CLI,",
         f"the core: facade ({len(OPS_ALL)} ops), MCP server ({len(TOOLS)} tools), CLI,"),
    ], dry)

    # --- 04: шапка и раздел «остальные операции» ---------------------------
    page = WIKI / "04-Operations-Reference.md"
    text = page.read_text(encoding="utf-8")
    documented = set(re.findall(r"^### `([a-z_0-9]+)`", text, re.M))
    documented_ops = [op for op in OPS_ALL if op in documented]
    rest = [op for op in OPS_ALL if op not in documented]
    print(f"  подробно описано операций: {len(documented_ops)}, остальных: {len(rest)}")

    old_head = (
        "*All 38 facade operations, the answer envelope, and how to read it. Surface mapping, "
        "re-measured 2026-10-16: **38** facade `op_*` · **40** MCP tools (`ragraf_*`) · **39** CLI "
        "`query` ops (`OPS` in `cli.py`). Five tools have no facade operation of their own "
        "(`context`, `ensure`, `task`, `usage`, `use_project`); three facade operations are not "
        "exposed as tools (`calibrate`, `gate`, `task_set`).*"
    )
    new_head = (
        f"*The answer envelope and how to read it, plus the operations described below in detail "
        f"({len(documented_ops)} of {len(OPS_ALL)}). Surface mapping, re-measured 2026-10-26: "
        f"**{len(OPS_ALL)}** facade `op_*` · **{len(TOOLS)}** MCP tools (`ragraf_*`) · "
        f"**{len(OPS)}** CLI `query` ops (`OPS` in `cli.py`). {len(TOOLS_WITHOUT_OP)} tools have no "
        f"facade operation of their own (`{'`, `'.join(TOOLS_WITHOUT_OP)}`); {len(OPS_WITHOUT_TOOL)} "
        f"operations are not exposed as tools (`{'`, `'.join(OPS_WITHOUT_TOOL)}`). The operations not "
        f"described section by section are listed in the table at the end — the page does not claim "
        f"coverage it does not have.*"
    )

    table = ["", "---", "", f"## Operations not described above ({len(rest)})", "",
             "One line each, quoted from the operation's own docstring — hence Russian, exactly as in the "
             "code. Parameters and reading rules are the same as for the operations above (same envelope, "
             "same `found`/`limits` discipline).", "",
             "| operation | what it answers |", "|---|---|"]
    for op in rest:
        table.append(f"| `{op}` | {one_line(op)} |")
    block = "\n".join(table) + "\n"

    if old_head not in text:
        print("  ОТКАЗ 04-Operations-Reference.md: шапка не совпала")
        ok = False
    else:
        new_text = text.replace(old_head, new_head)
        if "## Operations not described above" not in new_text:
            new_text = new_text.rstrip("\n") + "\n" + block
        if dry:
            print(f"  [dry] 04-Operations-Reference.md: шапка + таблица на {len(rest)} операций")
        else:
            page.write_bytes(new_text.encode("utf-8"))
            print(f"  04-Operations-Reference.md: шапка + таблица на {len(rest)} операций")

    # --- ROADMAP: страница вики = текущий community/ROADMAP.md -------------
    source = REPO / "community/ROADMAP.md"
    target = WIKI / "ROADMAP.md"
    if source.read_bytes() != target.read_bytes():
        if dry:
            print("  [dry] ROADMAP.md: заменяется текущим community/ROADMAP.md")
        else:
            target.write_bytes(source.read_bytes())
            print("  ROADMAP.md: заменён текущим community/ROADMAP.md")
    else:
        print("  ROADMAP.md: уже совпадает")

    print("ИТОГ:", "ок" if ok else "есть отказы")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
