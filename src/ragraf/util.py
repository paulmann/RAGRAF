"""Служебные функции: пути, хэши, glob-сопоставление, JSON.

Все функции детерминированы (НФТ-5): результат зависит только от входных данных,
не от времени, порядка обхода и переменных окружения.
"""

from __future__ import annotations

import bisect
import hashlib
import json
import os
import re
import time
import uuid
from collections.abc import Iterable, Iterator, Sequence
from datetime import UTC
from pathlib import Path
from typing import Any

# --------------------------------------------------------------------------
# Пути и хэши
# --------------------------------------------------------------------------


def to_posix(path: str | Path) -> str:
    """Путь в POSIX-форме (слеши). Нормализация регистра не выполняется."""
    return str(path).replace("\\", "/")


def rel_posix(root: str | Path, path: str | Path) -> str:
    """Путь относительно корня в POSIX-форме. Всегда с прямыми слешами."""
    return to_posix(Path(path).resolve().relative_to(Path(root).resolve()))


_SHORT_PATHS: dict[str, str] = {}


def ascii_path(path: str | Path) -> str:
    """Путь, который JVM на Windows прочитает без искажения.

    ЗАЧЕМ. Командная строка и `-D`-флаги до JVM доходят через ANSI-кодировку,
    поэтому не-ASCII символы в пути превращаются в `?`. Замер 06.11.2026 на
    корпусе с кириллицей в пути (`.work/joern-cyr/Документы/проект`):
    `Error: Argument input-dir failed when given '…\\??????'. Illegal char <?>`
    и рядом `WARNING: java.io.tmpdir directory does not exist` — то есть без
    CPG не только сборка, а ещё и временный каталог JVM. `capability=degraded`
    при этом выглядел как отказ инструмента, а не как дефект передачи пути.

    Лечение — короткое имя 8.3 (`GetShortPathNameW`): оно всегда ASCII, и оно
    СУЩЕСТВУЕТ на диске, так что это не копия и не подмена пути. Проверено
    прогоном: тот же корпус с коротким путём даёт CPG (код 0).

    Путь без не-ASCII символов, а также POSIX-путь возвращается БЕЗ изменений:
    на Linux JVM читает UTF-8 и подмены не требует. Если 8.3 отключён на томе,
    `GetShortPathNameW` возвращает длинный путь — тогда путь остаётся как есть,
    а вызывающий код обязан назвать причину (см. `cpg.py`, заметка об отказе).
    """
    text = str(path)
    if text.isascii():
        return text
    if os.name != "nt":
        return text
    cached = _SHORT_PATHS.get(text)
    if cached is not None:
        return cached
    short = _short_path_nt(text)
    _SHORT_PATHS[text] = short
    return short


def _short_path_nt(text: str) -> str:
    """Короткое имя 8.3 для пути, которого ещё нет: предок + остаток.

    Замер 06.11.2026: `GetShortPathNameW` для НЕСУЩЕСТВУЮЩЕГО листа возвращает
    длинный путь без ошибки — то есть проверка «ASCII получился» прошла бы,
    а `-o <путь>` всё равно уехал бы в JVM искажённым. Поэтому короткое имя
    берётся у ближайшего СУЩЕСТВУЮЩЕГО каталога, а остаток (имена, которые
    создаёт сам RAGRAF: `rev-0001.cpg.bin`, `query_<хэш>.sc`) дописывается.
    """
    import ctypes

    text = str(Path(text))
    tail: list[str] = []
    current = Path(text)
    while True:
        if current.exists():
            buf = ctypes.create_unicode_buffer(4096)
            try:
                length = ctypes.windll.kernel32.GetShortPathNameW(str(current), buf, 4096)
            except Exception:
                return text
            base = buf.value if (length and buf.value) else str(current)
            joined = os.path.join(base, *reversed(tail)) if tail else base
            return joined
        parent = current.parent
        if parent == current:      # дошли до корня и ничего не нашли
            return text
        tail.append(current.name)
        current = parent


def is_ascii_path(path: str | Path) -> bool:
    """True, если путь дойдёт до JVM без искажения (или его можно перевести)."""
    return ascii_path(path).isascii()



def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------
# Адрес строки внутри текста чанка
# --------------------------------------------------------------------------

#: Служебный заголовок чанка: `function indexed_hashes (src/ragraf/watch.py:151)`.
#: Его пишет чанкер, и он НЕ является частью файла.
_CHUNK_HEADER_RE = re.compile(r"\((?:[^()\n]{1,240}):\d+\)\s*$")


def chunk_header_lines(text: str) -> int:
    """Сколько строк текста занимает служебный заголовок чанка (0 или 1).

    Зачем это нужно считать, а не предполагать. У чанков-СИМВОЛОВ первая строка
    — заголовок, и код начинается со строки 1, соответствующей
    `chunk_map.start_line`.У чанков-файлов (разметка, документация, текстовые
    языки) заголовка нет, и первая строка текста и есть `start_line`. Одна
    формула на оба случая давала сдвиг: замер 14.10.2026 — строка
    «бюджет исчерпан на стадии» лежит в `src/ragraf/indexer.py:99`, а индекс
    отдавал `100`. Ссылка `path:line` — контракт доверия, поэтому сдвиг на
    строку означал бы, что каждая ссылка внутри функции показывает не ту строку.
    """
    if not text:
        return 0
    first = text.split("\n", 1)[0]
    return 1 if _CHUNK_HEADER_RE.search(first) else 0


def text_line(text: str, pos: int, start_line: int) -> int:
    """Номер строки ФАЙЛА по позиции в тексте чанка.

    Единственное место этого пересчёта: и лексический поиск (`lexvec`), и
    структурный анализ (`analysis`) обязаны считать одинаково, иначе два ответа
    об одном и том же коде назовут разные строки.
    """
    if pos < 0:
        return max(1, int(start_line))
    return max(1, int(start_line) + text.count("\n", 0, pos) - chunk_header_lines(text))


class LineIndex:
    """Номер строки по смещению — за логарифм, а не за проход по всему тексту.

    ЗАЧЕМ ОТДЕЛЬНЫЙ КЛАСС. Естественная запись `text.count("\\n", 0, pos) + 1`
    читает текст ОТ НАЧАЛА ФАЙЛА на КАЖДОЕ совпадение регулярного выражения.
    На обычном файле это незаметно, на сгенерированном — нет.

    ЗАМЕР 06.11.2026 (`Qwen_small.html` из корпуса `default-workspace`):
    17 646 577 символов, 79 695 совпадений `class=`, 9,3 мс на вызов у конца
    файла → **разбор одного файла 477,4 с**, и ещё 8 670 вызовов в
    `php_ast` — 52,8 с сверх того. Корпус не доходил до второй стадии часами,
    держал `catalog/catalog.lock`, и ЛЮБАЯ операция (даже по другому корпусу)
    ждала замок и отваливалась по таймауту.

    Цена подготовки: `str.find` в цикле работает на C-уровне — на 86 016 строк
    это 0,05 с, каждый запрос строки — двоичный поиск.
    """

    __slots__ = ("_newlines",)

    def __init__(self, text: str) -> None:
        offsets: list[int] = []
        pos = text.find("\n")
        while pos >= 0:
            offsets.append(pos)
            pos = text.find("\n", pos + 1)
        self._newlines = offsets

    def line_of(self, pos: int) -> int:
        """Номер строки для смещения; семантика та же, что у `text.count`. """
        return bisect.bisect_left(self._newlines, pos) + 1


def sha256_file(path: str | Path, chunk: int = 1 << 20) -> str:
    """sha256 файла. Чтение блоками: файлы бывают крупными."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def stable_id(*parts: Any) -> str:
    """Детерминированный идентификатор из частей.

    Разделитель '|' и отсутствие времени/UUID — требование НФТ-5.
    None и пустые строки приводятся к пустому представлению.
    """
    payload = "|".join("" if p is None else str(p) for p in parts)
    return hashlib.sha1(payload.encode("utf-8"), usedforsecurity=False).hexdigest()


def short_hash(text: str, length: int = 12) -> str:
    return hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()[:length]


# --------------------------------------------------------------------------
# Glob-сопоставление
# --------------------------------------------------------------------------

_GLOB_CACHE: dict[str, re.Pattern[str]] = {}
_COMBINED_CACHE: dict[tuple[str, ...], tuple[re.Pattern[str], tuple[str, ...]]] = {}
_PRUNE_CACHE: dict[tuple[str, ...], tuple[re.Pattern[str] | None, tuple[str, ...]]] = {}


def _translate(pattern: str) -> str:
    """Перевод glob в регулярное выражение.

    Поддержано: '**' (любые каталоги), '*' (в пределах сегмента), '?' (один символ),
    '[...]' (набор). Сопоставление — с путём в POSIX-форме относительно корня.
    """
    pat = to_posix(pattern).lstrip("/")
    out: list[str] = []
    i = 0
    n = len(pat)
    while i < n:
        ch = pat[i]
        if ch == "*":
            if pat.startswith("**/", i):
                out.append("(?:.*/)?")
                i += 3
                continue
            if pat.startswith("**", i):
                out.append(".*")
                i += 2
                continue
            out.append("[^/]*")
            i += 1
            continue
        if ch == "?":
            out.append("[^/]")
            i += 1
            continue
        if ch == "[":
            j = i + 1
            if j < n and pat[j] in "!^":
                j += 1
            if j < n and pat[j] == "]":
                j += 1
            while j < n and pat[j] != "]":
                j += 1
            if j >= n:
                out.append(re.escape("["))
                i += 1
                continue
            inner = pat[i + 1 : j]
            if inner.startswith("!"):
                inner = "^" + inner[1:]
            out.append("[" + inner.replace("\\", "\\\\") + "]")
            i = j + 1
            continue
        out.append(re.escape(ch))
        i += 1
    return "".join(out)


def compile_glob(pattern: str) -> re.Pattern[str]:
    """Скомпилировать glob в регулярное выражение (с кэшем)."""
    cached = _GLOB_CACHE.get(pattern)
    if cached is None:
        cached = re.compile("^" + _translate(pattern) + "$")
        _GLOB_CACHE[pattern] = cached
    return cached


def glob_match(path: str, pattern: str) -> bool:
    """Сопоставить путь (POSIX, относительно корня) с glob-шаблоном."""
    return compile_glob(pattern).match(to_posix(path).lstrip("/")) is not None


def matches_any(path: str, patterns: Sequence[str]) -> str | None:
    """Первый совпавший шаблон или None.

    Замер 20.12.2026 (`work/profile-scan.py`, корпус rdpmon — 13 403 файла):
    поштучный перебор шаблонов — 967 363 вызова `glob_match` (1,25 с из 2,35 с
    под профайлером), основной пожиратель времени дешёвой сверки свежести и
    индексации. Набор шаблонов теперь сводится в ОДНО выражение с группой на
    шаблон (кэш по набору). Альтернативы в регулярном выражении перебираются
    слева направо, поэтому «первый совпавший» — тот же самый; имена групп дают
    исходный шаблон.
    """
    if not patterns:
        return None
    rx, names = _combined(patterns)
    match = rx.match(to_posix(path).lstrip("/"))
    if match is None:
        return None
    return names[int(match.lastgroup[1:])] if match.lastgroup else None


def _combined(patterns: Sequence[str]) -> tuple[re.Pattern[str], tuple[str, ...]]:
    """Одно регулярное выражение на весь набор шаблонов (кэш по набору)."""
    key = tuple(patterns)
    cached = _COMBINED_CACHE.get(key)
    if cached is None:
        names = key
        parts = [f"(?P<p{i}>^{_translate(pat)}$)" for i, pat in enumerate(names)]
        cached = (re.compile("|".join(parts)), names)
        _COMBINED_CACHE[key] = cached
    return cached


def prune_dir(dir_rel: str, patterns: Sequence[str]) -> str | None:
    """Стоит ли не заходить в каталог.

    Если шаблон вида '**/vendor/**' — сравниваем его префикс ('**/vendor') с путём
    каталога: совпал — обход каталога прекращается (производительность).

    Префиксы тоже сведены в одно выражение и закэшированы на набор шаблонов
    (см. `matches_any`): тот же результат и на порядок меньше вызовов на дерево.
    """
    if not patterns:
        return None
    rx, owners = _prune_patterns(patterns)
    if rx is None:
        return None
    match = rx.match(to_posix(dir_rel).strip("/"))
    if match is None or not match.lastgroup:
        return None
    return owners[int(match.lastgroup[1:])]


def _prune_patterns(patterns: Sequence[str]) -> tuple[re.Pattern[str] | None, tuple[str, ...]]:
    """Выражение по префиксам шаблонов вида '**/dir/**' (кэш по набору)."""
    key = tuple(patterns)
    cached = _PRUNE_CACHE.get(key)
    if cached is None:
        owners: list[str] = []
        parts: list[str] = []
        for pat in key:
            p = to_posix(pat)
            if not p.endswith("/**"):
                continue
            prefix = p[: -len("/**")]
            if not prefix:
                continue
            parts.append(f"(?P<p{len(owners)}>^{_translate(prefix)}$)")
            owners.append(pat)
        rx = re.compile("|".join(parts)) if parts else None
        cached = (rx, tuple(owners))
        _PRUNE_CACHE[key] = cached
    return cached


# --------------------------------------------------------------------------
# JSON
# --------------------------------------------------------------------------


def dumps(obj: Any, indent: int | None = None) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=indent, sort_keys=False)


def loads(text: str) -> Any:
    return json.loads(text)


def write_json(path: str | Path, obj: Any, indent: int = 2) -> None:
    """Запись JSON в UTF-8 без BOM (NFR-6 / правила проекта).

    ЗАПИСЬ АТОМАРНА: во временный файл рядом и `os.replace`. Замер 23.11.2026
    (`RAGRAF/.work/probe_partial_read.py`): при прямой `write_text` читатель видел
    ПУСТОЙ `catalog.json` — 231 раз из 1058 чтений, потому что файл сначала
    обрезается, потом наполняется. Для реестра это потеря состояния: пустой файл
    читается как `default`, слияние чужих записей пропускается, и корпуса соседа
    исчезают из реестра без единого сообщения (этим объясняется провал
    `tests/test_parallel_index.py` в групповом прогоне 23.11.2026).

    Переименование на Windows может упереться в открытый читателем файл; тогда
    повторяем коротко — замок реестра в это время уже держится.
    """
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    body = dumps(obj, indent=indent) + "\n"
    tmp = p.with_name(f"{p.name}.tmp-{os.getpid()}")
    tmp.write_text(body, encoding="utf-8", newline="\n")
    for attempt in range(6):
        try:
            os.replace(tmp, p)
            return
        except PermissionError:
            # На Windows переименование поверх открытого читателем файла невозможно
            # (дескриптор без FILE_SHARE_DELETE). Ждём коротко: замок реестра уже
            # держится, а читатель открывает файл на миллисекунды.
            if attempt < 5:
                time.sleep(0.05)
    # Читатель с непрерывным циклом (замер 23.11.2026: 1710 чтений на 300 записей)
    # не даёт переименовать вовсе. Тогда пишем на месте: короткое окно частичного
    # файла поглощает терпимое чтение (`read_json` перечитывает), а отказ записи
    # не выдаётся за успех.
    tmp.unlink(missing_ok=True)
    p.write_text(body, encoding="utf-8", newline="\n")


def read_json(path: str | Path, default: Any = None) -> Any:
    """Прочитать JSON. Пустое/недописанное содержимое НЕ считается отсутствием файла.

    Замер 23.11.2026: пока реестр писался прямой `write_text`, читатель видел
    пустой файл (231 раз из 1058 чтений) и принимал его за `default` — то есть
    за «реестра нет». Теперь запись атомарна, но и чтение терпимо к короткому
    окну: пустое содержимое и обрезанный JSON перечитываются, а не превращаются
    в «файла нет». Отсутствующий файл по-прежнему даёт `default` сразу.
    """
    p = Path(path)
    if not p.exists():
        return default
    last: Exception | None = None
    for _attempt in range(6):
        try:
            text = p.read_text(encoding="utf-8")
        except OSError as exc:
            last = exc
            time.sleep(0.02)
            continue
        if not text.strip():
            last = json.JSONDecodeError("пустой файл", text, 0)
            time.sleep(0.02)
            continue
        try:
            return loads(text)
        except json.JSONDecodeError as exc:
            last = exc
            time.sleep(0.02)
    if last is not None:
        raise last
    return default


def write_text(path: str | Path, text: str) -> None:
    """Запись текста в UTF-8 без BOM и без CRLF."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def append_text(path: str | Path, text: str) -> None:
    """Дописывание текста (журнал расхождений) в UTF-8 без CRLF."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


# --------------------------------------------------------------------------
# Прочее
# --------------------------------------------------------------------------


def dir_blocker(path: Path) -> str | None:
    """Почему в каталог нельзя писать: ``None`` — можно.

    Проверка нужна там, где путь известен заранее: иначе sqlite отвечает
    «файла не существует», и человек ищет причину не там (измерено 22.11.2026
    на защищённой папке: `OperationalError: ...control.sqlite не существует`).
    Проверяется именно запись: `mkdir` без исключения ещё не значит, что файл
    создастся (каталог только для чтения, занятый путь, чужая учётная запись).

    Имя пробы — СВОЁ у каждого процесса (pid и случайный хвост). С общим именем два
    одновременных `index` одного корпуса мешали друг другу: один успевал удалить
    пробу раньше, чем второй, и второй получал `FileNotFoundError` — то есть
    исправный каталог объявлялся недоступным. Замер 22.11.2026: прогон 0.13.2
    группой дал на этом 2 провала в `tests/test_parallel_index.py`, одиночно набор
    проходил — гонка видна только под нагрузкой.
    """
    try:
        if path.exists() and not path.is_dir():
            return f"путь занят файлом: {to_posix(path)}"
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return f"каталог не создаётся: {exc}"
    probe = path / f".ragraf-write-probe-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    try:
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as exc:
        return f"каталог недоступен для записи: {exc}"
    return None


def now_iso() -> str:
    """Метка времени для журналов. В идентификаторы НЕ попадает (НФТ-5)."""
    from datetime import datetime

    return datetime.now(UTC).astimezone().isoformat(timespec="seconds")


def parse_iso(stamp: str):
    """Разобрать метку, записанную `now_iso`. None — если формат чужой.

    Возврат — `datetime` с часовым поясом. «Не разобралось» и «ноль» различимы:
    вызывающий обязан назвать причину, а не показывать возраст 0 секунд.
    """
    from datetime import datetime

    text = str(stamp or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def batched(items: Iterable[Any], size: int) -> Iterator[list[Any]]:
    batch: list[Any] = []
    for item in items:
        batch.append(item)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


def count_lines(path: str | Path) -> int:
    """Число строк файла (без чтения в память целиком)."""
    total = 0
    with open(path, "rb") as fh:
        while True:
            block = fh.read(1 << 20)
            if not block:
                break
            total += block.count(b"\n")
    return total


# --------------------------------------------------------------------------
# Похожие имена
# --------------------------------------------------------------------------


def closest_names(needle: str, haystack: Sequence[str], limit: int = 3) -> list[str]:
    """Похожие имена из списка — для подсказок об опечатках и пропусках.

    Зачем: когда агент спрашивает колонку или таблицу, которой нет, бесполезно
    отвечать просто «нет». Нужно указать ближайшие существующие имена — именно
    так на полигоне было бы сразу видно, что вместо AuthorUserID нужен InitiatorID.

    Сравнение без внешних библиотек: сначала совпадение по подстроке (имя целиком
    входит в другое или наоборот), затем расстояние редактирования. Порядок —
    по возрастанию сложности преобразования.
    """
    if not needle:
        return []
    low = str(needle).lower().replace("_", "")
    scored: list[tuple[float, str]] = []
    for candidate in haystack:
        cand = str(candidate)
        cl = cand.lower().replace("_", "")
        if not cl or low == cl:
            continue   # точно такое же имя — не подсказка
        if low in cl or cl in low:
            scored.append((0.5, cand))
            continue
        d = _levenshtein(low, cl)
        ratio = d / max(len(low), len(cl))
        if ratio <= 0.45:
            scored.append((ratio + 1.0, cand))
    scored.sort(key=lambda kv: (kv[0], kv[1].lower()))
    return [name for _, name in scored[: max(1, limit)]]


def _levenshtein(a: str, b: str) -> int:
    """Расстояние редактирования (две строки буфера, память O(min(n,m)))."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def decode_text(data: bytes, path: str | None = None) -> str:
    """Текст файла с определением кодировки (UTF-8/CP1251/UTF-16).

    Единая точка чтения текста: до неё в четырёх местах стояло
    `data.decode("utf-8", errors="replace")`, и файл в CP1251 терял кириллицу
    целиком — поиск по русской строке отвечал «не найдено» на существующее.
    Правила определения и обоснование порогов — в `ragraf/textdec.py`.
    """
    from . import textdec

    return textdec.decode(data, path)[0]


def is_binary(path: str | Path, sniff: int = 8192) -> bool:
    """Признак двоичного файла по NUL-байту в начале."""
    try:
        with open(path, "rb") as fh:
            return b"\x00" in fh.read(sniff)
    except OSError:
        return True


# --------------------------------------------------------------------------
# Запуск внешних программ через cmd.exe
# --------------------------------------------------------------------------
#
# Зачем это здесь, а не рядом с Joern. `.bat`/`.cmd` в Windows исполняет только
# cmd.exe, и cmd РАЗБИРАЕТ командную строку по своим правилам: `&`, `|`, `<`,
# `>`, `^`, `%`, `!` — его метасимволы. Замерено 24.10.2026 на живой .bat-обёртке:
# аргумент `a&b` без пробела разрывал команду на две (код 1, `b` исполнялся как
# отдельная команда), `a^b` доходил как `ab`, `%TEMP%\x` раскрывался в реальный
# путь. Ошибка не видна до запуска и меняет смысл команды, а не падает.
#
# Форма ниже передаёт `&`, `^`, `!` и пробелы дословно. `%` не передаётся ни в
# какой форме: в командной строке cmd его отключить нельзя, поэтому такой путь —
# отказ с причиной, а не тихая подмена значения.

# Символы, с которыми cmd.exe не справиться кавычками.
CMD_UNSAFE = ("%", '"')


class CmdArgumentError(ValueError):
    """Аргумент нельзя передать через cmd.exe без искажения.

    Отдельный тип нужен, чтобы вызывающий отличал «cmd не может передать путь»
    от «программа упала»: первое — деградация с причиной, второе — отказ
    внешней программы.
    """


def cmd_command(cmd: Sequence[str], comspec: str = "cmd.exe") -> str:
    """Собрать командную строку для cmd.exe так, чтобы аргументы дошли целыми.

    Почему не список. Python превращает список в командную строку по правилам
    MSVCRT. Там кавычка внутри аргумента экранируется обратной косой, а cmd
    обратную косую внутри кавычек литералом не считает — аргумент доходил
    искажённым (замерено 24.10.2026).

    Почему внешние кавычки и `/s`. С `/s` cmd снимает первую и последнюю кавычку
    строки и разбирает остаток по кавычкам вокруг аргументов — тогда метасимволы
    внутри кавычек литеральны. `/d` отключает AutoRun из реестра, `/v:off` —
    отложенное раскрытие `!` (иначе `!` в пути съедался бы).
    """
    for part in cmd:
        text = str(part)
        for bad in CMD_UNSAFE:
            if bad in text:
                raise CmdArgumentError(
                    f"путь или аргумент содержит «{bad}», который cmd.exe "
                    f"разбирает неисправимо: {text} — перенесите каталог в путь "
                    f"без «{bad}»; граф свойств кода в таком пути недоступен"
                )
    body = " ".join(f'"{str(part)}"' for part in cmd)
    return f'{comspec} /d /s /v:off /c "{body}"'

# --------------------------------------------------------------------------
# Единый текст отказа
# --------------------------------------------------------------------------
#
# Зачем один помощник. Отказы писались в трёх местах и разными словами, а совет,
# что делать, был только у части ответов и каждый раз формулировался заново.
# Правило: у отказа обязаны быть что не так, почему, ОДНА команда и признак
# «возможно ли это вообще». Виды отказа — закрытый список.
#: Закрытый список видов отказа.
REFUSAL_KINDS: tuple[str, ...] = (
    "no_index",      # индекса нет — нужен первый прогон
    "stale_index",   # индекс отстал от кода
    "no_documents",  # документный слой не построен
    "feature",       # возможность объявлена, но кода нет в сборке
    "edition",       # возможность есть, но издание её не открывает
    "license",       # лицензия недействительна или истекла
    "degraded",      # режим ревизии не позволяет операцию
    "no_data",       # операция возможна, данных в корпусе нет
    "bad_input",     # вход неверен — исправляется вызывающим
    "pin_unaccepted",  # контракт операций не принят человеком (X9)
)

#: Основа команд. Путь к конфигу подставляется, если он известен.
_COMMANDS: dict[str, str] = {
    "no_index": "python tools/ragraf.py -p {arg} index",
    "stale_index": "python tools/ragraf.py -p {arg} ensure",
    "no_documents": "python tools/ragraf.py -p {arg} query doc_status",
    "feature": "python tools/ragraf.py edition",
    "edition": "python tools/ragraf.py edition",
    "license": "python tools/ragraf.py edition",
    "degraded": "python tools/ragraf.py -p {arg} index --cpg",
    # Одна команда на два потребителя — отказ операции и ворота выпуска:
    # подтверждение пина всегда означает одно и то же действие.
    "pin_unaccepted": ("python tools/ragraf.py -p {arg} query contract_pin_approve"
                       " --all-ops --approved-by <кто>"),
}

#: Что не так и почему — по виду отказа.
_TEXT: dict[str, tuple[str, str, bool]] = {
    "no_index": ("индекса у корпуса нет",
                 "операция читает индекс, а он ещё не построен", True),
    "stale_index": ("индекс отстал от кода",
                    "файлы изменились после последней индексации", True),
    "no_documents": ("документный слой не построен",
                     "в индексе нет чанков документов этой ревизии", True),
    "feature": ("возможность объявлена, но её кода нет в этой сборке",
                "сборка неполная: модуль возможности не поставлен", False),
    "edition": ("возможность закрыта изданием",
                "лицензия не открывает эту возможность", True),
    "license": ("лицензия недействительна",
                "подпись не сходится, срок истёк или файл не найден", True),
    "degraded": ("режим ревизии не позволяет операцию",
                 "свойства кода (PDG/DDG) не построены — режим ниже full", True),
    "no_data": ("в корпусе нет данных для этого вопроса",
                "операция выполнена, но искомого в индексе нет", False),
    "bad_input": ("вход неверен",
                  "операция не смогла разобрать аргумент", True),
    "pin_unaccepted": ("контракт операций не принят человеком",
                       "пин не поставлен или разошёлся с описанием", True),
}


def next_action(operation: str, arg: str = "", *, kind: str = "no_index",
                detail: str = "") -> dict[str, object]:
    """Совет к отказу: что не так, почему, одна команда, возможно ли вообще.

    `arg` — путь к конфигу корпуса (или имя проекта), если он известен: без него
    команда остаётся общей, и это названо в `action_note`, а не спрятано.
    """
    if kind not in REFUSAL_KINDS:
        raise ValueError(f"вид отказа {kind!r} вне списка: {', '.join(REFUSAL_KINDS)}")
    problem, why, possible = _TEXT[kind]
    template = _COMMANDS.get(kind, "")
    action = ""
    note = ""
    if template:
        if arg:
            action = template.format(arg=arg)
        else:
            action = template.replace("-p {arg} ", "").format(arg="")
            note = "путь к конфигу не назван: команда дана в общей форме"
    else:
        note = "команды нет: этот отказ исправляется не действием с корпусом"
    return {
        "operation": str(operation or ""),
        "kind": kind,
        "problem": problem if not detail else f"{problem}: {detail}",
        "why": why,
        "action": action,
        "action_note": note,
        "possible": bool(possible),
    }

#: Разделители, по которым идентификатор делится на слова.
_IDENT_SEPS = "_-. /:"


def split_words(name: str) -> list[str]:
    """Разбить идентификатор на слова: `DischargePolicy` -> discharge, policy.

    Зачем в `util`, а не в извлекателе C#. Функция нужна ДВУМ слоям, у которых
    нет ничего общего, кроме этого правила: семантике языка (имя типа и члена)
    и смысловому ключу чанка (`semkey.py`, вход модели эмбеддингов). Копия в
    каждом из них разошлась бы молча — на этом проекте такое уже случалось с
    правилами, продублированными «рядом по смыслу».

    Правило простое и намеренно без словарей: заглавная буква после строчной
    начинает слово, цифры остаются при предыдущем слове, разделители режут.
    `Form1` -> form1, `GET_PORT` -> get, port, `PC_BSL` -> pc, bsl.
    """
    out: list[str] = []
    buf = ""
    prev_lower = False
    for ch in name or "":
        if ch in _IDENT_SEPS:
            if buf:
                out.append(buf)
            buf = ""
            prev_lower = False
            continue
        if ch.isupper() and prev_lower:
            if buf:
                out.append(buf)
            buf = ch
        else:
            buf += ch
        prev_lower = ch.islower() or ch.isdigit()
    if buf:
        out.append(buf)
    return [w.lower() for w in out if w]
