"""Словарь понятий корпуса: русская формулировка → идентификатор (W4).

ЗАМЕР 30.11.2026 (корпус CONBAT): два из трёх содержательных вопросов на
русском языке не нашли ожидаемого символа. «политика разряда» приносила
документы вместо класса `DischargePolicy`, «версия прошивки» — вместо
`VER_label`. Причина не в поиске, а в словаре: лексический канал ищет ТЕ ЖЕ
слова, что в запросе, а идентификатор в коде записан латиницей и слитно.

ЧТО ЭТО. Необязательный словарь понятий, который лежит В КОРПУСЕ и написан
человеком, знающим предметную область:

    # synonyms.yaml рядом с конфигом корпуса (или в его корне)
    terms:
      - match: ["политика разряда", "разряд аккумулятора"]
        add:   ["DischargePolicy", "discharge"]
      - match: ["версия прошивки"]
        add:   ["VER_label", "firmware_version"]

ПОЧЕМУ СЛОВАРЬ, А НЕ СТЕММИНГ. Стемминг русских словоформ — догадка о языке:
он не знает, что «разряд» в этом проекте называется `DischargePolicy`, а в
соседнем — `BatteryMode`. Словарь — утверждение о предметной области, и его
можно проверить: каждая пара видна в конфиге корпуса и в ответе
(`synonyms_applied`). Автоматическая нормализация здесь была бы подгонкой
поиска под один корпус, что правилами проекта запрещено.

ГРАНИЦЫ. Словарь только ДОБАВЛЯЕТ слова к запросу и никогда не заменяет
исходные: если совпадения нет, поиск работает как раньше. Ошибка чтения
словаря не роняет поиск — причина называется в ответе.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import util

#: Имена файла словаря: рядом с корпусом или в его служебном каталоге.
FILENAMES = ("synonyms.yaml", "synonyms.yml")


@dataclass
class Concepts:
    """Загруженный словарь: правила и причина, если он не прочитан."""

    rules: list[tuple[list[str], list[str]]] = field(default_factory=list)
    source: str = ""
    error: str = ""

    def expand(self, query: str) -> tuple[str, list[str]]:
        """(добавка к запросу, сработавшие понятия)."""
        text = util.to_posix(query or "").lower().replace("ё", "е")
        if not text or not self.rules:
            return "", []
        added: list[str] = []
        hits: list[str] = []
        for match, words in self.rules:
            for phrase in match:
                needle = str(phrase or "").lower().replace("ё", "е").strip()
                if needle and needle in text:
                    hits.append(str(phrase))
                    for word in words:
                        if word not in added:
                            added.append(word)
                    break
        return " ".join(added), hits


def locate(root: Path) -> Path | None:
    """Где лежит словарь корпуса: корень, затем `.ragraf`."""
    for base in (Path(root), Path(root) / ".ragraf"):
        for name in FILENAMES:
            candidate = base / name
            try:
                if candidate.is_file():
                    return candidate
            except OSError:
                continue
    return None


def load(root: Path) -> Concepts:
    """Прочитать словарь корпуса. Нет файла — пустой словарь без ошибки."""
    path = locate(root)
    if path is None:
        return Concepts()
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover — PyYAML объявлен зависимостью
        return Concepts(source=str(path), error=f"PyYAML недоступен: {exc}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001 — причина называется, поиск продолжается
        return Concepts(source=str(path), error=f"{type(exc).__name__}: {exc}")
    rules: list[tuple[list[str], list[str]]] = []
    raw_terms = data.get("terms") if isinstance(data, dict) else None
    for item in raw_terms or []:
        if not isinstance(item, dict):
            continue
        match = item.get("match")
        add = item.get("add")
        matches = [str(m) for m in (match if isinstance(match, list) else [match]) if m]
        words = [str(w) for w in (add if isinstance(add, list) else [add]) if w]
        if matches and words:
            rules.append((matches, words))
    return Concepts(rules=rules, source=str(path))


# ---------------------------------------------------------------------------
# Автословарь из имён символов: транслит и разбор идентификаторов
# ---------------------------------------------------------------------------

#: Таблица русских букв в латиницу (одна и та же для любого корпуса —
#: языковое правило, а не знание предметной области).
_RU_TO_LATIN = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}

#: Обратная таблица: диграфы разбираются раньше одиночных букв.
_LATIN_TO_RU = (
    ("shch", "щ"), ("sch", "щ"), ("zh", "ж"), ("kh", "х"), ("ts", "ц"),
    ("ch", "ч"), ("sh", "ш"), ("yu", "ю"), ("ya", "я"), ("ye", "е"),
    ("yo", "ё"), ("a", "а"), ("b", "б"), ("v", "в"), ("g", "г"),
    ("d", "д"), ("e", "е"), ("z", "з"), ("i", "и"), ("j", "й"),
    ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"),
    ("p", "п"), ("r", "р"), ("s", "с"), ("t", "т"), ("u", "у"),
    ("f", "ф"), ("h", "х"), ("c", "ц"), ("w", "в"), ("x", "кс"),
    ("q", "к"), ("y", "ы"),
)

_LATIN_WORD_RE = re.compile(r"^[a-z]{3,}$")
_LATIN_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def split_identifier(name: str) -> list[str]:
    """Разбить идентификатор camelCase/snake_case на слова (нижний регистр).
    Одно правило с `util.split_words`, чтобы не заводить второй разбор."""
    return [word.lower() for word in util.split_words(str(name or "")) if word]


def translit_ru(text: str) -> str:
    """Русский текст → латиница по фиксированной таблице (нижний регистр)."""
    out: list[str] = []
    for ch in str(text or "").lower().replace("ё", "е"):
        out.append(_RU_TO_LATIN.get(ch, ch if ch.isascii() else ""))
    return "".join(out)


def translit_latin_to_ru(word: str) -> str:
    """Латиница → кириллица обратной таблицей (для автословаря имён).
    Неоднозначность латиницы допустима: результат — только кандидат в стем."""
    text = str(word or "").lower()
    out: list[str] = []
    pos = 0
    while pos < len(text):
        for latin, cyr in _LATIN_TO_RU:
            if text.startswith(latin, pos):
                out.append(cyr)
                pos += len(latin)
                break
        else:
            pos += 1
    return "".join(out)


def build_auto_map(vocab: set[str]) -> dict[str, list[str]]:
    """Словарь стем↔слово имени: латинское слово корпуса ≥4 букв обратным
    транслитом даёт русское слово и его стем (`proverka` → проверка → проверк)."""
    from . import glossary

    mapping: dict[str, list[str]] = {}
    for raw in sorted({str(item).lower() for item in (vocab or set()) if item}):
        if not _LATIN_WORD_RE.match(raw) or len(raw) < 4:
            continue
        ru = translit_latin_to_ru(raw)
        if len(ru) < 4:
            continue
        stem = glossary.stem_ru(ru)
        if len(stem) >= 3:
            mapping.setdefault(stem, []).append(raw)
    return mapping


def auto_expand(query: str, vocab: set[str] | None = None,
                auto_map: dict[str, list[str]] | None = None,
                limit: int = 4) -> tuple[list[str], list[dict]]:
    """Автословарь: ТОЛЬКО ДОБАВЛЯЕТ слова из имён символов корпуса.

    Порядок правил: (1) прямой транслит русского слова, если он есть в словаре
    имён; (2) обратная карта стем→слово (`проверка` → `proverka`); (3) склейка
    транслитерированных слов, если она в словаре (`проверка записи` →
    `proverkazapisi` для `ProverkaZapisi`); (4) разбор латинских
    camelCase/snake_case токенов запроса. Всё — в пределах vocab, не больше
    `limit` добавок, исходный запрос не меняется.
    """
    from . import glossary

    words_vocab = {str(item).lower() for item in (vocab or set()) if item}
    if not words_vocab:
        return [], []
    text = str(query or "")
    low_query = text.lower()
    query_words = set(re.findall(r"[a-z0-9]+", low_query))
    mapping = auto_map if auto_map is not None else build_auto_map(words_vocab)
    added: list[str] = []
    hits: list[dict] = []

    def add_many(words: list[str], match: list[str], rule: str) -> None:
        if len(added) >= limit:
            return
        fresh = [w for w in words
                 if w and w in words_vocab and w not in added and w not in query_words]
        room = limit - len(added)
        fresh = fresh[:room]
        if not fresh:
            return
        added.extend(fresh)
        hits.append({"match": match, "add": fresh, "source": "auto", "rule": rule})

    ru_words = glossary.ru_words(text)
    # 1–2. Русские слова запроса: прямой транслит и обратная карта стема.
    for word in ru_words:
        latin = translit_ru(word)
        if latin in words_vocab:
            add_many([latin], [word], "translit")
        stem = glossary.stem_ru(word)
        for candidate in mapping.get(stem, []):
            add_many([candidate], [word], "translit")
    # 3. Склейка транслитерированных слов: ProverkaZapisi.
    if len(ru_words) >= 2:
        joined = "".join(translit_ru(word) for word in ru_words)
        if joined in words_vocab:
            add_many([joined], list(ru_words), "translit")
    # 4. Латинские camelCase/snake_case токены запроса.
    for token in _LATIN_TOKEN_RE.findall(text):
        parts = split_identifier(token)
        if len(parts) > 1 and len(parts) <= limit and all(p in words_vocab for p in parts):
            add_many(parts, [token], "split")
    return added, hits
