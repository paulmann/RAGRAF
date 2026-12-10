"""Вид файла: артефакт, тест, данные или исходник — и цена каждого.

Зачем отдельный набор. Правило вида файла (`src/ragraf/pathclass.py`) теперь
используют ДВА места: вес в поиске и выбор канона. Ошибка в нём дорога и тиха:

  * если тест не отличить от реализации — на вопрос «где считается контрольная
    сумма» первым идёт `tests/test_*.py`, и ответа в выдаче нет вовсе (замер
    09.12.2026 на корпусе самого RAGRAF);
  * если считать артефактом весь каталог прогона — из выдачи выпадают
    распакованные исходники старых версий, где лежит ответ на «чем 1.62
    отличается от 1.93» (Q05 замера CONBAT);
  * если штраф за тест сделать сильным — тест перестаёт быть виден там, где он
    и есть ответ («как это проверяется»).

Проверяется: распознавание, что именно штрафуется, и что код внутри каталога
прогона остаётся без штрафа.

Запуск: python tests/test_pathclass.py
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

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


def main() -> int:
    from ragraf import pathclass as pc

    print("=== 1. Артефакт прогона ===")
    check(pc.is_artifact("_work/probe-all/Form1.cs"), "каталог прогона распознан")
    check(pc.is_artifact(".work/tmp/x.py"), "скрытый каталог прогона распознан")
    check(pc.is_artifact("_work/decompiled/bsl/Form2.cs"), "вложенный каталог распознан")
    check(not pc.is_artifact("src/app/Widget.cs"), "рабочее дерево — не артефакт")
    check(not pc.is_artifact("docs/guide.md"), "документация — не артефакт")

    print("\n=== 2. Тест — не реализация ===")
    check(pc.is_test("tests/test_corpus.py"), "каталог tests")
    check(pc.is_test("src/app/feature_test.py"), "суффикс _test.py")
    check(pc.is_test("Source.15.Tests/DischargePolicyTests.cs"), "C#: FooTests.cs")
    check(pc.is_test("spec/models/user_spec.rb"), "каталог spec")
    check(not pc.is_test("src/ragraf/corpus.py"), "исходник — не тест")
    check(not pc.is_test("docs/testing.md"), "документ о тестах — не тест")

    print("\n=== 3. Цена по виду файла ===")
    code_mult, code_reason = pc.penalty("src/app/Widget.cs")
    check(code_mult == 1.0 and code_reason == "", "исходник без штрафа")
    test_mult, test_reason = pc.penalty("tests/test_app.py")
    check(0.0 < test_mult < 1.0, "тест штрафуется умеренно", str(test_mult))
    check(bool(test_reason), "у штрафа за тест есть причина", test_reason)
    log_mult, _ = pc.penalty("logs/run.log")
    check(log_mult < test_mult, "журнал штрафуется сильнее теста",
          f"{log_mult} против {test_mult}")
    doc_mult, _ = pc.penalty("_work/AGENTS-V2.md")
    check(doc_mult < 1.0, "заметка в каталоге прогона штрафуется")
    art_code, _ = pc.penalty("_work/decompiled/bsl/Form2.cs")
    check(art_code == 1.0, "код в каталоге прогона — без штрафа (Q05 замера)",
          str(art_code))
    data_mult, _ = pc.penalty("bench/result.json")
    check(0.0 < data_mult < 1.0, "данные штрафуются", str(data_mult))

    print("\n=== 4. Границы и регистр ===")
    check(pc.penalty("SRC/App/Widget.CS")[0] == 1.0, "регистр расширения не важен")
    check(pc.is_test("Tests/Feature/Foo.php"), "регистр каталога не важен")
    check(pc.penalty("")[0] == 1.0, "пустой путь не роняет правило")

    print(f"\n=== ИТОГ ===\nпройдено: {PASS}, провалено: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
