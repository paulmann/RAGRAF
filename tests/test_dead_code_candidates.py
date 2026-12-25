"""dead_code: классификация кандидатов по уверенности и компактный ответ.

Карточка dead-code-precision-compact (круг 2 A/B, MD.Viewer.Windows rev-0001):
из 4 кандидатов один верный (PathGuard.IsLocalPath), три ложных —
WindowChrome (Apply зовут 5 файлов), MathNodes (MathLayout.Build принимает
MathNode), Localization.De/Es/Hi/Zh (partial-класс L, вызов из switch T);
каждый ответ 54 226 символов, три вызова — 47,9 % всех ответов RAGRAF.

Проверяется на временном C#-корпусе (векторы и CPG выключены):
  1. файл, на СИМВОЛЫ которого есть входящие рёбра из других файлов, — alive,
     в dead не попадает (WindowChrome → Apply зовут из MainForm);
  2. partial-класс без связей на символы — possibly_dead с причиной;
  3. файл без ссылок — dead;
  4. метод без вызовов (аналог PathGuard.IsLocalPath) остаётся кандидатом;
  5. ответ по умолчанию компактный: счётчики по уверенности + первые
     кандидаты с path:line, ≤ 8 000 символов; назван запрос (query);
  6. full=True (CLI --full) возвращает полные записи и все списки уверенности.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-dc-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests" / "fixtures"))

from probe_corpus import counter, finish, index_project, make_project, run_json  # noqa: E402

FILES = {
    "src/App/Window.cs": (
        "namespace Demo.App;\n"
        "public static class WindowChrome\n"
        "{\n"
        "    public static void Apply(IntPtr h)\n"
        "    {\n"
        "        System.Console.WriteLine(h);\n"
        "    }\n"
        "}\n"
    ),
    "src/App/Main.cs": (
        "namespace Demo.App;\n"
        "public class MainForm\n"
        "{\n"
        "    public void OnShown()\n"
        "    {\n"
        "        WindowChrome.Apply(System.IntPtr.Zero);\n"
        "    }\n"
        "    public static void Main() { new MainForm().OnShown(); }\n"
        "}\n"
    ),
    "src/App/Localization.cs": (
        "namespace Demo.App;\n"
        "public static partial class L\n"
        "{\n"
        "    public static string T(string lang)\n"
        "    {\n"
        "        return lang == \"de\" ? \"de\" : \"en\";\n"
        "    }\n"
        "}\n"
    ),
    "src/App/Localization.De.cs": (
        "namespace Demo.App;\n"
        "public static partial class L\n"
        "{\n"
        "    public static string DeText() { return \"hallo\"; }\n"
        "}\n"
    ),
    "src/App/Orphan.cs": (
        "namespace Demo.App;\n"
        "public class Orphan\n"
        "{\n"
        "    public int Never() { return 42; }\n"
        "}\n"
    ),
    "src/App/Guard.cs": (
        "namespace Demo.App;\n"
        "public static class Guard\n"
        "{\n"
        "    public static bool IsLocalPath(string p) { return true; }\n"
        "}\n"
    ),
}


def main() -> int:
    state, check = counter()
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_dc-"))
    try:
        root = make_project(tmp, FILES)
        cfg_path, outcome = index_project(root, joern=False)
        check(bool(cfg_path), "корпус проиндексирован", str(outcome))
        if not cfg_path:
            return finish(state)
        from ragraf.config import load as load_config
        from ragraf.facade import Facade

        cfg = load_config(cfg_path)
        fc = Facade(cfg, tool="test", telemetry=False, watch=False)
        try:
            data = fc.op_dead_code(limit=50)
            result = data["result"]
            dead_paths = {f["path"] for f in result["files"]}
            check("src/App/Window.cs" not in dead_paths,
                  "Window.cs (Apply зовут из MainForm) не в dead",
                  str(sorted(dead_paths)))
            check("src/App/Window.cs" in {f["path"] for f in result.get("alive") or []},
                  "Window.cs назван alive (связи на символы)",
                  str(result.get("alive")))
            possible = {p["path"]: p for p in result.get("possibly_dead") or []}
            check("src/App/Localization.De.cs" in possible,
                  "partial-класс Localization.De.cs — possibly_dead",
                  str(sorted(possible)))
            check("src/App/Localization.cs" in possible,
                  "partial-класс Localization.cs — possibly_dead",
                  str(sorted(possible)))
            check(all("partial" in str(p.get("reason", "")).lower()
                      for p in possible.values()),
                  "причина possibly_dead называет partial-класс",
                  str([p.get("reason") for p in possible.values()]))
            check("src/App/Orphan.cs" in dead_paths,
                  "Orphan.cs (нет ссылок) — dead", str(sorted(dead_paths)))
            syms = result.get("symbols") or []
            check(any("Guard.cs" in str(s) and "IsLocalPath" in str(s) for s in syms),
                  "метод без вызовов (IsLocalPath) остаётся кандидатом",
                  str(syms))
            check(any("Orphan.cs" in str(s) and "Never" in str(s) for s in syms),
                  "метод Orphan.Never виден кандидатом", str(syms))
            counts = result.get("confidence") or {}
            check(all(k in counts for k in ("dead_files", "possibly_dead_files",
                                            "alive_files", "dead_symbols",
                                            "possibly_dead_symbols")),
                  "счётчики по уверенности в ответе", str(counts))
            check(counts.get("alive_files") == 1 and counts.get("dead_files") >= 1
                  and counts.get("possibly_dead_files") == 2,
                  "счётчики совпадают с классификацией", str(counts))
            query = data.get("query") or {}
            check(query.get("op") == "dead_code" and query.get("mode") == "compact",
                  "ответ называет запрос, которым получен список", str(query))
            size = len(json.dumps(data, ensure_ascii=False))
            check(size <= 8000, "компактный ответ ≤ 8 000 символов", str(size))
            check(result.get("files") and isinstance(result["files"][0], dict)
                  and "checked" not in result["files"][0],
                  "компактный файл — без длинного списка проверок",
                  str(result["files"][:1]))
            full = fc.op_dead_code(limit=50, full=True)
            fres = full["result"]
            check((full.get("query") or {}).get("mode") == "full",
                  "full=True назван в query", str(full.get("query")))
            alive_full = {a["path"]: a for a in fres.get("alive") or []}
            check(alive_full.get("src/App/Window.cs", {}).get("incoming_edges", 0) >= 1,
                  "full: Window.cs alive с числом входящих рёбер",
                  str(alive_full.get("src/App/Window.cs")))
            check("checked" in (fres.get("files") or [{}])[0],
                  "full: полные записи файлов")
            check(all(isinstance(s, dict) for s in fres.get("symbols") or []),
                  "full: символы — словари с полями")
            check(isinstance(fres.get("possibly_dead_symbols"), list),
                  "full: список possibly_dead_symbols есть")
        finally:
            fc.close()
        # CLI --full: полные записи вместо компактного списка.
        payload = run_json(["-p", cfg_path, "query", "dead_code", "--full"])
        result_cli = payload.get("result") or {}
        check(isinstance(result_cli.get("files"), list)
              and result_cli["files"]
              and isinstance(result_cli["files"][0], dict)
              and "checked" in result_cli["files"][0],
              "CLI dead_code --full отдаёт полные записи",
              str(result_cli.get("files"))[:200])
    finally:
        try:
            from ragraf.catalog import Catalog

            catalog = Catalog()
            data = catalog.load()
            for name, raw in list(data.get("entries", {}).items()):
                if "ragraf_dc-" in str(raw.get("root", "")):
                    data["entries"].pop(name, None)
            catalog.save()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)
    return finish(state)


if __name__ == "__main__":
    raise SystemExit(main())
