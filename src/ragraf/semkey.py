"""Смысловой ключ чанка: то, что кодирует модель эмбеддингов.

ЗАЧЕМ ОТДЕЛЬНЫЙ ТЕКСТ ДЛЯ ВЕКТОРА
    Вектор нужен, чтобы русская формулировка находила код: «политика разряда» →
    `DischargePolicy`. Замер 09.12.2026 на корпусе CONBAT (модель
    `paraphrase-multilingual-MiniLM-L12-v2`) показал, что модель это УМЕЕТ, но
    только когда на входе слова, а не тело функции:

        «политика разряда»          ↔ «discharge policy»            0,442
        «проверка лицензии»         ↔ «licence policy check»        0,871
        «выбор COM порта»           ↔ «COM port selection»          0,878
        «пределы измерений»         ↔ «measurement limits»          0,917
        «транспозиция таблицы»      ↔ «transposition table»         0,840

    До этой правки в вектор уходил ВЕСЬ текст чанка (до 4000 символов тела).
    Для файла в 300 строк объявление в нём — одна строка из трёхсот, и
    смысловой вес имени размывался служебными словами языка: `string`, `if`,
    `return`, скобками. Замер попаданий на десяти опорных вопросах до правки —
    3 из 10 по каналу `search`; после — см. «Отчёт о доработке».

ЧТО ВХОДИТ В КЛЮЧ
    вид сущности, имя, СЛОВА имени (`DischargePolicy` → `discharge policy`),
    слова имени файла (`BatteryPolicy.cs` → `battery policy`) и описание из
    doc-комментария, если оно есть.

ЧЕГО В КЛЮЧЕ НЕТ
    Тела кода. Лексический поиск (FTS5) по телу никуда не делся — он ищет
    точные идентификаторы и строки, и для этого ключ не нужен. Вектор отвечает
    за «по смыслу», лексика — за «точно».

ГДЕ ПРИМЕНЯЕТСЯ
    `indexer._build_lexvec` кодирует `chunk.embed_text or chunk.text`;
    `lexvec.add_chunks` хранит `text_hash` от того же текста, поэтому
    переиспользование векторов между ревизиями остаётся корректным: одинаковый
    ключ — одинаковый вектор.
"""

from __future__ import annotations

from .util import split_words

#: Предел длины ключа. 512 символов хватает на имя, путь и описание; больше
#: не нужно: модель всё равно обрезает вход, а лишний текст размывает вес.
MAX_KEY_CHARS = 512

#: Расширения, которые в ключ не идут: они не часть имени сущности.
_EXT = (".cs", ".java", ".kt", ".ts", ".tsx", ".js", ".jsx", ".py", ".go",
        ".rs", ".rb", ".php", ".cpp", ".cc", ".c", ".h", ".hpp", ".swift",
        ".scala", ".dart")


def _stem(path: str) -> str:
    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    low = name.lower()
    for ext in _EXT:
        if low.endswith(ext):
            return name[: -len(ext)]
    return name


def symbol_key(kind: str, name: str, path: str, doc: str = "") -> str:
    """Ключ для чанка-символа: вид, имя, слова имени, слова файла, описание."""
    parts: list[str] = [str(kind or ""), str(name or "")]
    words = split_words(name)
    if words:
        parts.append(" ".join(words))
    stem_words = split_words(_stem(path))
    if stem_words and stem_words != words:
        parts.append(" ".join(stem_words))
    if doc:
        parts.append(str(doc).strip()[:220])
    key = " ".join(p for p in parts if p).strip()
    return key[:MAX_KEY_CHARS]


def file_key(text: str) -> str:
    """Ключ для файлового окна без символов: начало текста, без обрезки в ноль."""
    return (text or "")[:1200].strip()[:MAX_KEY_CHARS]


def embedding_key(chunk) -> str:
    """Ключ чанка: у символа — `embed_text`, иначе его текст без изменений.

    Для чанка без `embed_text` возвращается ТОТ ЖЕ текст, что кодировался до
    этой правки: новый слой не меняет поведение там, где его не просили
    (документы, окна файлов, PHP).
    """
    text = getattr(chunk, "embed_text", "") or ""
    if text:
        return text
    return getattr(chunk, "text", "") or ""
