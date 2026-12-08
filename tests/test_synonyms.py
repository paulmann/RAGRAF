"""W4: русская формулировка находит идентификатор, а выключенная семантика названа.

ЗАМЕР 30.11.2026 (корпус CONBAT): «политика разряда» приносила документы вместо
класса `DischargePolicy`, «версия прошивки» — вместо `VER_label`. Лексический
канал ищет ТЕ ЖЕ слова, что в запросе, а идентификатор записан латиницей и
слитно. Векторов в том прогоне не было (`vectors_indexed=0`), и ответ об этом
молчал.

Свойства, которые здесь держатся:
  * словарь понятий корпуса (`synonyms.yaml`) ДОБАВЛЯЕТ слова к запросу и
    называет сработавшие понятия (`synonyms_applied`);
  * без словаря поиск работает как раньше (ничего не подменяется);
  * выключенная семантика называется в ответе строкой «семантика выключена:
    <причина>», а не угадывается по пустым полям.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-w4-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests" / "fixtures"))

from probe_corpus import counter, finish, index_project, make_project  # noqa: E402

# Класс назван латиницей и слитно — ровно тот случай, где русская формулировка
# не совпадает ни с одним словом кода.
FILES = {
    "src/discharge.py": (
        "class DischargePolicy:\n"
        "    \"\"\"Правило разряда аккумулятора.\"\"\"\n"
        "\n"
        "    def apply(self, level):\n"
        "        return level\n"
    ),
    "src/firmware.py": (
        "VER_label = 'firmware 1.0'\n"
        "\n"
        "\n"
        "def version_text():\n"
        "    return VER_label\n"
    ),
    "src/unrelated.py": (
        "def unrelated_helper(x):\n"
        "    return x\n"
    ),
}

SYNONYMS = """# Словарь понятий корпуса: русская формулировка → идентификатор.
terms:
  - match: ["политика разряда", "разряд аккумулятора"]
    add: ["DischargePolicy", "discharge"]
  - match: ["версия прошивки"]
    add: ["VER_label", "firmware"]
"""


def main() -> int:
    state, check = counter()
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_w4_"))
    try:
        root = make_project(tmp, FILES)
        (root / "synonyms.yaml").write_text(SYNONYMS, encoding="utf-8", newline="\n")
        cfg, outcome = index_project(root)
        check(bool(cfg), "корпус проиндексирован", str(outcome))
        if not cfg:
            return finish(state)
        from ragraf import config as config_mod
        from ragraf import synonyms as synonyms_mod
        from ragraf.facade import Facade

        print("=== 1. Словарь читается и раскрывает понятие ===")
        concepts = synonyms_mod.load(root)
        check(not concepts.error, "словарь прочитан без ошибки", concepts.error)
        addition, hits = concepts.expand("какая политика разряда у батареи")
        check("DischargePolicy" in addition, "понятие дало идентификатор", addition)
        check(bool(hits), "сработавшее понятие названо", str(hits))
        empty, empty_hits = concepts.expand("совсем другой вопрос")
        check(empty == "" and not empty_hits, "без совпадения добавки нет")

        facade = Facade(config_mod.load(cfg), tool="probe", telemetry=False, watch=False)
        try:
            print("\n=== 2. Поиск по русской формулировке находит идентификатор ===")
            data = facade.op_search("политика разряда", limit=5)
            paths = [item.get("path") for item in data.get("result") or []]
            check("src/discharge.py" in paths, "класс найден в топ-5", str(paths))
            check(bool(data.get("synonyms_applied")),
                  "ответ называет сработавшие понятия",
                  str(data.get("synonyms_applied")))

            second = facade.op_search("версия прошивки", limit=5)
            paths2 = [item.get("path") for item in second.get("result") or []]
            check("src/firmware.py" in paths2, "вторая формулировка тоже нашлась",
                  str(paths2))

            print("\n=== 3. Семантика: включена или названа причиной ===")
            limits = " ".join(data.get("limits") or [])
            if data.get("vector_used"):
                check(True, "векторный канал участвует в поиске")
            else:
                check("семантика выключена" in limits,
                      "выключенная семантика названа строкой с причиной", limits[:300])

            print("\n=== 4. Без словаря поведение прежнее ===")
            renamed = root / "synonyms.yaml"
            renamed.rename(root / "synonyms.yaml.off")
            try:
                plain = facade.op_search("политика разряда", limit=5)
                check(not plain.get("synonyms_applied"),
                      "без словаря понятий не применяется",
                      str(plain.get("synonyms_applied")))
            finally:
                (root / "synonyms.yaml.off").rename(renamed)
        finally:
            facade.close()
    finally:
        try:
            from ragraf.catalog import Catalog

            catalog = Catalog()
            data = catalog.load()
            for name, raw in list(data.get("entries", {}).items()):
                if "ragraf_w4_" in str(raw.get("root", "")):
                    data["entries"].pop(name, None)
            catalog.save()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)
    return finish(state)


if __name__ == "__main__":
    raise SystemExit(main())
