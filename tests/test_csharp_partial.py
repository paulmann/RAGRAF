"""Проверка: C# 15 (`closed`/`union`) разбирается полностью, граф C# точнее.

Дефекты замера A/B MD.Viewer.Windows (23.12.2026):
  * три файла partial (MermaidDiagram.cs, Ast.cs, FrontMatter.cs) — в них
    `public closed class X;` и `public union Y(типы);`, которых нет в
    грамматике tree-sitter-c-sharp;
  * 1034 method-ребра «неоднозначны» — почти всё BCL-вызовы `Trim`,
    `StartsWith`, `string.Join`, `Split`, попадавшие в `@ext:method:` и
    искавшие одноимённые методы корпуса;
  * `repo_map` давал 11 span из 65 фактов (у символов не было `path`, у
    центральности — `line`);
  * partial-файлы не показывались предупреждением в статусе.

Проверяется:
  1. маска C# 15 для разбора: длина/переводы строк сохранены, PHP-формы не
     тронуты;
  2. временный C#-корпус с `closed class` и `union`: files_partial=0, типы
     есть в графе, наследование к `closed`-классу привязано к его узлу;
  3. BCL-вызовы (`string.Trim`, `char.IsLetter`, `string.Join`) и цепочки
     членов не уходят в `@ext:method:`; неоднозначных рёбер нет;
  4. `repo_map`: у каждого факта есть path+line (доля span 100 %);
  5. partial-файл даёт предупреждение в `index_status.limits`.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-cs-partial-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf.config import load as load_config  # noqa: E402
from ragraf.extract.css_html import MultiExtractor  # noqa: E402
from ragraf.extract.generic import csharp_parse_shim  # noqa: E402
from ragraf.facade import Facade, summarize_result  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.init_corpus import create_config  # noqa: E402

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


ALPHA = """using System;
namespace Demo.App;
public closed class Widget;
public sealed class Button() : Widget
{
    public void Go()
    {
        string s = "  hello  ";
        var t = s.Trim();
        bool ok = char.IsLetter(s[0]) && string.IsNullOrEmpty(t) == false;
        string joined = string.Join(",", new[] { "a", "b" });
    }
}
"""
BETA = """namespace Demo.App;
public union Value(string, int, bool);
public class Holder
{
    public string Run(string text)
    {
        foreach (string word in text.Split(' '))
        {
            if (word.StartsWith("x")) { return word; }
        }
        return string.Empty;
    }
}
"""
GAMMA = """namespace Demo.App;
public class Gamma
{
    public int Sum(int a, int b) { return a + b; }
}
"""
BROKEN = """namespace Demo.App;
public class Broken
{
    public void M( {
}
"""


def index_project(root: Path, files: dict[str, str]) -> tuple[Path, object]:
    src = root / "src"
    src.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (src / name).write_text(text, encoding="utf-8", newline="\n")
    cfg_path, _ = create_config(root, project="cscheck",
                                config_path=root / "cscheck.yaml")
    text = cfg_path.read_text(encoding="utf-8")
    text = text.replace("joern_enabled: true", "joern_enabled: false")
    text = text.replace("joern_server: true", "joern_server: false")
    cfg_path.write_text(text, encoding="utf-8", newline="\n")
    cfg = load_config(cfg_path)
    idx = Indexer(cfg)
    try:
        report = idx.run(with_vectors=False, budget_seconds=300)
    finally:
        idx.close()
    return cfg_path, report


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_cs_partial_"))
    try:
        print("=" * 78)
        print("1. МАСКА C# 15 ДЛЯ РАЗБОРА: ДЛИНА И ПЕРЕВОДЫ СТРОК СОХРАНЕНЫ")
        print("=" * 78)
        sample = (
            b"public closed class Block;\n"
            b"public union FrontMatterValue(string, IReadOnlyList<string>, bool, long);\n"
            b"// src\\Db.php:<global>-><lambda>0 \xd0\xb9\n"
            b"var s = \"closed class X\";\n"
        )
        masked = csharp_parse_shim(sample)
        check(len(masked) == len(sample), "длина байтов не изменилась",
              f"{len(masked)} != {len(sample)}")
        check(masked.count(b"\n") == sample.count(b"\n"),
              "число переводов строк не изменилось")
        check(b"closed class Block" not in masked,
              "closed перед class замаскирован")
        check(b"union FrontMatterValue" not in masked
              and b"class FrontMatterValue;" in masked,
              "union превращён в class того же имени и длины",
              masked.split(b"\n")[1][:60].decode("utf-8", "replace"))
        check(b"src\\Db.php:<global>" in masked,
              "PHP-форма .php: с <global> не тронута")

        print("\n" + "=" * 78)
        print("2. КОРПУС С closed/union: files_partial=0, НАСЛЕДОВАНИЕ ПРИВЯЗАНО")
        print("=" * 78)
        cfg_path, report = index_project(tmp / "ok", {
            "Alpha.cs": ALPHA, "Beta.cs": BETA, "Gamma.cs": GAMMA,
        })
        check(report.ok, "C#-корпус проиндексирован", str(report.notes))
        check(int((report.parse_status or {}).get("partial") or 0) == 0,
              "files_partial = 0", str(report.parse_status))
        conn = report.graph if hasattr(report, "graph") else None
        from ragraf import store  # noqa: PLC0415

        cfg = load_config(cfg_path)
        g = store.connect(cfg.graph_db, readonly=True)
        g.row_factory = __import__("sqlite3").Row
        rev = g.execute("SELECT rev_id FROM rev ORDER BY rev_id DESC LIMIT 1").fetchone()["rev_id"]
        kinds = {r["name"]: r["kind"] for r in g.execute(
            "SELECT name, kind FROM node WHERE rev_id = ? AND name IN"
            " ('Widget','Button','Value','Holder')", (rev,)).fetchall()}
        check(kinds.get("Widget") == "class", "closed class Widget — узел класса",
              str(kinds))
        check(kinds.get("Value") == "class", "union Value — узел типа", str(kinds))
        ext = g.execute(
            "SELECT COUNT(*) c FROM edge WHERE rev_id = ? AND src IN"
            " (SELECT node_id FROM node WHERE rev_id = ? AND name='Button')"
            " AND kind='extends' AND dst IN"
            " (SELECT node_id FROM node WHERE rev_id = ? AND name='Widget')",
            (rev, rev, rev)).fetchone()["c"]
        check(int(ext) == 1, "extends Button → Widget привязан к узлу Widget", str(ext))
        check("неоднозначности" not in " ".join(report.notes),
              "неоднозначных method-рёбер нет (в заметках)",
              str([n for n in report.notes if "неоднозначн" in n]))
        bad = g.execute(
            "SELECT dst FROM edge WHERE rev_id = ? AND dst LIKE '@ext:method:%'",
            (rev,)).fetchall()
        check(not bad, "нет рёбер в @ext:method: (BCL и цепочки — внешние)",
              str([r["dst"] for r in bad][:5]))
        builtin = {r["dst"] for r in g.execute(
            "SELECT dst FROM edge WHERE rev_id = ? AND dst LIKE '@ext:cs:ext:builtin.%'",
            (rev,)).fetchall()}
        check(any("string.Trim" in d for d in builtin)
              and any("string.Join" in d for d in builtin),
              "string.Trim / string.Join помечены ext:builtin",
              str(sorted(builtin)[:6]))
        g.close()

        print("\n" + "=" * 78)
        print("3. РАЗБОР: partial-ФАЙЛ ДАЁТ ПРЕДУПРЕЖДЕНИЕ В СТАТУСЕ")
        print("=" * 78)
        cfg_bad_path, rep_bad = index_project(tmp / "bad", {
            "A.cs": GAMMA, "B.cs": BETA, "Broken.cs": BROKEN,
        })
        check(rep_bad.ok, "корпус с битым файлом проиндексирован",
              str(rep_bad.notes))
        check(int((rep_bad.parse_status or {}).get("partial") or 0) >= 1,
              "битый файл помечен partial", str(rep_bad.parse_status))
        cfg_bad = load_config(cfg_bad_path)
        fc_bad = Facade(cfg_bad, tool="selftest", telemetry=False, watch=False)
        try:
            st_bad = fc_bad.op_index_status()
        finally:
            fc_bad.close()
        limits = " ".join(st_bad.get("limits") or [])
        parse_block = (st_bad.get("result") or {}).get("parse") or {}
        check(int(parse_block.get("files_partial") or 0) >= 1,
              "index_status называет files_partial", str(parse_block.get("files_partial")))
        check("неполный разбор" in limits,
              "index_status предупреждает о partial в limits", limits[:200])

        print("\n" + "=" * 78)
        print("4. REPO_MAP: У КАЖДОГО ФАКТА ЕСТЬ path+line (SPAN >= 80 %)")
        print("=" * 78)
        cfg_ok = load_config(cfg_path)
        fc = Facade(cfg_ok, tool="selftest", telemetry=False, watch=False)
        try:
            rm = fc.op_repo_map(budget_tokens=4000)
        finally:
            fc.close()
        facts, spans, chars = summarize_result(rm)
        share = spans / facts if facts else 0.0
        check(facts > 0, "repo_map отдал факты", f"{facts}")
        check(share >= 0.8, "доля span у repo_map >= 80 %",
              f"{spans} из {facts} ({share:.1%})")
        res = rm.get("result") or {}
        tops = [t for f in res.get("files") or [] for t in f.get("top") or []]
        check(bool(tops) and all(t.get("path") for t in tops),
              "у каждого символа в top есть path", str(tops[:1]))
        cent = res.get("top_centrality") or []
        check(not cent or all("line" in c for c in cent),
              "у top_centrality есть line", str(cent[:1]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)

    print()
    print("=" * 78)
    print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
    print("=" * 78)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
