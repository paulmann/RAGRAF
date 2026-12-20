"""Глоссарий терминов: русская формулировка → слова идентификаторов.

ЗАЧЕМ ОТДЕЛЬНЫЙ МОДУЛЬ, ЕСЛИ ЕСТЬ `synonyms.py`
    `synonyms.py` читает словарь КОРПУСА (`synonyms.yaml`), написанный человеком,
    который знает предметную область. Это правильно, но у него две границы:
    (1) он нужен каждому корпусу отдельно, (2) его никто не пишет. Замер
    09.12.2026: на корпусе без `synonyms.yaml` русские вопросы не находили код,
    хотя словарь языка программирования тут ни при чём — не хватало перевода
    обычных технических слов.

    Здесь три слоя, и они дополняют друг друга:
      1. **ядро** — общая техническая лексика («проверка» → check/validate,
         «предел» → limit/max, «порт» → port), не зависящая от языка;
      2. **языковые разделы** — то, что язык называет по-своему (C#: «свойство»
         → property; PHP: «подключение файла» → include/require; CSS: «отступ» →
         padding);
      3. **выученные пары** (`termlearn.py`) — из doc-комментариев самого
         корпуса: если над `DischargePolicy` написано «Политика разряда», пара
         «политика,разряд → discharge,policy» выучена, а не выдумана.

ПОЧЕМУ НЕ СЛОВАРЬ НА КАЖДЫЙ ЯЗЫК ЦЕЛИКОМ
    Английская сторона уже закрыта токенизатором FTS: `DischargePolicy`
    индексируется как `discharge`, `policy` и `dischargepolicy`. Дублировать
    английские термины в шести файлах — значит получить шесть копий, которые
    разойдутся молча. Языковой раздел нужен только там, где русское слово
    означает РАЗНОЕ в разных языках (CSS «отступ» — padding или margin;
    Perl «хэш» — структура данных, а не функция).

ГРАНИЦА ТОЧНОСТИ
    Расширение фильтруется словарём идентификаторов корпуса (`vocab`): слово
    добавляется, только если оно реально встречается в именах этого корпуса.
    Без этого «лицензия» → `license` тянуло бы документы в проекте, где такого
    идентификатора нет вовсе. Фильтр — часть смысла, а не оптимизация.

ЧЕГО МОДУЛЬ НЕ ДЕЛАЕТ
    Не переводит фразы и не строит запросы: он отдаёт СПИСОК СЛОВ, а решает
    вызывающий (фасад кладёт их отдельным каналом с меньшим весом). Ошибка
    чтения файла не роняет поиск — причина называется в ответе.
"""

from __future__ import annotations

import pathlib
import re
import threading
from dataclasses import dataclass, field

from . import util

#: Файл глоссария рядом с пакетом.
DATA = pathlib.Path(__file__).with_name("data") / "glossary-ru.yaml"

#: Кэш разобранного глоссария на ПРОЦЕСС: ключ — (путь, размер, mtime_ns).
#: Замер 20.12.2026: разбор файла — ~100 мс, и каждый фасад пула (54 в
#: федеративном поиске) разбирал его заново на своём первом поиске — двадцать
#: холодного старта fan-out было из этого. Ключ с mtime_ns+размером: правка
#: файла — другой ключ, старый слетает; ошибки не кэшируются.
_LOAD_CACHE: dict[tuple[str, int, int], "Glossary"] = {}
_LOAD_LOCK = threading.Lock()

#: Русские окончания, которые срезаются при сравнении.
#:
#: Это НЕ морфология: список короткий и намеренно грубый. Задача — свести
#: «политика / политики / политику / политикой» к одному стеблю, а не разобрать
#: язык. Ошибка в сторону «слишком много срезать» безопаснее: лишний стебель
#: просто не совпадёт.
_RU_SUFFIXES = (
    "иями", "ями", "ами", "ов", "ев", "ий", "ый", "ая", "ое", "ые", "ых", "им",
    "ем", "ом", "ой", "ей", "ую", "юю", "ая", "яя", "ии", "ия", "ию", "ием",
    "ание", "ания", "анию", "анием", "ании", "ение", "ения", "ению", "ением",
    "ении", "ация", "ации", "ацию", "ацией", "ации", "ость", "ости", "остью",
    "ться", "тся", "ять", "ать", "ить", "еть", "уть", "ют", "ут", "ат", "ят",
    "ет", "ит", "ал", "ала", "али", "ил", "ила", "или", "ла", "ло", "ли",
    "ный", "ная", "ное", "ные", "ного", "ному", "ным", "ной", "ную",
    "а", "я", "ы", "и", "е", "у", "ю", "о", "ь",
)

#: Минимальная длина стебля: короче — не сравниваем (иначе «ос» = «ось» = «оса»).
_MIN_STEM = 3

_WORD_RE = re.compile(r"[А-Яа-яЁё][А-Яа-яЁё\-]{1,40}")


def stem_ru(word: str) -> str:
    """Стебель русского слова: срезать самое длинное подходящее окончание."""
    text = (word or "").lower().replace("ё", "е").strip(" -")
    if len(text) <= _MIN_STEM:
        return text
    for suffix in _RU_SUFFIXES:
        if text.endswith(suffix) and len(text) - len(suffix) >= _MIN_STEM:
            return text[: -len(suffix)]
    return text


def ru_words(text: str) -> list[str]:
    """Русские слова запроса (в нижнем регистре, с заменой ё → е)."""
    return [w.lower().replace("ё", "е") for w in _WORD_RE.findall(text or "")]


@dataclass(frozen=True)
class Entry:
    """Одна запись глоссария."""

    stems: tuple[str, ...]
    en: tuple[str, ...]
    lang: str = ""
    ids: tuple[str, ...] = ()


@dataclass
class Glossary:
    """Загруженный глоссарий: записи, источник, причина отказа."""

    entries: list[Entry] = field(default_factory=list)
    source: str = ""
    error: str = ""
    version: str = ""

    def expand(self, query: str, vocab: set[str] | None = None,
               langs: set[str] | None = None) -> tuple[list[str], list[dict]]:
        """Слова-добавки и сработавшие записи.

        `vocab` — слова идентификаторов корпуса (нижний регистр). Если задан,
        добавляются только слова из него: расширение не должно тянуть термины,
        которых в этом коде нет. `langs` — языки корпуса; запись языкового
        раздела применяется, только если её язык там есть (ядро — всегда).
        """
        words = ru_words(query)
        if not words or not self.entries:
            return [], []
        stems = {stem_ru(w) for w in words}
        added: list[str] = []
        hits: list[dict] = []
        for entry in self.entries:
            if entry.lang and langs is not None and entry.lang not in langs:
                continue
            if not stems.intersection(entry.stems):
                continue
            picked: list[str] = []
            for word in entry.en:
                low = word.lower()
                if vocab is not None and low not in vocab:
                    continue
                if low not in added:
                    added.append(low)
                    picked.append(low)
            # ТОЧНЫЕ ИДЕНТИФИКАТОРЫ — отдельно от слов. В шапке файла они так
            # и описаны: «ids: готовые идентификаторы (точные имена, не слова)».
            # Раньше они падали в тот же список `add`, а он фильтруется словарём
            # СЛОВ имён — и `VER_label` отбрасывался как «слова нет»: замер A/B
            # 30.11.2026 («версия прошивки» → документация вместо VER_label)
            # оставался в силе, хотя запись в словаре есть. Теперь имя идёт в
            # канал имён как точное совпадение, а не как слово в FTS.
            ids: list[str] = []
            for ident in entry.ids:
                if ident not in ids:
                    ids.append(ident)
            if picked or ids:
                hit = {
                    "match": sorted(stems.intersection(entry.stems)),
                    "add": picked,
                    "lang": entry.lang or "core",
                }
                if ids:
                    hit["ids"] = ids
                hits.append(hit)
        return added, hits


def load(path: pathlib.Path | None = None) -> Glossary:
    """Прочитать глоссарий. Нет файла — пустой глоссарий с причиной."""
    target = pathlib.Path(path) if path else DATA
    key: tuple[str, int, int] | None = None
    try:
        st = target.stat()
        key = (str(target), int(st.st_size), int(st.st_mtime_ns))
    except OSError:
        key = None
    if key is not None:
        with _LOAD_LOCK:
            cached = _LOAD_CACHE.get(key)
        if cached is not None:
            return cached
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover — PyYAML объявлен зависимостью
        return Glossary(source=str(target), error=f"PyYAML недоступен: {exc}")
    try:
        raw = target.read_text(encoding="utf-8")
    except OSError as exc:
        return Glossary(source=str(target), error=f"{type(exc).__name__}: {exc}")
    try:
        data = yaml.safe_load(raw) or {}
    except Exception as exc:  # noqa: BLE001 — причина называется, поиск продолжается
        return Glossary(source=str(target), error=f"{type(exc).__name__}: {exc}")

    entries: list[Entry] = []
    for item in (data.get("terms") or []):
        if not isinstance(item, dict):
            continue
        ru = item.get("ru")
        en = item.get("en")
        ru_list = [str(x) for x in (ru if isinstance(ru, list) else [ru]) if x]
        en_list = [str(x) for x in (en if isinstance(en, list) else [en]) if x]
        ids_raw = item.get("ids")
        ids_list = [str(x) for x in (ids_raw if isinstance(ids_raw, list) else [ids_raw]) if x]
        if not ru_list or not (en_list or ids_list):
            continue
        stems = tuple(sorted({stem_ru(w) for w in ru_list}))
        entries.append(Entry(stems=stems, en=tuple(en_list),
                             lang=str(item.get("lang") or ""),
                             ids=tuple(ids_list)))
    book = Glossary(entries=entries, source=str(target),
                    version=str(data.get("updated") or ""))
    if key is not None:
        with _LOAD_LOCK:
            for stale_key in [k for k in _LOAD_CACHE if k[0] == key[0] and k != key]:
                _LOAD_CACHE.pop(stale_key, None)
            _LOAD_CACHE[key] = book
    return book


def corpus_vocabulary(names: list[str]) -> set[str]:
    """Слова идентификаторов корпуса — ограничитель расширения.

    Берутся ВСЕ слова имён (`DischargePolicy` → discharge, policy) плюс имя
    целиком: этого достаточно, чтобы отсечь термины, которых в коде нет.
    """
    vocab: set[str] = set()
    for name in names:
        if not name:
            continue
        low = str(name).lower()
        vocab.add(low)
        vocab.update(util.split_words(str(name)))
    return vocab
