"""symbol: точное совпадение первым и компактный список при многих попаданиях.

Карточка symbol-exact-first-multi-hit (круг 2 A/B): `symbol Cli` на
MD.Viewer.Windows rev-0001 вернул 50 попаданий и 50 фактов (34 916 символов
result, 36 204 measure — 10,3 % всех ответов RAGRAF и 80 % ответа Q08); нужен
прежде всего сам класс Cli, остальные 49 — совпадения по вхождению в fqn.

Проверяется на временном C#-корпусе (векторы и CPG выключены):
  1. точное имя типа первым и полностью; остальные — строкой
     `name — kind — path:line`, всего ≤ 4 000 символов на 13+ попаданиях;
  2. `full=True` возвращает полные записи всех попаданий;
  3. неоднозначное имя без точного символа: сказано, что совпадение неточное,
     первый элемент — ближайший (полный), остальные — компактно;
  4. малое число попаданий (точный метод) — прежний вид: список словарей;
  5. `limit` режет выдачу, итог «ещё M» назван.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-sym-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests" / "fixtures"))

from probe_corpus import counter, finish, index_project, make_project  # noqa: E402

OPTIONS = "\n".join(
    f"public class CliOptions{i}\n{{\n    public int Value{i}() {{ return {i}; }}\n}}\n"
    for i in range(1, 15)
)
FILES = {
    "src/App/Cli.cs": (
        "namespace Demo.App;\n"
        "public sealed class Cli\n"
        "{\n"
        "    public void Run() { }\n"
        "}\n"
    ),
    "src/App/CliOptions.cs": "namespace Demo.App;\n" + OPTIONS,
    "src/App/Misc.cs": (
        "namespace Demo.App;\n"
        "public class Misc\n"
        "{\n"
        "    public void Helper() { }\n"
        "}\n"
    ),
    "src/App/Other.cs": (
        "namespace Demo.App;\n"
        "public class Other\n"
        "{\n"
        "    public void RunOther() { }\n"
        "}\n"
    ),
}


def main() -> int:
    state, check = counter()
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_sym-"))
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
            data = fc.op_symbol("Cli", limit=50)
            res = data.get("result") or []
            match = data.get("match") or {}
            check(data.get("found") is True, "символ Cli найден")
            check(res and isinstance(res[0], dict) and res[0].get("name") == "Cli"
                  and res[0].get("kind") == "class",
                  "точный класс Cli первым и полностью", str(res[:1])[:200])
            check(match.get("kind") == "exact_type" and match.get("inexact") is False,
                  "вид совпадения — точное имя типа", str(match))
            compact = [x for x in res if isinstance(x, str) and " — " in x]
            check(len(compact) >= 10,
                  "остальные совпадения — строки name — kind — path:line",
                  f"{len(compact)}: {compact[:2]}")
            check(all(":" in c for c in compact),
                  "в строке есть path:line", str(compact[:3]))
            check(any("CliOptions1" in c for c in compact),
                  "совпадения по вхождению видны списком", str(compact[:4]))
            size = len(json.dumps(data, ensure_ascii=False))
            check(size <= 4000, "ответ по умолчанию ≤ 4 000 символов", str(size))
            check("--full" in " ".join(data.get("limits") or []),
                  "ограничение называет --full", str(data.get("limits")))
            more = int(match.get("more") or 0)
            if more:
                check(res[-1] == f"ещё {more}", "итог «ещё M» в конце списка",
                      str(res[-1]))

            full = fc.op_symbol("Cli", limit=50, full=True)
            fres = full.get("result") or []
            check(fres and all(isinstance(x, dict) for x in fres),
                  "full=True: все попадания — полные словари",
                  str([type(x).__name__ for x in fres[:3]]))
            check(fres[0].get("name") == "Cli" and
                  any(x.get("name") == "CliOptions7" for x in fres),
                  "full=True: точный Cli первым, CliOptions* в списке")

            lim = fc.op_symbol("Cli", limit=5)
            lres = lim.get("result") or []
            lmatch = lim.get("match") or {}
            lim_text = " ".join(lim.get("limits") or [])
            check(len(lres) <= 6 and lmatch.get("more", 0) > 0
                  and f"ещё {lmatch.get('more')}" in lim_text,
                  "limit режет выдачу и называет «ещё M»",
                  f"{len(lres)} / {lmatch} / {lim_text}")

            inexact = fc.op_symbol("Options", limit=50)
            ires = inexact.get("result") or []
            imatch = inexact.get("match") or {}
            check(imatch.get("inexact") is True
                  and "неточное" in str(inexact.get("note") or ""),
                  "без точного символа сказано: совпадение неточное",
                  str(inexact.get("note")))
            check(imatch.get("kind") == "substring"
                  and ires and isinstance(ires[0], dict),
                  "первый при неточном совпадении — ближайший (полный)",
                  str(ires[:1])[:160])
            check(any(isinstance(x, str) and "CliOptions" in x for x in ires),
                  "остальные Options — компактным списком",
                  str(ires[1:3]))

            small = fc.op_symbol("Helper", limit=20)
            sres = small.get("result") or []
            smatch = small.get("match") or {}
            check(bool(sres) and all(isinstance(x, dict) for x in sres)
                  and smatch.get("kind") == "exact_name"
                  and smatch.get("inexact") is False,
                  "малое точное попадание — прежний вид (словари)",
                  f"{smatch} {sres[:1]}")
        finally:
            fc.close()
    finally:
        try:
            from ragraf.catalog import Catalog

            catalog = Catalog()
            data = catalog.load()
            for name, raw in list(data.get("entries", {}).items()):
                if "ragraf_sym-" in str(raw.get("root", "")):
                    data["entries"].pop(name, None)
            catalog.save()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)
    return finish(state)


if __name__ == "__main__":
    raise SystemExit(main())
