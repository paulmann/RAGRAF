"""Входы корпуса: «код» и «документы» — отдельные суммы, чтобы видеть, ЧТО изменилось.

Зачем отдельный модуль
    У корпуса одна контрольная сумма (`corpus.CorpusScan.corpus_hash`) на всё
    содержимое: код с графом и документы с текстом. Из этого следует, что по
    одной сумме нельзя ответить, какая половина изменилась, — и правка одного
    Markdown-файла выглядела как изменение кода: сторож выбирал полный пересбор
    с CPG (замер карточки 13.12.2026: 1333 с против 25–36 с быстрой пересборки).
    Журнал расхождений отвечал на этот вопрос, только пока в нём были записи:
    пустой журнал давал «неизвестно» и сомнение в пользу полного пересбора.

    Здесь два входа. Вход файла определяется ОДНИМ правилом — разбирается ли он
    деревом (`config.is_parse_lang`, тот же набор языков, что у разборщика):
      * «code» — языки разбора (PHP, Python, C#, JS, ...);
      * «docs» — всё остальное: разметка, данные, текст, документы.

    Сумма входа считается ТЕМ ЖЕ правилом, что `corpus_hash`: строки
    `путь\\tsha256` в порядке пути, sha256 от utf-8. Поэтому сумма всех пар
    (`all`) совпадает с `corpus_hash` побайтово — это свойство закреплено
    проверкой `tests/test_inlet_split.py`, а не обещано.

Границы
    Модуль ничего не пишет и не знает о хранилищах: он принимает пары
    `(путь, sha256)` и возвращает имена входов и суммы. Откуда взять ожидаемые
    суммы (таблица `file` активной ревизии) и фактические (скан корпуса) —
    решает сторож (`watch.py`), а не этот модуль. Две ревизии, два замка и
    составной `index_rev` сюда не входят: это следующий слой карточки.
"""

from __future__ import annotations

from collections.abc import Iterable

from .config import is_parse_lang
from .util import sha256_text

#: Имена входов в фиксированном порядке: он попадает в ответ (`inlets_changed`),
#: поэтому порядок — часть контракта, а не порядок словаря.
INLET_CODE = "code"
INLET_DOCS = "docs"
INLETS: tuple[str, ...] = (INLET_CODE, INLET_DOCS)


def inlet_of(path: str) -> str:
    """Вход файла: «code», если файл разбирается деревом, иначе «docs».

    Правило одно и то же для скана, индексатора и сторожа: второй список
    расширений разошёлся бы с разборщиком молча, и правка кода попала бы во
    вход документов (или наоборот).
    """
    return INLET_CODE if is_parse_lang(path) else INLET_DOCS


def _hash_of(pairs: list[tuple[str, str]]) -> str:
    """Сумма по парам (путь, sha256) тем же правилом, что `corpus_hash`."""
    payload = "\n".join(f"{path}\t{digest}" for path, digest in pairs)
    return sha256_text(payload)


def inlet_hashes(pairs: Iterable[tuple[str, str]]) -> dict[str, str]:
    """Суммы входов и общая сумма по одним и тем же парам.

    Пары приводятся к порядку по пути: сумма не должна зависеть от того, в
    каком порядке их передали (иначе недетерминированный обход каталога снова
    сделал бы сумму дрожащей). Пустой вход даёт sha256 от пустой строки —
    это не «нет суммы», а честная сумма пустого множества.
    """
    ordered = sorted(((str(path), str(digest)) for path, digest in pairs),
                     key=lambda item: item[0])
    out: dict[str, str] = {}
    for name in INLETS:
        out[name] = _hash_of([(p, d) for p, d in ordered if inlet_of(p) == name])
    out["all"] = _hash_of(ordered)
    return out


def changed_inlets(
    expected: Iterable[tuple[str, str]] | None,
    actual: Iterable[tuple[str, str]] | None,
) -> list[str]:
    """Какие входы разошлись между ожидаемым набором и фактическим.

    Пустой или не переданный `expected` означает «неизвестно» (таблицу файлов
    активной ревизии не удалось прочитать): возвращается пустой список, и
    вызывающий обязан применить прежнее правило — сомнение в пользу полного
    пересбора, а не короткий путь по догадке.
    """
    if expected is None:
        return []
    exp = list(expected)
    act = list(actual or [])
    if not exp and not act:
        return []
    if not exp:
        return []
    exp_hash = inlet_hashes(exp)
    act_hash = inlet_hashes(act)
    return [name for name in INLETS if exp_hash[name] != act_hash[name]]


def composite_rev(inlet_revs: dict[str, str] | None, fallback: str = "") -> str:
    """Составная ревизия корпуса: `code:rev-N/docs:rev-M` (срез 6).

    Карта ревизий входов приходит из `rev.json.inlets` (или из `inlet_revs()`);
    `fallback` — последняя запечатанная ревизия, если карты нет (старая
    ревизия до разделения входов): тогда оба входа называют её. Пустая
    сторона пишется `-`, обе пустые — пустая строка. Одинаковые номера не
    сворачиваются в одну: составная запись отвечает на вопрос, КАКАЯ ревизия
    пересобирала каждый вход, и сравнение двух корпусов не должно зависеть от
    случайного совпадения чисел.
    """
    revs = inlet_revs or {}
    code = str(revs.get(INLET_CODE) or "")
    docs = str(revs.get(INLET_DOCS) or "")
    if not code and not docs:
        code = docs = str(fallback or "")
    if not code and not docs:
        return ""
    return f"code:{code or '-'}/docs:{docs or '-'}"


def parse_composite_rev(text: str) -> dict[str, str]:
    """Обратное разложение `code:rev-N/docs:rev-M` в `{code, docs}`.

    Строка, не похожая на составную, не роняет разбор: неизвестные части
    пропускаются, пустая сторона (`-` или пусто) даёт пустую строку.
    """
    out = {INLET_CODE: "", INLET_DOCS: ""}
    for part in str(text or "").split("/"):
        name, sep, rev = part.partition(":")
        name, rev = name.strip(), rev.strip()
        if sep and name in out and rev != "-":
            out[name] = rev
    return out
