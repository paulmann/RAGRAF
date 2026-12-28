"""Имя файла-документа в запросе: найти, вырезать из вектора, поднять документ.

Идея `named-doc-boost` (важность 8/10).

Ориентир статьи (Habr 1125458): имя/номер документа в вопросе портит вектор —
первое место 51 % -> 77 %, топ-6 82 % -> 91 %, если имя убрать из векторного
запроса и поднять чанки названного документа; жёсткий фильтр при ошибочном
номере дал 0/80, подъём — 65/80.

Модуль делает три вещи и ничего не фильтрует:

  * `extract(query)` — находит в запросе имя файла с расширением (basename:
    `README.md`, `manifest.toml`, `graph_coverage.py`; путь допускается),
    возвращает `{raw, name, without}` — где `without` — запрос без имени;
  * `matches(path, name)` — чанк принадлежит названному файлу (совпадение
    basename без учёта регистра или хвоста пути `/name`);
  * `boost(items, name, factor)` — умножает `score` таких чанков и
    пересортировывает выдачу; НИ ОДИН хит не удаляется: при ошибочном имени
    буст никого не находит и выдача остаётся прежней.

Границы: это не фильтр и не новая операция — буст встроен в `op_search`.
"""

from __future__ import annotations

import re

#: Расширения файлов, по которым токен в запросе признаётся именем файла.
FILE_SUFFIXES = (
    "py",
    "md",
    "rst",
    "txt",
    "toml",
    "yaml",
    "yml",
    "json",
    "ini",
    "cfg",
    "conf",
    "xml",
    "html",
    "css",
    "js",
    "ts",
    "php",
    "cs",
    "java",
    "kt",
    "go",
    "rs",
    "rb",
    "sql",
    "sh",
    "ps1",
    "bat",
    "cmd",
    "c",
    "h",
    "cpp",
    "pdf",
    "docx",
    "xlsx",
    "pptx",
    "epub",
    "eml",
)

_NAME_RE = re.compile(
    r"(?<![\w./-])"
    r"((?:[\w.-]+[\\/])*[\w.-]+\."
    r"(?:" + "|".join(FILE_SUFFIXES) + r"))"
    r"(?![\w/])",
    re.IGNORECASE,
)

#: Множитель score для чанков названного документа (компромисс «поднять, не
#: доминировать»); данные, а не поведенческая константа — переопределяется
#: параметром `factor`.
BOOST_FACTOR = 1.5

_WS_RE = re.compile(r"\s+")


def _basename(token: str) -> str:
    return re.split(r"[\\/]", token)[-1]


def extract(query: str | None) -> dict | None:
    """Имя файла в запросе: {raw, name, without} или None, если имени нет."""
    text = str(query or "")
    match = _NAME_RE.search(text)
    if match is None:
        return None
    raw = match.group(1)
    name = _basename(raw)
    if not name or name.startswith("."):
        return None
    without = (text[: match.start()] + " " + text[match.end() :]).strip()
    without = _WS_RE.sub(" ", without)
    return {"raw": raw, "name": name, "without": without}


def matches(path: str, name: str) -> bool:
    """Чанк принадлежит названному файлу: basename или хвост пути."""
    p = str(path or "").replace("\\", "/").lower()
    n = str(name or "").replace("\\", "/").lower()
    if not p or not n:
        return False
    base = p.rsplit("/", 1)[-1]
    return base == n or p == n or p.endswith("/" + n)


def boost(items: list[dict], name: str, factor: float | None = None) -> int:
    """Поднять score чанков названного файла и пересортировать выдачу.

    Возвращает число поднятых хитов. Ни один хит не удаляется и не отбрасывается:
    при ошибочном имени выдача остаётся прежней (сценарий «подъём не обнуляет»).
    """
    mult = float(BOOST_FACTOR if factor is None else factor)
    if mult <= 0:
        return 0
    boosted = 0
    for item in items:
        if not matches(str(item.get("path") or ""), name):
            continue
        try:
            item["score"] = round(float(item.get("score") or 0.0) * mult, 4)
        except (TypeError, ValueError):
            continue
        reasons = str(item.get("why") or "")
        if "имя документа" not in reasons:
            item["why"] = reasons + ("; " if reasons else "") + "имя документа"
        boosted += 1
    if boosted:
        items.sort(key=lambda it: -(float(it.get("score") or 0.0)))
    return boosted
