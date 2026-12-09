"""W3: канон впереди копии, копия помечена и не исчезает.

ЗАМЕР 30.11.2026 (корпус CONBAT): по `bslc` 20 хитов из 20 — копии прогонов
стенда, канона в выдаче нет (826 токенов впустую); `Form1.cs` существовал в 45
копиях, `AssemblyInfo.cs` — в 48. Здесь закрепляются свойства, которые от этого
лечат, и границы, за которыми лечение превратилось бы во вред:

  * копией считается совпадение sha256 (`identical`) либо имя+число строк
    (`near`), но НЕ одно имя: `index.php` в двух модулях — разные файлы;
  * канон выбирается детерминированно: конфиг `canon:` → короткий путь → путь;
  * выдача `search`/`symbol` копию не выбрасывает, а опускает ниже канона и
    помечает `copy_of`;
  * два прогона дают одинаковый порядок.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-w3-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests" / "fixtures"))

from probe_corpus import counter, finish, index_project, make_project  # noqa: E402

# Тело одинаковое у канона и у копии: это и есть «почти-копия» (имя + число строк).
BODY = """namespace Probe {
    public class Widget {
        public int Run(int x) {
            if (x > 0) { return x * 2; }
            return 0;
        }
    }
}
"""


def main() -> int:
    state, check = counter()
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_w3_"))
    try:
        print("=== 1. Правило выбора канона (без индекса) ===")
        from ragraf import canon as canon_mod

        files = [
            ("src/app/Widget.cs", "aaa", 8),
            ("probe-all/decompiled/src/app/Widget.cs", "bbb", 8),
            ("_ab/run/src/app/Widget.cs", "ccc", 8),
            ("src/app/Other.cs", "ddd", 8),
        ]
        notes = canon_mod.build(files, [])
        check("src/app/Widget.cs" not in notes, "канон не помечен копией")
        check(notes.get("probe-all/decompiled/src/app/Widget.cs") is not None,
              "длинная копия помечена", str(list(notes)))
        check(notes["probe-all/decompiled/src/app/Widget.cs"].canon
              == "src/app/Widget.cs", "канон — самый короткий путь",
              notes["probe-all/decompiled/src/app/Widget.cs"].canon)
        check("src/app/Other.cs" not in notes, "другое имя при том же числе строк — не копия")
        again = canon_mod.build(files, [])
        check([n.path for n in again.values()] == [n.path for n in notes.values()],
              "выбор канона воспроизводится (детерминизм)")

        print("\n=== 2. Шаблон canon: из конфига сильнее длины пути ===")
        with_pattern = canon_mod.build(files, ["**/probe-all/**"])
        note = with_pattern.get("src/app/Widget.cs")
        check(note is not None, "при явном каноне копией стал рабочий путь", str(list(with_pattern)))
        if note is not None:
            check(note.canon.startswith("probe-all/"), "канон взят по шаблону конфига", note.canon)

        print("\n=== 3. Байт-идентичная копия важнее «почти» ===")
        exact = canon_mod.build([
            ("a/One.php", "same", 3),
            ("b/One.php", "same", 3),
            ("c/One.php", "diff", 3),
        ], [])
        check(exact["b/One.php"].kind == "identical", "sha совпал — копия identical",
              exact["b/One.php"].kind)
        check(exact["c/One.php"].kind == "near", "имя и строки совпали — копия near",
              exact["c/One.php"].kind)

        print("\n=== 3a. Копия в корне не становится каноном ===")
        # Замер 09.12.2026 на корпусе C#: рядом с деревом проекта лежала
        # побайтово равная копия `Sources/Transposition.cs`, её путь короче —
        # и прежнее правило объявляло её каноном, а рабочий файл копией.
        # Из-за этого десятый вопрос замера промахивался.
        rooted = [(f"Source.15/F{i}.cs", f"s{i}", 8) for i in range(6)]
        rooted.append(("Source.15/Widget.cs", "same", 8))
        rooted.append(("Sources/Widget.cs", "same", 8))
        rooted_notes = canon_mod.build(rooted, [])
        check("Source.15/Widget.cs" not in rooted_notes,
              "канон — файл в дереве проекта, а не в корне", str(list(rooted_notes)))
        check(rooted_notes.get("Sources/Widget.cs") is not None,
              "копия из корня помечена", str(list(rooted_notes)))

        print("\n=== 3b. Артефакт прогона каноном не бывает ===")
        artifact = canon_mod.build([
            ("Sources/Widget.cs", "same", 8),
            ("_work/build/Widget.cs", "same", 8),
        ], [])
        check("Sources/Widget.cs" not in artifact,
              "при двух путях канон — не артефакт", str(list(artifact)))
        check(artifact.get("_work/build/Widget.cs") is not None,
              "артефакт помечен копией", str(list(artifact)))

        print("\n=== 3c. Вид файла: код в артефакте не штрафуется ===")
        from ragraf import pathclass as pathclass_mod

        check(pathclass_mod.penalty("_work/build/Form1.cs")[0] == 1.0,
              "код в каталоге прогона — без штрафа (Q05 замера)")
        check(pathclass_mod.penalty("_work/AGENTS-V2.md")[0] < 1.0,
              "заметка в каталоге прогона — со штрафом")
        check(pathclass_mod.penalty("docs/r21-verify.log")[0] < 0.5,
              "журнал прогона — сильный штраф")
        check(pathclass_mod.penalty("src/app/Widget.cs")[0] == 1.0,
              "исходник в дереве — без штрафа")
        check(pathclass_mod.is_artifact("_work/decompiled/x/Form1.cs"),
              "вложенный каталог артефакта распознан")
        check(pathclass_mod.is_artifact("src/_work/Form1.cs"),
              "каталог артефакта распознан на любой глубине")

        print("\n=== 4. Корпус: выдача поиска помечает копию ===")
        files_map = {
            "src/app/Widget.cs": BODY,
            "probe-all/decompiled/src/app/Widget.cs": BODY,
            "src/app/Helper.cs": BODY.replace("Widget", "Helper"),
        }
        root = make_project(tmp, files_map)
        cfg, outcome = index_project(root)
        check(bool(cfg), "корпус проиндексирован", str(outcome))
        if cfg:
            from ragraf import config as config_mod
            from ragraf.facade import Facade

            facade = Facade(config_mod.load(cfg), tool="probe", telemetry=False, watch=False)
            try:
                notes = facade.canon_notes()
                copy_path = "probe-all/decompiled/src/app/Widget.cs"
                check(copy_path in notes, "копия видна карте канонов", str(list(notes)))
                if copy_path in notes:
                    check(notes[copy_path].canon == "src/app/Widget.cs",
                          "канон копии — рабочий путь", notes[copy_path].canon)
                data = facade.op_symbol("Widget")
                rows = data.get("result") or []
                check(bool(rows), "символ найден", str(data.get("error")))
                marked = [r for r in rows if r.get("copy_of")]
                check(bool(marked), "в выдаче есть помеченная копия", str(rows))
                if marked:
                    check(all(r["copy_of"] == "src/app/Widget.cs" for r in marked),
                          "пометка указывает на канон",
                          str([r.get("copy_of") for r in marked]))
                    check(rows[0].get("path") == "src/app/Widget.cs",
                          "канон стоит первым в выдаче", str(rows[0].get("path")))
                order1 = [r.get("path") for r in rows]
                order2 = [r.get("path") for r in facade.op_symbol("Widget").get("result") or []]
                check(order1 == order2, "порядок выдачи воспроизводится")
            finally:
                facade.close()
    finally:
        try:
            from ragraf.catalog import Catalog

            catalog = Catalog()
            data = catalog.load()
            for name, raw in list(data.get("entries", {}).items()):
                if "ragraf_w3_" in str(raw.get("root", "")):
                    data["entries"].pop(name, None)
            catalog.save()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)
    return finish(state)


if __name__ == "__main__":
    raise SystemExit(main())
