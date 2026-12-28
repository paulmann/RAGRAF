"""Веса каналов слияния по входам (code / docs): таблица, слив, восстановление.

Запуск: python tests/test_channel_weights.py

Что проверяется:
  1. Вес по умолчанию совпадает с прежними общими числами (лексика 1.0,
     вектор 1.0, термины 0.8, имя 1.0) для обоих входов.
  2. Таблица подмены действует только на названный вход; прочий берёт запас.
  3. Отсутствующее имя канала, нечисловое значение и пустой путь дают запас,
     а не исключение.
  4. `search_hybrid` применяет вес лексики по входу ХИТА: выключение лексики
     для кода обнуляет вклад code-хита и не трогает docs-хит.
  5. Вес терминов и вес имени символа тоже по входу.
  6. Явная таблица равных умолчанию весов выдаёт ту же оценку, что без неё.
  7. `override_channel_weights` возвращает прежнюю таблицу и при исключении.
"""

from __future__ import annotations

import pathlib
import sys
from typing import Any

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import lexvec  # noqa: E402

PASS = 0
FAIL = 0

CODE_PATH = "src/ragraf/lexvec.py"
DOC_PATH = "docs/guide.md"


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def _hit(chunk_id: str, path: str, score: float = 1.0) -> lexvec.SearchHit:
    return lexvec.SearchHit(
        chunk_id=chunk_id,
        path=path,
        node_id=None,
        start_line=1,
        end_line=2,
        source_kind="symbol",
        score=score,
        why="",
        doc_role="",
    )


class StubLexVec(lexvec.LexVecStore):
    """Хранилище без базы: каналы заданы списками, слияние — настоящее."""

    def __init__(self, lex=(), vec=(), extra=()):
        self._lex = list(lex)
        self._vec = list(vec)
        self._extra = list(extra)
        self.last_role_prior = {}

    def search_lexical(self, rev_id: str, query: str, limit: int = 20):
        return list(self._extra if query == "extra" else self._lex)

    def search_vector(self, rev_id: str, vector: list[float], limit: int = 20):
        return list(self._vec)


def score_of(hits: list[lexvec.SearchHit], chunk_id: str) -> float:
    return next(h.score for h in hits if h.chunk_id == chunk_id)


def test_defaults_and_table() -> None:
    print("\n=== 1. Таблица весов и запас ===")
    for path in (CODE_PATH, DOC_PATH, ""):
        check(lexvec.inlet_channel_weight(path, "lex") == 1.0, f"lex=1.0 по умолчанию для {path!r}")
        check(lexvec.inlet_channel_weight(path, "vec") == 1.0, f"vec=1.0 по умолчанию для {path!r}")
        check(
            lexvec.inlet_channel_weight(path, "terms") == 0.8,
            f"terms=0.8 по умолчанию для {path!r}",
        )
        check(
            lexvec.inlet_channel_weight(path, "name") == 1.0, f"name=1.0 по умолчанию для {path!r}"
        )
    table = {"code": {"lex": 0.4}}
    check(
        lexvec.inlet_channel_weight(CODE_PATH, "lex", table) == 0.4,
        "подмена действует на свой вход",
    )
    check(lexvec.inlet_channel_weight(DOC_PATH, "lex", table) == 1.0, "чужой вход берёт запас")
    check(
        lexvec.inlet_channel_weight(CODE_PATH, "vec", table) == 1.0, "незаданный канал берёт запас"
    )
    check(lexvec.inlet_channel_weight(CODE_PATH, "lex", {}) == 1.0, "пустая таблица — запас")
    bad: dict[str, Any] = {"code": {"lex": "abc"}}
    check(lexvec.inlet_channel_weight(CODE_PATH, "lex", bad) == 1.0, "нечисловое значение — запас")
    check(
        lexvec.inlet_channel_weight(CODE_PATH, "lex", bad, 0.3) == 0.3,
        "переданный запас приоритетнее умолчания",
    )


def _pair_lv() -> StubLexVec:
    """Свежие хиты на каждый вызов: `search_hybrid` пишет `hit.score` в объекты."""
    return StubLexVec(
        lex=[_hit("c1", CODE_PATH), _hit("d1", DOC_PATH)], vec=[_hit("d1", DOC_PATH, 5.0)]
    )


def test_search_hybrid_lex() -> None:
    print("\n=== 2. Вес лексики по входу хита ===")
    base = _pair_lv().search_hybrid("rev-1", "q", [0.5], limit=5)
    check(len(base) == 2, "два хита в выдаче")
    check(base[0].chunk_id == "d1", "база: docs-хит первый (лексика+вектор)")
    check(
        abs(score_of(base, "d1") - round((1 / 62 + 1 / 61) * 1000, 4)) < 1e-4,
        "база: docs = 1/62 + 1/61",
        str(score_of(base, "d1")),
    )
    check(
        abs(score_of(base, "c1") - round(1 / 61 * 1000, 4)) < 1e-4,
        "база: code = 1/61",
        str(score_of(base, "c1")),
    )
    off = _pair_lv().search_hybrid(
        "rev-1", "q", [0.5], limit=5, channel_weights={"code": {"lex": 0.0}}
    )
    check(
        score_of(off, "c1") == 0.0, "code.lex=0 обнуляет вклад code-хита", str(score_of(off, "c1"))
    )
    check(abs(score_of(off, "d1") - score_of(base, "d1")) < 1e-4, "code.lex=0 не трогает docs-хит")
    half = _pair_lv().search_hybrid(
        "rev-1", "q", [0.5], limit=5, channel_weights={"docs": {"lex": 0.0}}
    )
    check(
        abs(score_of(half, "d1") - round(1 / 61 * 1000, 4)) < 1e-4,
        "docs.lex=0: у docs остаётся только вектор",
        str(score_of(half, "d1")),
    )
    check(abs(score_of(half, "c1") - score_of(base, "c1")) < 1e-4, "docs.lex=0 не трогает code-хит")
    part = _pair_lv().search_hybrid(
        "rev-1", "q", [0.5], limit=5, channel_weights={"docs": {"lex": 0.4}}
    )
    expected = round((0.4 / 62 + 1 / 61) * 1000, 4)
    check(
        abs(score_of(part, "d1") - expected) < 1e-4,
        "docs.lex=0.4 даёт 0.4/62 + 1/61",
        str(score_of(part, "d1")),
    )


def _terms_lv() -> StubLexVec:
    return StubLexVec(lex=[], vec=[_hit("c1", CODE_PATH)], extra=[_hit("d1", DOC_PATH)])


def _name_lv() -> StubLexVec:
    return StubLexVec(lex=[], vec=[_hit("d1", DOC_PATH)], extra=[])


def test_search_hybrid_terms_and_name() -> None:
    print("\n=== 3. Термины и имя символа по входу ===")
    base = _terms_lv().search_hybrid("rev-1", "q", [0.5], limit=5, extra_query="extra")
    check(
        abs(score_of(base, "d1") - round(0.8 / 61 * 1000, 4)) < 1e-4,
        "база: термины 0.8/61",
        str(score_of(base, "d1")),
    )
    raised = _terms_lv().search_hybrid(
        "rev-1", "q", [0.5], limit=5, extra_query="extra", channel_weights={"docs": {"terms": 1.5}}
    )
    check(
        abs(score_of(raised, "d1") - round(1.5 / 61 * 1000, 4)) < 1e-4,
        "docs.terms=1.5 даёт 1.5/61",
        str(score_of(raised, "d1")),
    )
    base_name = _name_lv().search_hybrid(
        "rev-1", "q", [0.5], limit=5, name_hits=[_hit("n1", CODE_PATH, 2.0)]
    )
    check(base_name[0].chunk_id == "n1", "база: имя символа первое")
    check(
        abs(score_of(base_name, "n1") - round(2 / 63 * 1000, 4)) < 1e-4,
        "база: имя 2/(k+0+2+1)",
        str(score_of(base_name, "n1")),
    )
    weak = _name_lv().search_hybrid(
        "rev-1",
        "q",
        [0.5],
        limit=5,
        name_hits=[_hit("n1", CODE_PATH, 2.0)],
        channel_weights={"code": {"name": 0.5}},
    )
    check(
        abs(score_of(weak, "n1") - round(1 / 63 * 1000, 4)) < 1e-4,
        "code.name=0.5 даёт 1/63",
        str(score_of(weak, "n1")),
    )
    check(weak[0].chunk_id == "d1", "code.name=0.5 опускает имя ниже вектора")


def test_explicit_default_equals_none() -> None:
    print("\n=== 4. Явная таблица умолчаний = без таблицы ===")

    def lv() -> StubLexVec:
        return StubLexVec(
            lex=[_hit("c1", CODE_PATH), _hit("d1", DOC_PATH)],
            vec=[_hit("d1", DOC_PATH, 5.0)],
            extra=[_hit("c1", CODE_PATH)],
        )

    base = lv().search_hybrid("rev-1", "q", [0.5], limit=5, extra_query="extra")
    explicit = lv().search_hybrid(
        "rev-1",
        "q",
        [0.5],
        limit=5,
        extra_query="extra",
        channel_weights={k: dict(v) for k, v in lexvec.INLET_CHANNEL_WEIGHTS.items()},
    )
    check(
        [(h.chunk_id, h.score) for h in base] == [(h.chunk_id, h.score) for h in explicit],
        "оценки и порядок совпали с явной таблицей умолчаний",
    )


def test_override_restores() -> None:
    print("\n=== 5. override_channel_weights возвращает таблицу ===")
    saved = lexvec.INLET_CHANNEL_WEIGHTS
    inside = None
    with lexvec.override_channel_weights({"code": {"lex": 0.0}}):
        inside = lexvec.inlet_channel_weight(CODE_PATH, "lex")
    check(inside == 0.0, "внутри подмены действует 0.0", str(inside))
    check(lexvec.INLET_CHANNEL_WEIGHTS is saved, "после выхода таблица прежняя")
    check(lexvec.inlet_channel_weight(CODE_PATH, "lex") == 1.0, "вес снова 1.0")
    try:
        with lexvec.override_channel_weights({"docs": {"lex": 0.2}}):
            raise ValueError("проверка finally")
    except ValueError:
        pass
    check(lexvec.INLET_CHANNEL_WEIGHTS is saved, "таблица восстановлена и при исключении")
    check(lexvec.inlet_channel_weight(DOC_PATH, "lex") == 1.0, "вес docs снова 1.0")


def main() -> int:
    test_defaults_and_table()
    test_search_hybrid_lex()
    test_search_hybrid_terms_and_name()
    test_explicit_default_equals_none()
    test_override_restores()
    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
