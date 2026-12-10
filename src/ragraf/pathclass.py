"""Вид файла: артефакт прогона, дамп, журнал или исходник (замер 09.12.2026).

Зачем отдельный модуль. Одно и то же различение нужно двум местам, и разными
словами его писать нельзя:

  * поиск (`lexvec.search_hybrid`) — чтобы журнал прогона и дамп не вытесняли
    код: на десяти вопросах замера в 100 слотах топ-10 было 52 не-кода, и в
    14 слотах не-код стоял ВЫШЕ правильного ответа;
  * выбор канона (`canon.canon_order`) — чтобы копия, лежащая в корне рядом с
    деревом проекта, не объявлялась главной только потому, что её путь короче:
    замер на CONBAT дал `Sources/Transposition.cs` каноном при побайтово
    равном `Source.15/Transposition.cs`, и десятый вопрос замера из-за этого
    промахивался.

Почему КОД в каталоге прогона НЕ артефакт: там лежат распакованные исходники
старых версий, и на вопрос «чем 1.62 отличается от 1.93» ответ именно там
(Q05 того же замера). Признак — вид файла ВНУТРИ каталога, а не каталог.
"""

from __future__ import annotations

#: Каталоги, куда складывают результаты прогонов, а не исходники.
#: `decompiled` — распакованные сборки прежних версий: для своего корпуса это
#: артефакт (копии старых деревьев), и в группе копий каноном становится файл
#: живого дерева, а не он. Код внутри такого каталога в ПОИСКЕ не штрафуется:
#: на вопрос «чем 1.62 отличается от 1.93» ответ лежит именно там (Q05 замера).
ARTIFACT_DIRS = ("_work", ".work", ".zwork", ".staging", "probe-all", "pack-all",
                 "pub-test", "stats_probe", "readonly_wal", "decompiled")

#: Штрафы к оценке поиска: чем слабее файл как ответ на вопрос о коде, тем ниже.
PENALTY_LOG = 0.35
PENALTY_ARTIFACT_DOC = 0.45
PENALTY_DATA = 0.7
#: Тест — код, но не реализация. Наборы тестов повторяют слова реализации
#: («контрольная сумма», «свежесть»), поэтому без штрафа они занимают первые
#: места: замер 09.12.2026 на корпусе самого RAGRAF — `tests/test_evidence_floor.py`
#: первым на вопрос «где считается контрольная сумма корпуса», ответ в `corpus.py`
#: вообще вне топ-10. Штраф мягкий: тест остаётся виден, потому что на вопрос
#: «как это проверяется» ответ — именно тест.
PENALTY_TEST = 0.55

#: Каталоги и суффиксы, по которым файл считается тестом.
TEST_DIRS = ("tests", "test", "spec", "__tests__", "testdata", "fixtures")
_TEST_SUFFIXES = ("_test.py", "_tests.py", "test_.py", "_test.php", "tests.php",
                  "_spec.rb", ".spec.ts", ".spec.js", ".test.ts", ".test.js")

#: Виды, которые внутри каталога прогона считаются его артефактом.
_DOC_SUFFIXES = (".md", ".json", ".txt", ".log", ".xml")


def is_artifact(path: str) -> bool:
    """Лежит ли файл в каталоге прогонов (любой глубины, от корня корпуса)."""
    low = str(path or "").replace("\\", "/").lower()
    parts = low.split("/")
    return any(part in ARTIFACT_DIRS for part in parts[:-1])


def suffix_of(path: str) -> str:
    """Расширение в нижнем регистре, включая точку ('' если его нет)."""
    name = str(path or "").replace("\\", "/").lower().rsplit("/", 1)[-1]
    return "." + name.rsplit(".", 1)[-1] if "." in name else ""


def is_test(path: str) -> bool:
    """Файл — тест, а не реализация (по каталогу или по имени)."""
    low = str(path or "").replace("\\", "/").lower()
    parts = low.split("/")
    if any(part in TEST_DIRS for part in parts[:-1]):
        return True
    name = parts[-1]
    if name.endswith(_TEST_SUFFIXES):
        return True
    # C#/Java: `FooTests.cs` — по соглашению имя класса, а не каталог.
    stem = name.rsplit(".", 1)[0]
    return stem.endswith("tests") or stem.endswith("testcase")


def penalty(path: str) -> tuple[float, str]:
    """Множитель по виду файла и причина (её печатает ответ, а не тайна).

    Возвращает (множитель, причина). Причина пустая только при множителе 1,0.
    """
    low = str(path or "").replace("\\", "/").lower()
    suffix = suffix_of(low)
    if suffix == ".log":
        return PENALTY_LOG, "журнал прогона"
    if is_test(low):
        return PENALTY_TEST, "тест, а не реализация"
    if is_artifact(low):
        if suffix in _DOC_SUFFIXES:
            return PENALTY_ARTIFACT_DOC, "артефакт прогона, не исходник"
        return 1.0, ""
    if suffix in (".json", ".txt"):
        return PENALTY_DATA, "данные, а не исходник"
    return 1.0, ""
