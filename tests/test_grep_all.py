"""W6: исчерпывающий перебор `grep` совпадает с обходом файлов.

ЗАМЕР 30.11.2026: нужны были ВСЕ вызовы `WRITE_COMMAND` по семи деревьям.
`search` отдаёт топ выдачи и на этот вопрос не отвечает, поэтому снаружи был
написан `survey.py`, а 42 адреса из его итога в индексе не нашлись вовсе.

Свойства, которые здесь держатся:
  * множество адресов `путь:строка` из `grep` равно множеству из обхода файлов
    тем же регулярным выражением (сравниваются МНОЖЕСТВА, не порядок);
  * порядок выдачи детерминирован (путь, затем строка);
  * предел объявляется словами «обрезано на N», а не молчаливой потерей;
  * пустой результат — это найденное «нет», а не ошибка.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-w6-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests" / "fixtures"))

from probe_corpus import counter, finish, index_project, make_project  # noqa: E402

FILES = {
    "src/transport.py": (
        "def write_command(cmd):\n"
        "    WRITE_COMMAND(cmd + 10)\n"
        "    return cmd\n"
        "\n"
        "def other():\n"
        "    WRITE_COMMAND(100)\n"
        "    return 0\n"
    ),
    "src/device.py": (
        "def start():\n"
        "    WRITE_COMMAND(1)\n"
        "    return WRITE_COMMAND\n"
    ),
    "src/notes.py": "def nothing():\n    return 'WRITE_COMMAND только в тексте'\n",
}
PATTERN = r"WRITE_COMMAND\("


def expected_lines(root: Path) -> set[tuple[str, int]]:
    """Обход файлов тем же выражением — эталон для сравнения множеств."""
    rx = re.compile(PATTERN)
    out: set[tuple[str, int]] = set()
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if rx.search(line):
                out.add((rel, number))
    return out


def main() -> int:
    state, check = counter()
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_w6_"))
    try:
        root = make_project(tmp, FILES)
        cfg, outcome = index_project(root)
        check(bool(cfg), "корпус проиндексирован", str(outcome))
        if not cfg:
            return finish(state)
        from ragraf import config as config_mod
        from ragraf.facade import Facade

        facade = Facade(config_mod.load(cfg), tool="probe", telemetry=False, watch=False)
        try:
            print("=== 1. Множество совпадений = обход файлов ===")
            data = facade.op_grep(PATTERN, all_hits=True)
            got = {(item["path"], int(item["line"])) for item in data.get("result") or []}
            want = expected_lines(root)
            check(got == want, "множества совпали",
                  f"лишние: {sorted(got - want)}; пропущены: {sorted(want - got)}")
            check(len(got) == 3, "найдено ровно 3 совпадения (в тексте без скобки — нет)",
                  str(sorted(got)))

            print("\n=== 2. Порядок детерминирован ===")
            order1 = [(i["path"], i["line"]) for i in data.get("result") or []]
            order2 = [(i["path"], i["line"]) for i in facade.op_grep(PATTERN).get("result") or []]
            check(order1 == sorted(order1), "порядок по (путь, строка)", str(order1))
            check(order1 == order2, "два прогона дают один порядок")

            print("\n=== 3. Предел объявляется ===")
            limited = facade.op_grep(PATTERN, all_hits=False, limit=2)
            check(len(limited.get("result") or []) == 2, "предел соблюдён",
                  str(len(limited.get("result") or [])))
            limits = " ".join(limited.get("limits") or [])
            check("обрезано на" in limits, "обрезка названа словами", limits[:200])

            print("\n=== 4. Фильтр пути и пустой результат ===")
            one_file = facade.op_grep(PATTERN, path="src/device.py", all_hits=True)
            paths = {i["path"] for i in one_file.get("result") or []}
            check(paths == {"src/device.py"}, "фильтр пути работает", str(paths))
            none = facade.op_grep("НЕТ_ТАКОЙ_СТРОКИ", all_hits=True)
            check((none.get("result") or []) == [], "пустой результат — пустой список")
            check(none.get("found") is False, "`found` = false")
            check(none.get("error") is None, "ошибки нет: это найденное «нет»",
                  str(none.get("error")))
        finally:
            facade.close()
    finally:
        try:
            from ragraf.catalog import Catalog

            catalog = Catalog()
            data = catalog.load()
            for name, raw in list(data.get("entries", {}).items()):
                if "ragraf_w6_" in str(raw.get("root", "")):
                    data["entries"].pop(name, None)
            catalog.save()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)
    return finish(state)


if __name__ == "__main__":
    raise SystemExit(main())
