"""Канон впереди копий: какая копия файла считается настоящей (W3).

Замер 30.11.2026 (корпус CONBAT, `_ab/COMPARE.md`): 211 путей из 889 были
копиями — прогоны стенда, повторные деревья, `probe-all`, `pack-all`. По
запросу `bslc` все 20 хитов оказались копиями, канона в выдаче не было вовсе;
`symbol Form1.cs` на 45 копиях одного файла отдавал 4 адреса из `_ab` и 10 из
`probe-all`. Агент платил за это 826 токенов и всё равно шёл за каноном руками.

ЧТО ЗДЕСЬ СЧИТАЕТСЯ КОПИЕЙ. Не «файл с тем же именем»: `index.php` в двух
модулях — разные файлы, и объявлять один копией другого значило бы выдумать
связь. Группа строится по ДВУМ признакам сразу:

  * `sha256` совпал — копия `identical`, самый сильный признак (байт-в-байт);
  * имя файла и ЧИСЛО СТРОК совпали, а хэш различается — копия `near`
    («почти-копия»: разошлась правками). Число строк — мера размера, которая
    в индексе есть (`file.lines`); байты не хранятся, и называть их нельзя.

ВЫБОР КАНОНА детерминирован (инвариант 2 проекта — сумма корпуса и порядок
хитов обязаны воспроизводиться):

  1. путь, совпавший с шаблоном `canon:` из конфига корпуса (`src/**`,
     `php/**` …) — что в этом проекте канон, знает только его конфиг;
  2. иначе самый короткий путь (он же обычно и есть рабочий: `src/a/Form1.cs`
     против `_work/probe-all/decompiled/src/a/Form1.cs`);
  3. ничья разрешается лексикографически — не порядком обхода каталога.

Модуль только читает индекс и ничего не пишет: он не двигает ни сумму корпуса,
ни ревизию.
"""

from __future__ import annotations

import posixpath
from dataclasses import dataclass
from typing import Iterable

from . import util

#: Штраф к оценке для копии. Канон обязан оказаться выше копии, но копия не
#: исчезает из выдачи: у копии бывает то, чего нет в каноне (её правили), и
#: скрыть её значило бы соврать в другую сторону.
PENALTY_IDENTICAL = 0.45
PENALTY_NEAR = 0.7


@dataclass(frozen=True)
class CopyNote:
    """Пометка «этот путь — копия другого»."""

    path: str
    canon: str
    kind: str            # identical | near
    rank_penalty: float

    def as_dict(self) -> dict:
        return {
            "copy_of": self.canon,
            "copy_kind": self.kind,
            "rank_penalty": self.rank_penalty,
        }


def base_name(path: str) -> str:
    """Имя файла без каталога (POSIX-разделители, регистр сохраняется)."""
    return posixpath.basename(util.to_posix(path))


def canon_order(path: str, patterns: Iterable[str]) -> tuple:
    """Ключ сортировки для выбора канона: конфиг → длина пути → путь.

    Третий элемент обязателен: без него выбор зависел бы от порядка обхода
    каталога, а это уже было причиной дрожащей контрольной суммы корпуса.
    """
    matched = util.matches_any(path, list(patterns)) if patterns else None
    return (0 if matched else 1, len(path), path)


def choose(members: Iterable[str], patterns: Iterable[str]) -> str:
    """Канон группы: первый по `canon_order`."""
    items = sorted(members, key=lambda p: canon_order(p, patterns))
    return items[0]


def build(files: list[tuple[str, str, int]], patterns: Iterable[str]) -> dict[str, CopyNote]:
    """Карта «путь → пометка копии» по записям `(path, sha256, lines)`.

    Только копии попадают в карту: канон в ней не нуждается, и лишняя запись
    «путь — канон сам себе» засоряла бы ответ.
    """
    pats = list(patterns)
    by_sha: dict[str, list[str]] = {}
    by_name: dict[tuple[str, int], list[str]] = {}
    for path, sha, lines in files:
        if sha:
            by_sha.setdefault(sha, []).append(path)
        by_name.setdefault((base_name(path), int(lines or 0)), []).append(path)

    out: dict[str, CopyNote] = {}
    # Сначала байт-идентичные: у них признак сильнее, и `near` не должен
    # перекрывать уже вынесенный вердикт.
    for _sha, members in sorted(by_sha.items()):
        if len(members) < 2:
            continue
        canon = choose(members, pats)
        for path in sorted(members):
            if path != canon:
                out[path] = CopyNote(path, canon, "identical", PENALTY_IDENTICAL)
    for _key, members in sorted(by_name.items()):
        if len(members) < 2:
            continue
        rest = [p for p in members if p not in out]
        if len(rest) < 2:
            continue
        canon = choose(rest, pats)
        for path in sorted(rest):
            if path != canon:
                out[path] = CopyNote(path, canon, "near", PENALTY_NEAR)
    return out


def from_graph(conn, rev: str, patterns: Iterable[str]) -> dict[str, CopyNote]:
    """То же по индексу ревизии: один запрос к таблице файлов."""
    try:
        rows = conn.execute(
            "SELECT path, sha256, lines FROM file WHERE rev_id = ?", (rev,)
        ).fetchall()
    except Exception:  # noqa: BLE001 — пометка копий не имеет права ронять операцию
        return {}
    files = [(str(r[0]), str(r[1] or ""), int(r[2] or 0)) for r in rows]
    return build(files, patterns)


def apply_penalty(items: list[dict], notes: dict[str, CopyNote], *,
                  path_key: str = "path", score_key: str = "score") -> int:
    """Пометить копии в готовом списке хитов и вернуть их число.

    Оценка умножается на штраф, поля `copy_of`/`copy_kind`/`rank_penalty`
    добавляются только копиям: отсутствие поля читается как «канон», и это
    отличие видно, а не замаскировано нулём.
    """
    count = 0
    for item in items or []:
        note = notes.get(util.to_posix(str(item.get(path_key) or "")))
        if note is None:
            continue
        count += 1
        item.update(note.as_dict())
        if isinstance(item.get(score_key), (int, float)):
            item[score_key] = round(float(item[score_key]) * note.rank_penalty, 4)
    return count


def sort_canon_first(items: list[dict], *, path_key: str = "path",
                     score_key: str = "score") -> list[dict]:
    """Порядок: сначала по оценке, затем канон, затем путь.

    Копия с высокой оценкой не должна обгонять канон — ради этого штраф и
    применяется; третий ключ держит порядок воспроизводимым.
    """
    def key(item: dict) -> tuple:
        score = item.get(score_key)
        numeric = -float(score) if isinstance(score, (int, float)) else 0.0
        return (numeric, 1 if item.get("copy_of") else 0, str(item.get(path_key) or ""))

    return sorted(items, key=key)
