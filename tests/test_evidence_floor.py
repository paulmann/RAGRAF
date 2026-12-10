"""Порог доказательства: улики, отказ без них, косинус как запасная улика.

Проверяется поведение, а не наличие полей:

  1. Значимые слова и покрытие: служебные слова не считаются, основа слова
     ловит русскую морфологию.
  2. Идентификатор из вопроса (`stable_id`) — улика сама по себе; имя файла из
     вопроса — тоже.
  3. Пустой по смыслу вопрос не получает доказательства ни по словам, ни по
     имени; косинус по умолчанию выключен и НЕ спасает пустой запрос, даже если
     он высокий (замер: 0.627 у пустого против 0.658 у реального).
  4. Включённый косинус (floor>0) — работает как запасная улика.
  5. Фильтр `_apply_evidence`: без доли — поведение не меняется; с долей —
     остаются только доказанные, а сводка называет, сколько отсечено и чем.
  6. Настройки: умолчания 0.5/0.0 и границы 0..1.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from ragraf import evidence  # noqa: E402
from ragraf import lexvec  # noqa: E402
from ragraf import settings as settings_mod  # noqa: E402

PASS = 0
FAIL = 0
OK = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL, OK
    if cond:
        PASS += 1
        OK += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def test_words() -> None:
    got = evidence.words("Где определена функция stable_id")
    check("где" not in got, "служебное слово не считается доказательством", str(got))
    check("stable_id" in got and "определена" in got, "значимые слова на месте", str(got))
    check(evidence.words("как что где") == [], "вопрос из служебных слов не даёт слов")
    check(evidence.coverage("как считается контрольная сумма корпуса",
                            "Контрольная сумма корпуса считается после схлопывания") == 1.0,
          "покрытие полное на перефразе")
    check(evidence.coverage("рецепт борща со сметаной",
                            "контрольная сумма корпуса") == 0.0,
          "пустой вопрос не покрывается текстом кода")
    check(evidence.coverage("контрольная сумма корпуса", "контрольная сумма") == 0.67,
          "частичное покрытие считается долей", str(evidence.coverage(
              "контрольная сумма корпуса", "контрольная сумма")))


def test_identifiers() -> None:
    check(evidence.identifiers("кто вызывает record_index_run") == ["record_index_run"],
          "код-имя из вопроса найдено")
    check(evidence.identifiers("как устроен поиск") == [],
          "обычное слово идентификатором не считается")
    ok, reason = evidence.judge("где определён stable_id",
                                "def stable_id(parts): return hash", "src/ragraf/util.py", 0.1)
    check(ok and "идентификатор" in reason, "идентификатор — улика сама по себе", reason)
    ok, reason = evidence.judge("что лежит в util.py", "совсем другой текст",
                                "src/ragraf/util.py", 0.1)
    check(ok and "имя файла" in reason, "имя файла из вопроса — улика", reason)


def test_no_evidence() -> None:
    ok, reason = evidence.judge("рецепт борща со сметаной",
                                "def stable_id(parts): return hash", "src/ragraf/util.py", 0.63)
    check(not ok, "пустой вопрос без улик отклонён, даже при косинусе 0.63", reason)
    ok, reason = evidence.judge("квантовая хромодинамика на грядке",
                                "граф вызовов строится на разрежённых матрицах",
                                "src/ragraf/graph_algo.py", 0.48)
    check(not ok, "второй пустой вопрос отклонён", reason)
    ok, reason = evidence.judge("", "любой текст", "a.py", 0.9)
    check(not ok and "значимых слов" in reason, "вопрос без слов — причина названа", reason)
    ok, _ = evidence.judge("рецепт борща со сметаной", "текст", "a.py", 0.63, floor=0.5)
    check(ok, "включённый косинус работает как запасная улика")
    ok, _ = evidence.judge("рецепт борща", "текст", "a.py", None, floor=0.5)
    check(not ok, "без косинуса запасная улика не срабатывает")


def test_filter() -> None:
    store = object.__new__(lexvec.LexVecStore)
    texts = {"c1": "def stable_id(parts): return hash", "c2": "рецепт борща и сметана"}
    store._chunk_text = lambda rev, cid: texts.get(cid, "")
    hits = [lexvec.SearchHit(chunk_id="c1", path="src/ragraf/util.py", node_id=None,
                             start_line=1, end_line=2, source_kind="symbol", score=1.0,
                             why="лексика", cosine=0.3),
            lexvec.SearchHit(chunk_id="c2", path="docs/recipe.md", node_id=None,
                             start_line=1, end_line=2, source_kind="doc", score=0.9,
                             why="вектор", cosine=0.63)]
    kept = store._apply_evidence(list(hits), "rev", "где определён stable_id", 0.5, 0.0, "x")
    check([h.chunk_id for h in kept] == ["c1"], "с долей остаётся только доказанный", str(kept))
    check(store.last_evidence["dropped"] == 1 and store.last_evidence["kept"] == 1,
          "сводка называет отсечённое", str(store.last_evidence))
    check("доказательство: идентификатор" in kept[0].why, "причина видна в why", kept[0].why)
    same = store._apply_evidence(list(hits), "rev", "запрос", 0.0, 0.0, "x")
    check(len(same) == 2 and store.last_evidence == {},
          "без доли фильтр выключен и сводка пуста", str(store.last_evidence))
    none = store._apply_evidence(list(hits), "rev", "о чём угодно", 0.5, 0.0, "расписание")
    check(none == [], "без улик не остаётся ничего")


def test_settings() -> None:
    values = settings_mod.DEFAULTS
    check(values.get("search_evidence_share") == 0.5, "доля по умолчанию 0.5",
          str(values.get("search_evidence_share")))
    check(values.get("search_evidence_floor") == 0.0, "косинус по умолчанию выключен")
    check(settings_mod.BOUNDS.get("search_evidence_share") == (0, 1), "границы доли 0..1")
    check(settings_mod.BOUNDS.get("search_evidence_floor") == (0, 1), "границы косинуса 0..1")


if __name__ == "__main__":
    print(__doc__.splitlines()[0])
    test_words()
    test_identifiers()
    test_no_evidence()
    test_filter()
    test_settings()
    print(f"проверок: {PASS}, успешно: {OK}, провалов: {FAIL}")
    sys.exit(1 if FAIL else 0)
