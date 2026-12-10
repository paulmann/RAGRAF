"""Актуализация документов изданий и свойство против их дрейфа.

Измерено 26.10.2026 (сверка с `src/ragraf/edition_baseline.json` и файлами):
  * `EDITIONS-PRO.md` держал `shared-index` в статусе `declared` («ничего в
    сборке»), тогда как в базовой линии он `shipped`, а модуль
    `src/ragraf/shared_index.py` и операции `shared_index_*` есть;
  * итог называл «10 возможностей» enterprise и «шесть» pro — фактически 11 и 7;
  * раздел 5 называл 73 и 83 свойства тестов — фактически 95 и 154;
  * `pro/PRO-DELIVERY.md` дублировал строку `shared-index` и говорил «шесть».

Чинится не только текст: в `tests/test_editions.py` добавляется свойство, которое
сверяет статусы и числа в этих документах с объявлением. Дефект без проверки
возвращается.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
EDITIONS_PRO = ROOT / "docs/03_implementation/EDITIONS-PRO.md"
PRO_DELIVERY = ROOT / "pro/PRO-DELIVERY.md"
TEST = ROOT / "tests/test_editions.py"

EDITIONS_EDITS = [
    (
        "| `shared-index` | pro | `declared` | ничего в сборке | контракт обмена ревизией "
        "между установками: что публикуется, как проверяется получатель, где лежит общая "
        "ревизия; своего канала между установками нет |",
        "| `shared-index` | pro | `shipped` | `src/ragraf/shared_index.py`: чтение индекса "
        "команды по сети — `serve` отдаёт операции чтения по допуску, `query` возвращает тот "
        "же конверт, что локальный фасад, с честной свежестью; запись по сети не публикуется "
        "(граница этапа); операции `shared_index_status`, `shared_index_publish`, "
        "`shared_index_query`; проверка `tests/test_shared_index.py` (69 свойств) | — |",
    ),
    (
        "Итог по изданиям: у **enterprise** действуют **10 возможностей** (пять базовых\n"
        "Community + `quality-loop` + четыре enterprise), в `missing` — четыре\n"
        "запланированные pro. У **pro** действуют шесть (пять базовых + `quality-loop`),\n"
        "в `missing` — три запланированные pro и четыре enterprise.",
        "Итог по изданиям: у **enterprise** действуют **11 возможностей** (пять базовых\n"
        "Community + `quality-loop` + `shared-index` + четыре enterprise), в `missing` — три\n"
        "запланированные pro (`secret-broker`, `connectors`, `fleet`). У **pro** действуют\n"
        "**7** (пять базовых + `quality-loop` + `shared-index`), в `missing` — те же три pro\n"
        "и четыре enterprise.",
    ),
    (
        "python tests\\test_editions.py                  # 73 свойства, включая статусы\n"
        "python tests\\test_quality_loop.py              # 83 свойства\n"
        "python tests\\test_offline_attest.py            # 78 свойств, enterprise = 10 возможностей",
        "python tests\\test_editions.py                  # 95 свойств, включая статусы\n"
        "python tests\\test_quality_loop.py              # 154 свойства\n"
        "python tests\\test_offline_attest.py            # 78 свойств, enterprise = 11 возможностей",
    ),
]

SHARED_ROW = ("| `shared-index` | pro | `shared_index_status`, `shared_index_publish`, "
              "`shared_index_query` | `src/ragraf/shared_index.py` | "
              "`tests/test_shared_index.py` (69 свойств) |")

DELIVERY_EDITS = [
    (
        "инвентарь Pro не пересказывает их, а ссылается. Замер 25.10.2026 (после\n"
        "ПРОМТ-И15): написано и включается лицензией шесть возможностей, объявлено и не\n"
        "написано — три.",
        "инвентарь Pro не пересказывает их, а ссылается. Замер 26.10.2026: написано и\n"
        "включается лицензией Pro **7 возможностей** (пять базовых Community, `quality-loop`,\n"
        "`shared-index`), объявлено и не написано — три.",
    ),
    (
        SHARED_ROW + "\n" + SHARED_ROW + "\n",
        SHARED_ROW + "\n",
    ),
]

TEST_IMPORTS_OLD = "import os\nimport pathlib\nimport shutil\n"
TEST_IMPORTS_NEW = "import json\nimport os\nimport pathlib\nimport re\nimport shutil\n"

TEST_ANCHOR = "\nfinally:\n    clear_env()\n    shutil.rmtree(TMP, ignore_errors=True)\n"

TEST_BLOCK = '''
    # Числа и статусы в документах изданий — против ОБЪЯВЛЕНИЯ (базовой линии), а не
    # друг друга. Измерено 26.10.2026: EDITIONS-PRO.md держал `shared-index` в статусе
    # declared («ничего в сборке») при shipped, называл «10 возможностей» enterprise и
    # «шесть» pro при фактических 11 и 7, раздел 5 — 73 и 83 свойства тестов при 95 и
    # 154, а pro/PRO-DELIVERY.md дублировал строку `shared-index`. Класс тот же, что
    # числа README: расходится молча и читается как действующее описание.
    baseline_doc = json.loads((REPO / "src/ragraf/edition_baseline.json").read_text(encoding="utf-8"))
    features = baseline_doc.get("features") or []
    pro_text = (REPO / "docs/03_implementation/EDITIONS-PRO.md").read_text(encoding="utf-8")
    delivery_text = (REPO / "pro/PRO-DELIVERY.md").read_text(encoding="utf-8")
    shipped = [item for item in features if item.get("status") == "shipped"]
    pro_count = len([item for item in shipped if item.get("edition") in ("community", "pro")])
    enterprise_count = len(shipped)

    for item in features:
        name, status = str(item.get("name")), str(item.get("status"))
        row = re.search(rf"\\| `{re.escape(name)}` \\| (?:community|pro|enterprise) \\| `(\\w+)` \\|",
                        pro_text)
        rows_found = len(re.findall(rf"\\| `{re.escape(name)}` \\| (?:community|pro|enterprise) \\|",
                                    pro_text))
        check(row is not None and rows_found == 1 and row.group(1) == status,
              f"строка возможности {name} в EDITIONS-PRO.md одна и её статус = {status}",
              f"строк {rows_found}, статус в документе {row.group(1) if row else None}")

    stated_enterprise = re.search(r"у \\*\\*enterprise\\*\\* действуют \\*\\*(\\d+) возможностей\\*\\*",
                                  pro_text)
    check(stated_enterprise is not None and int(stated_enterprise.group(1)) == enterprise_count,
          "число возможностей enterprise в EDITIONS-PRO.md равно объявлению",
          f"документ {stated_enterprise.group(1) if stated_enterprise else None}, "
          f"объявление {enterprise_count}")
    stated_pro = re.search(r"У \\*\\*pro\\*\\* действуют \\*\\*(\\d+)\\*\\*", pro_text)
    check(stated_pro is not None and int(stated_pro.group(1)) == pro_count,
          "число возможностей Pro в EDITIONS-PRO.md равно объявлению",
          f"документ {stated_pro.group(1) if stated_pro else None}, объявление {pro_count}")
    check(f"**{pro_count} возможностей**" in delivery_text,
          f"pro/PRO-DELIVERY.md называет {pro_count} возможностей Pro")
    check(delivery_text.count("| `shared-index` | pro |") == 1,
          "в pro/PRO-DELIVERY.md ровно одна строка shared-index",
          str(delivery_text.count("| `shared-index` | pro |")))

'''


def edit(path: Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ {path.name}: фрагмент встречается {count} раз: {old[:70]!r}")
            raise SystemExit(1)
        text = text.replace(old, new)
    path.write_bytes(text.encode("utf-8"))


def main() -> int:
    edit(EDITIONS_PRO, EDITIONS_EDITS)
    print("  docs/03_implementation/EDITIONS-PRO.md: статус shared-index, итоги 11/7, числа тестов")
    edit(PRO_DELIVERY, DELIVERY_EDITS)
    print("  pro/PRO-DELIVERY.md: дубль строки снят, «7 возможностей»")

    text = TEST.read_text(encoding="utf-8")
    if text.count(TEST_IMPORTS_OLD) != 1:
        print("ОТКАЗ: импорты теста не совпали")
        return 1
    text = text.replace(TEST_IMPORTS_OLD, TEST_IMPORTS_NEW)
    if text.count(TEST_ANCHOR) != 1:
        print("ОТКАЗ: якорь finally не найден")
        return 1
    text = text.replace(TEST_ANCHOR, "\n" + TEST_BLOCK.strip("\n") + "\n" + TEST_ANCHOR)
    TEST.write_bytes(text.encode("utf-8"))
    print("  tests/test_editions.py: свойство «документы изданий = объявлению»")
    return 0


if __name__ == "__main__":
    sys.exit(main())
