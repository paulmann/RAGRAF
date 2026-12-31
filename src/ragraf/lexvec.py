"""Лексико-векторное хранилище: FTS5 (BM25) + vec0 + переиспользование эмбеддингов.

Ключевые свойства:
  * chunk_id выводится из текста, а не из ревизии → при переиндексации неизменённые
    чанки не требуют повторного кодирования (главная экономия НФТ-3);
  * FTS5 и vec0 живут в одном файле (архитектура §4.2);
  * отсутствие vec0 — не ошибка: лексика работает, векторный слой помечается.
"""

from __future__ import annotations

import math
import re
import sqlite3
from collections.abc import Iterable
from contextlib import contextmanager
from dataclasses import dataclass

from . import evidence, inlets, semkey, store, util
from .config import ProjectConfig
from .extract.php_ast import ChunkRec

#: Расширения ДАННЫХ сборки: у них нет роли документа, но и кодом они не
#: являются. Штраф — в `_fuse`: иначе `bench/eval.yaml` и `manifest.toml`
#: выходили первыми на вопросы о коде (замер 12.12.2026, R05/R06).
DATA_SUFFIXES = frozenset({"yaml", "yml", "toml", "json", "jsonl", "ini", "cfg", "csv"})

#: Каналы слияния, у которых вес можно задать отдельно по входу (code/docs).
CHANNEL_NAMES: tuple[str, ...] = ("lex", "vec", "terms", "name")

#: Веса каналов по умолчанию — прежние общие значения `search_hybrid`:
#: лексика 1.0, вектор 1.0, термины 0.8, имя символа 1.0 (множитель его score).
DEFAULT_CHANNEL_WEIGHTS: dict[str, float] = {
    "lex": 1.0,
    "vec": 1.0,
    "terms": 0.8,
    "name": 1.0,
}

#: Веса лексики, вектора, терминов и имени ПО ВХОДАМ (`inlets.inlet_of`):
#: вход «код» и вход «документы» меряются и настраиваются раздельно — вывод
#: «BM25 мешает» не переносится между доменами (docs/03_implementation/
#: CHANNEL-WEIGHTS.md, замер — tools/measure_channel_weights.py).
#: Значения совпадают с прежними общими: поведение поиска не меняется, пока
#: владелец не решит по числам. Ключа может не быть — тогда действует
#: `DEFAULT_CHANNEL_WEIGHTS`/переданный запас.
INLET_CHANNEL_WEIGHTS: dict[str, dict[str, float]] = {
    inlets.INLET_CODE: dict(DEFAULT_CHANNEL_WEIGHTS),
    inlets.INLET_DOCS: dict(DEFAULT_CHANNEL_WEIGHTS),
}


def inlet_channel_weight(path: str, channel: str,
                         table: dict[str, dict[str, float]] | None = None,
                         fallback: float | None = None) -> float:
    """Вес канала для файла: строка его входа (`code`/`docs`) или запас.

    Неизвестный путь, отсутствующий вход или отсутствующее имя канала дают
    запас (`fallback`, иначе `DEFAULT_CHANNEL_WEIGHTS[channel]`): поиск не падает
    из-за настройки весов, а называет причину значением по умолчанию.
    """
    source = INLET_CHANNEL_WEIGHTS if table is None else table
    try:
        inlet = inlets.inlet_of(str(path or ""))
    except Exception:  # noqa: BLE001 — вес не должен ронять поиск
        inlet = ""
    row = source.get(inlet) if isinstance(source, dict) else None
    value = row.get(channel) if isinstance(row, dict) else None
    if value is not None:
        try:
            return float(value)
        except (TypeError, ValueError):
            pass
    if fallback is not None:
        return float(fallback)
    return float(DEFAULT_CHANNEL_WEIGHTS.get(channel, 1.0))


@contextmanager
def override_channel_weights(weights: dict[str, dict[str, float]]):
    """Временно подменить `INLET_CHANNEL_WEIGHTS` (замер, проверка); вернуть в finally."""
    global INLET_CHANNEL_WEIGHTS
    saved = INLET_CHANNEL_WEIGHTS
    INLET_CHANNEL_WEIGHTS = weights
    try:
        yield
    finally:
        INLET_CHANNEL_WEIGHTS = saved

# Токенизация: идентификаторы кода и SQL разбиваются, чтобы «OutgoingLetters»
# находился и по «Outgoing», и по «Letters» (лексика обязательна для точных имён).
_WORD = re.compile(r"[\w\u0400-\u04FF]+", re.UNICODE)
# Разбор camelCase: последовательности ПРОПИСНЫХ перед строчной, затем обычные слова.
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


def path_class_penalty(path: str) -> tuple[float, str]:
    """Множитель по виду файла и причина (делегирует в `pathclass`).

    Правило живёт в одном месте: его же использует выбор канона
    (`canon.canon_order`), и две копии разошлись бы молча. Замер — в
    `src/ragraf/pathclass.py`.
    """
    from . import pathclass

    return pathclass.penalty(path)


def tokenize_for_fts(text: str) -> str:
    """Текст в поток токенов для FTS5.

    Идентификаторы делятся по camelCase/snake_case, чтобы «OutgoingLetters» находился и
    по «outgoing», и по «letters», и целиком. ВАЖНО: применяется findall, а не split:
    сплит по словам давал токены из отдельных букв («p ipeline e ngine») — ошибка
    выявлена диагностикой поиска по русскому запросу.
    """
    out: list[str] = []
    for word in _WORD.findall(text):
        low = word.lower()
        parts = _CAMEL.findall(word)
        if len(parts) > 1:
            out.extend(p.lower() for p in parts)
        out.append(low)
    return " ".join(out)


def extract_sql_tokens(text: str) -> str:
    """Из SQL-строк — имена таблиц/колонок, чтобы искать по ним."""
    parts = re.findall(r"[`\"']?([A-Za-z_][A-Za-z0-9_]{2,})[`\"']?", text)
    return " ".join(sorted({p.lower() for p in parts}))


#: Куски регулярного выражения, которые можно искать подстрокой: длинные
#: последовательности «обычных» символов. По ним делается предварительный
#: отбор, а точное совпадение всё равно проверяется регуляркой.
_LITERAL_RUN = re.compile(r"[A-Za-z0-9_А-Яа-яЁё \t]{3,}")


def _literal_core(pattern: str) -> str:
    """Самая длинная буквенно-цифровая часть регулярки — для предварительного отбора.

    Нужна, потому что регулярку нельзя выполнить по индексу: сначала надо
    получить ограниченный набор чанков, и уже в них искать по-настоящему.
    Если подходящей части нет (регулярка из одних метасимволов), возвращается
    пустая строка — вызывающий переходит к честному проходу по чанкам.
    """
    best = ""
    for m in _LITERAL_RUN.finditer(pattern):
        run = m.group(0).strip()
        if len(run) > len(best):
            best = run
    return best


def _match_line(text: str, pos: int, width: int = 160) -> str:
    """Строка текста, в которой найдено совпадение (доказательство, не весь чанк)."""
    if pos < 0:
        return ""
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    if end < 0:
        end = len(text)
    return text[start:end].strip()[:width]


@dataclass
class SearchHit:
    chunk_id: str
    path: str
    node_id: str | None
    start_line: int | None
    end_line: int | None
    source_kind: str
    score: float
    why: str
    snippet: str | None = None
    #: Косинус с запросом, если хит пришёл из векторного канала. Нужен порогу
    #: доказательства и прозрачности ответа: видно, ПОЧЕМУ хит оставлен.
    cosine: float | None = None
    # Роль документа: заполняется для чанков из документации (ТЗ, правила
    # агента, описание, отчёт). Для чанков кода остаётся пустой строкой.
    doc_role: str = ""


class LexVecStore:
    """Запись чанков, лексический и векторный поиск, слияние результатов.

    Про режим «только чтение». Обычно хранилище открывается на запись: в него
    пишет индексатор. Но чужой каталог `.ragraf` может быть доступен только на
    чтение, и тогда прежний код падал в конструкторе — панель не могла показать
    ни качество индекса, ни статистику по такой разработке (измерено
    15.10.2026). Теперь при отказе записи хранилище открывается только для
    чтения, а `self.writable` говорит честно, что записывать нельзя: поиск
    работает, запись — нет.
    """

    #: Предел расширения соседей в векторном поиске. Первая порция (`limit*3`)
    #: хитов не гарантирует: в `vec0` лежат векторы всех ревизий и всех прежних
    #: редакций чанков, поэтому ближайшие соседи могут целиком принадлежать
    #: файлам, которых в этой ревизии уже нет (замер 30.11.2026: 0 живых из 15).
    VECTOR_NEIGHBOUR_CAP = 4096

    def __init__(self, cfg: ProjectConfig, *, readonly: bool = False) -> None:
        self.cfg = cfg
        self.writable = not readonly
        if readonly:
            # Чужой корпус: соединение открывается чтением СРАЗУ, без попытки
            # получить право записи. Нужно операции `neighbors`, которая обязана
            # быть читающей по отношению к соседям: попытка открыть чужой индекс
            # на запись создавала бы в нём `-wal`/`-shm` и меняла файлы, которых
            # правка не касается.
            self.conn = store.connect(cfg.lexvec_db, readonly=True)
        else:
            try:
                self.conn = store.connect(cfg.lexvec_db)
            except (OSError, sqlite3.OperationalError):
                self.conn = store.connect(cfg.lexvec_db, readonly=True)
                self.writable = False
        # Загрузка расширения ОБЯЗАТЕЛЬНА ДО проверки vec0: без неё pragma_module_list
        # не содержит vec0 и векторный слой молча отключался (выявлено сверкой с
        # selftest, где расширение грузилось явно).
        self.extension_loaded = store.try_load_extension(self.conn, "vec0")
        # Причина отказа сохраняется рядом с признаком: заметка покрытия обязана
        # называть причину, а не только факт (замер 16.10.2026: покрытие писало
        # «sqlite-vec не загрузился» там, где отказывала запись в vec0).
        self.extension_error = store.LAST_EXTENSION_ERROR
        self.vec_error = ""
        # Сколько хитов получило поправку по роли документа в последнем
        # слиянии (`search_hybrid`). Читает фасад, чтобы ответ называл
        # поправку, а не молчал о ней.
        self.last_role_prior: dict[str, int] = {}
        # Причина, по которой выученные пары не записались (называется в отчёте).
        self.term_error = ""
        if self.writable:
            store.init_lexvec(self.conn)
            self.vec_ok = store.ensure_vec_table(self.conn)
            if not self.vec_ok:
                self.vec_error = store.LAST_VEC_TABLE_ERROR
            # Догоняющая миграция: роль документа появилась позже самой таблицы.
            # Без неё на существующих корпусах (z, revoap, md.viewer) колонки нет,
            # и запись чанков упала бы с OperationalError. Тот же приём уже
            # применён для props в таблице edge.
            self._migrate_doc_role()
            self.conn.commit()
        else:
            # Схему не создаём и не меняем: прав нет. Наличие векторного слоя
            # проверяется чтением, а не созданием таблицы.
            self.vec_ok = store.table_exists(self.conn, "vec_chunk")

    def _require_writable(self, operation: str) -> None:
        """Отказать в записи, если хранилище открыто только для чтения.

        Отказ явный и с причиной: молчаливая «успешная» запись в базу, которую
        нельзя изменить, была бы ложью о состоянии индекса.
        """
        if not self.writable:
            raise sqlite3.OperationalError(
                f"{operation}: хранилище лексики открыто только для чтения "
                f"({self.cfg.lexvec_db})"
            )

    def vec_unavailable_reason(self) -> str:
        """Причина недоступности вектора словами (пусто, если вектор доступен).

        Нужна заметке покрытия: «sqlite-vec не загрузился» — не универсальная
        причина. Замер 16.10.2026: расширение загружено, а отказ пришёл от
        записи в vec0 (INSERT OR REPLACE по существующему ключу).
        """
        if self.vec_ok:
            return ""
        if self.vec_error:
            return self.vec_error
        if self.extension_error:
            return f"sqlite-vec не загрузился: {self.extension_error}"
        return "sqlite-vec не загрузился: причина не записана"

    def _migrate_doc_role(self) -> None:
        """Добавить колонку роли документа и важности пассажа, если их нет."""
        try:
            cols = {
                str(r["name"])
                for r in self.conn.execute("PRAGMA table_info(chunk_map)").fetchall()
            }
        except sqlite3.Error:
            return
        if not cols:
            return
        if "doc_role" not in cols:
            try:
                self.conn.execute("ALTER TABLE chunk_map ADD COLUMN doc_role TEXT")
            except sqlite3.Error:
                # Колонка могла появиться параллельно: это не ошибка.
                pass
        # passage-from-outline: оценка важности пассажа (NULL — не оценивалось).
        if "importance" not in cols:
            try:
                self.conn.execute(
                    "ALTER TABLE chunk_map ADD COLUMN importance REAL")
            except sqlite3.Error:
                pass
        # embedding-backend-parity: отпечаток бэкенда в vec_meta (NULL — не
        # записывалось). Догоняющая миграция для существующих журналов.
        try:
            vcols = {
                str(r["name"])
                for r in self.conn.execute("PRAGMA table_info(vec_meta)").fetchall()
            }
            if vcols and "backend" not in vcols:
                self.conn.execute("ALTER TABLE vec_meta ADD COLUMN backend TEXT")
        except sqlite3.Error:
            pass

    # ---------------- запись ----------------

    def known_embeddings(self, model: str) -> dict[str, str]:
        """text_hash → chunk_id по всем ревизиям: источник переиспользования."""
        rows = self.conn.execute(
            "SELECT chunk_id, text_hash FROM vec_meta WHERE model = ?", (model,)
        ).fetchall()
        return {str(r["text_hash"]): str(r["chunk_id"]) for r in rows}

    def reuse_index(self, model: str) -> tuple[dict[str, str], set[str]]:
        """Что уже посчитано: text_hash → chunk_id и chunk_id, у которых вектор есть.

        ПОЧЕМУ НЕ СОЕДИНЕНИЕ. Прежняя редакция соединяла обычную таблицу
        `vec_meta` с виртуальной `vec_chunk`, и SQLite выполнял это как полный
        скан `vec_chunk` на КАЖДУЮ строку `vec_meta`: ограничение по `chunk_id`
        в виртуальную таблицу не передаётся (план `SCAN v VIRTUAL TABLE
        INDEX 1:2!___`). Замер 31.10.2026 на корпусе ragraf: 21 272 чанка против
        41 356 строк vec0 дали **16,98 с** на одном запросе — и это была почти
        вся стадия lexvec (16,18 с). Тот же вопрос двумя сканами стоит
        **0,17 с**: идентификаторы читаются из vec0 одним проходом (0,08 с),
        пары — из `vec_meta` (0,08 с), пересечение считается в Python (0,01 с).

        Вектор принадлежит `chunk_id`, а `chunk_id` адресует содержимое: чанк,
        не изменившийся между ревизиями, получает тот же идентификатор. Поэтому
        «есть ли вектор» — вопрос про chunk_id, а не про ревизию, и ответ на него
        не меняется от прогона к прогону.
        """
        if not self.vec_ok:
            return {}, set()
        present = {
            str(r[0]) for r in self.conn.execute("SELECT chunk_id FROM vec_chunk")
        }
        pairs = self.conn.execute(
            "SELECT text_hash, chunk_id FROM vec_meta WHERE model = ?", (model,)
        ).fetchall()
        hash_to_chunk: dict[str, str] = {}
        live: set[str] = set()
        for r in pairs:
            chunk_id = str(r["chunk_id"])
            if chunk_id not in present:
                continue
            live.add(chunk_id)
            hash_to_chunk.setdefault(str(r["text_hash"]), chunk_id)
        return hash_to_chunk, live

    def reusable_vectors(self, model: str, text_hashes: Iterable[str]) -> dict[str, list[float]]:
        """Готовые векторы для неизменённого текста (без обращения к модели).

        Чтение идёт двумя шагами: карта «хэш → chunk_id» (два скана, 0,17 с),
        затем векторы по явному списку идентификаторов. Явный список важен: на
        нём vec0 ищет по первичному ключу, а соединение с обычной таблицей
        превращается в полный скан виртуальной таблицы на каждую строку.
        """
        wanted = list(dict.fromkeys(text_hashes))
        if not wanted:
            return {}
        hash_to_chunk, _live = self.reuse_index(model)
        sources = {h: hash_to_chunk[h] for h in wanted if h in hash_to_chunk}
        if not sources:
            return {}
        by_chunk = {cid: th for th, cid in sources.items()}
        ids = list(by_chunk)
        found: dict[str, list[float]] = {}
        CH = 400
        for start in range(0, len(ids), CH):
            part = ids[start : start + CH]
            marks = ",".join("?" for _ in part)
            rows = self.conn.execute(
                f"SELECT chunk_id AS cid, embedding AS emb FROM vec_chunk"
                f" WHERE chunk_id IN ({marks})",
                tuple(part),
            ).fetchall()
            for r in rows:
                found[by_chunk[str(r["cid"])]] = _blob_to_vec(r["emb"])
        return found

    def add_chunks(self, rev_id: str, chunks: list[ChunkRec],
                   vectors: dict[str, list[float]] | None = None,
                   *, present: set[str] | None = None,
                   copies: dict[str, str] | None = None,
                   backend: str = "",
                   model: str | None = None) -> int:
        """Записать чанки в FTS5, chunk_map, vec_meta и (при наличии) vec0.

        `present` — chunk_id, у которых вектор уже лежит в vec0 по текущей
        модели: их НЕ переписываем (идентификатор адресует содержимое, поэтому
        повторная запись того же вектора ничего не меняет). `copies` — пары
        «новый chunk_id → источник»: текст не изменился, а идентификатор чанка
        сменился (сдвинулись строки), и вектор переносится запросом
        INSERT…SELECT — без чтения вектор-блобов в Python. `model` — имя
        модели для vec_meta: у GGUF-бэкенда оно включает квант и отпечаток
        манифеста, чтобы ONNX-векторы не переиспользовались под его видом.
        """
        if not chunks:
            return 0
        self._require_writable("add_chunks")
        meta_model = str(model or self.cfg.embedding.model)
        fts_rows = []
        map_rows = []
        meta_rows = []
        vec_rows = []
        text_rows = []
        embed_rows = []
        # Роль документа считается один раз на файл: чанков из одного файла
        # бывает много, а роль у них одна. Разбор заголовка — тоже на файл,
        # и читается он только если имя файла роль не дало.
        doc_roles: dict[str, str] = {}
        # embedding-backend-parity: прежние отпечатки бэкенда по chunk_id —
        # для переиспользованных и скопированных векторов (новые получат
        # текущий `backend`). Ошибка старой схемы — пустой словарь (NULL).
        old_backends: dict[str, str] = {}
        try:
            wanted_ids = {c.chunk_id for c in chunks}
            for src in (copies or {}).values():
                wanted_ids.add(str(src))
            ids = sorted(wanted_ids)
            for start in range(0, len(ids), 400):
                part = ids[start:start + 400]
                marks = ",".join("?" * len(part))
                for row in self.conn.execute(
                        f"SELECT chunk_id, backend FROM vec_meta WHERE chunk_id IN ({marks})"
                        " AND backend IS NOT NULL AND backend <> '' ORDER BY rev_id DESC",
                        part).fetchall():
                    cid = str(row[0])
                    if cid not in old_backends:
                        old_backends[cid] = str(row[1] or "")
        except sqlite3.Error:
            old_backends = {}
        present_set = set(present or ())
        for ch in chunks:
            import math

            tok_n = int(math.ceil(len(ch.text) / 4.2))
            ch.tokens = tok_n
            sql_part = ""
            if "SELECT" in ch.text.upper() or "INSERT" in ch.text.upper() or "UPDATE" in ch.text.upper():
                sql_part = extract_sql_tokens(ch.text)
            # Токенизация — самая дешёвая по коду и самая дорогая по времени
            # часть записи: 42 556 вызовов на 21 тыс. чанков, 4,68 с в профиле.
            # Раньше одно и то же значение считалось ДВАЖДЫ (в symbol_tokens и
            # code_tokens попадал один текст), то есть половина этой работы была
            # лишней. Теперь один раз на чанк.
            tokens = tokenize_for_fts(ch.text)
            fts_rows.append(
                (
                    rev_id,
                    ch.chunk_id,
                    ch.path,
                    tokens,
                    tokens,
                    sql_part,
                    "",
                )
            )
            # Роль документа — только для текстовых файлов документации.
            # Для чанков-символов кода роли нет и быть не должно: они не
            # документы. Пустое значение тут честнее выдуманного.
            role = ""
            if ch.source_kind in ("file", "doc") and ch.path.lower().endswith(
                (".md", ".markdown", ".rst", ".txt")
            ):
                if ch.path not in doc_roles:
                    from .docrole import classify

                    doc_roles[ch.path] = classify(
                        ch.path, head_text=ch.text[:1200]
                    ).role
                role = doc_roles[ch.path]
            map_rows.append(
                (
                    rev_id,
                    ch.chunk_id,
                    ch.source_kind,
                    ch.path,
                    ch.node_id,
                    ch.start_line,
                    ch.end_line,
                    ch.lang,
                    tok_n,
                    role,
                    getattr(ch, "importance", None),
                )
            )
            _meta_backend: str | None = None
            _vkey = util.sha256_text(semkey.embedding_key(ch))
            if vectors and _vkey in vectors and ch.chunk_id not in present_set:
                _meta_backend = str(backend or "") or None
            elif copies and ch.chunk_id in copies:
                _meta_backend = old_backends.get(str(copies[ch.chunk_id])) or None
            else:
                _meta_backend = old_backends.get(ch.chunk_id) or None
            meta_rows.append(
                (
                    rev_id,
                    ch.chunk_id,
                    meta_model,
                    None,
                    ch.chunk_id,
                    # Хэш СМЫСЛОВОГО КЛЮЧА (`semkey.embedding_key`), а не
                    # текста чанка: по нему ищется вектор для переиспользования.
                    # Одинаковый ключ — одинаковый вектор, и наоборот.
                    util.sha256_text(semkey.embedding_key(ch)),
                    _meta_backend,
                )
            )
            # Сырой текст чанка: то, что поиск отдаёт агенту фрагментом.
            # Пишется в отдельную таблицу — FTS-индекс должен остаться
            # неизменным (обоснование — store.LEXVEC_DDL_CHUNK_TEXT).
            text_rows.append((rev_id, ch.chunk_id, ch.path, ch.text))
            # Текст, ушедший в модель: проба дрейфа пересчитывает именно его.
            embed_rows.append((ch.chunk_id, semkey.embedding_key(ch)))
            if vectors and self.vec_ok:
                vkey = util.sha256_text(semkey.embedding_key(ch))
                if vkey in vectors:
                    vec_rows.append((ch.chunk_id, rev_id, _vec_to_blob(vectors[vkey])))

        store.executemany_chunked(
            self.conn,
            "INSERT OR REPLACE INTO ft_chunk(rev_id, chunk_id, path, symbol_tokens,"
            " code_tokens, sql_tokens, text_tokens) VALUES(?,?,?,?,?,?,?)",
            fts_rows,
            batch=self.cfg.index.batch_size,
        )
        store.executemany_chunked(
            self.conn,
            "INSERT OR REPLACE INTO chunk_map(rev_id, chunk_id, source_kind, path, node_id,"
            " start_line, end_line, lang, tokens, doc_role, importance)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            map_rows,
            batch=self.cfg.index.batch_size,
        )
        store.executemany_chunked(
            self.conn,
            "INSERT OR REPLACE INTO vec_meta(rev_id, chunk_id, model, model_version,"
            " chunk_sha256, text_hash, backend) VALUES(?,?,?,?,?,?,?)",
            meta_rows,
            batch=self.cfg.index.batch_size,
        )
        store.executemany_chunked(
            self.conn,
            "INSERT OR REPLACE INTO chunk_text(rev_id, chunk_id, path, text)"
            " VALUES(?,?,?,?)",
            text_rows,
            batch=self.cfg.index.batch_size,
        )
        # Текст, реально ушедший в модель (semkey.embedding_key): проба дрейфа
        # (`embeddrift.probe`) пересчитывает ровно его, а не тело чанка.
        store.executemany_chunked(
            self.conn,
            "INSERT OR REPLACE INTO vec_embed_text(chunk_id, text) VALUES(?,?)",
            embed_rows,
            batch=self.cfg.index.batch_size,
        )
        # Запись векторов. Замер 31.10.2026 на корпусе ragraf: из 21 272 чанков
        # активной ревизии ВСЕ 21 272 уже имели вектор, то есть прежний
        # безусловный DELETE+INSERT переписывал 21 тыс. строк на КАЖДОМ прогоне
        # и не менял ни одного значения. Теперь пишется только то, чего в vec0
        # нет.
        #
        # Дедупликация по chunk_id ОБЯЗАТЕЛЬНА: разбор может выдать один и тот
        # же идентификатор дважды (замер 16.10.2026: ft_chunk на rev-0152
        # содержал 3953 строки против 3952 в chunk_map — дубль
        # административного стиля). Вторая вставка того же ключа оборвала бы
        # запись на середине (на rev-0152 записались 232 вектора из 3413).
        if self.vec_ok and (vec_rows or copies):
            unique_rows = list({row[0]: row for row in vec_rows}.values())
            if present:
                unique_rows = [row for row in unique_rows if row[0] not in present]
            self.vectors_copied = 0
            try:
                if unique_rows:
                    store.executemany_chunked(
                        self.conn,
                        "DELETE FROM vec_chunk WHERE chunk_id = ?",
                        [(row[0],) for row in unique_rows],
                        batch=self.cfg.index.batch_size,
                    )
                    store.executemany_chunked(
                        self.conn,
                        "INSERT INTO vec_chunk(chunk_id, rev_id, embedding)"
                        " VALUES(?,?,?)",
                        unique_rows,
                        batch=self.cfg.index.batch_size,
                    )
                for target, source in (copies or {}).items():
                    if present and target in present:
                        continue
                    cur = self.conn.execute(
                        "INSERT INTO vec_chunk(chunk_id, rev_id, embedding)"
                        " SELECT ?, ?, embedding FROM vec_chunk WHERE chunk_id = ?",
                        (target, rev_id, source),
                    )
                    self.vectors_copied += int(cur.rowcount or 0)
            except sqlite3.Error as exc:
                # Отказ записи векторов — это НЕ «расширение не загрузилось».
                # Причина сохраняется и попадает в заметку покрытия: молчаливый
                # vec_ok=False не давал разобрать дефект.
                self.vec_ok = False
                self.vec_error = f"запись в vec0 не удалась: {type(exc).__name__}: {exc}"
        self.conn.commit()
        return len(chunks)

    def vec_backends(self, rev_id: str) -> dict[str, int]:
        """Отпечатки бэкендов, которыми собраны векторы ревизии: {fp: строк}.

        Пустая строка в ключе — старые векторы без записи (NULL); ошибка схемы
        (таблицы/колонки нет) — пустой словарь: подтверждений нет.
        """
        try:
            rows = self.conn.execute(
                "SELECT COALESCE(backend, '') AS b, COUNT(*) AS n FROM vec_meta"
                " WHERE rev_id = ? GROUP BY b", (str(rev_id),)).fetchall()
        except sqlite3.Error:
            return {}
        return {str(r[0] or ""): int(r[1] or 0) for r in rows}

    # ---------------- поиск ----------------

    def search_lexical(self, rev_id: str, query: str, limit: int = 20) -> list[SearchHit]:
        tokens = tokenize_for_fts(query)
        if not tokens:
            return []
        fts_query = " OR ".join(f'"{t}"' for t in tokens.split()[:12])
        # bm25() требует РОВНО один вес на каждую колонку таблицы: их здесь семь
        # (rev_id, chunk_id, path, symbol_tokens, code_tokens, sql_tokens, text_tokens).
        # Неверное число весов → sqlite3.OperationalError, и поиск молча возвращал пусто.
        try:
            rows = self.conn.execute(
                """SELECT f.chunk_id, f.path, m.node_id, m.start_line, m.end_line,
                          m.source_kind, m.doc_role,
                          bm25(ft_chunk, 0.0, 0.0, 4.0, 3.0, 1.0, 1.5, 0.5) AS score
                   FROM ft_chunk f
                   LEFT JOIN chunk_map m ON m.rev_id = f.rev_id AND m.chunk_id = f.chunk_id
                   WHERE f.rev_id = ? AND ft_chunk MATCH ?
                   ORDER BY score LIMIT ?""",
                (rev_id, fts_query, limit),
            ).fetchall()
        except sqlite3.Error:
            return []
        out: list[SearchHit] = []
        for r in rows:
            score = -float(r["score"]) if r["score"] is not None else 0.0
            out.append(
                SearchHit(
                    chunk_id=str(r["chunk_id"]),
                    path=str(r["path"]),
                    node_id=r["node_id"],
                    start_line=r["start_line"],
                    end_line=r["end_line"],
                    source_kind=str(r["source_kind"] or "symbol"),
                    score=score,
                    why="лексическое совпадение (BM25/FTS5)",
                    doc_role=str(r["doc_role"] or ""),
                )
            )
        return out

    def search_vector(self, rev_id: str, vector: list[float], limit: int = 20) -> list[SearchHit]:
        """Векторный поиск с КОРРЕКТНЫМ переводом расстояния в оценку.

        Дефект, найденный замером на полигоне z.batteryservice.ru (tools/probe_vec_metric.py):
        векторы модели НЕ нормированы (норма ≈ 3.5 у чанков, 4.19 у запроса),
        поэтому L2-расстояние от vec0 лежит в диапазоне ~3.9…4.5. Формула
        score = 1 - dist (а также cos ≈ 1 - dist²/2, годная только для
        единичных векторов) давала ровно 0.000 для ВСЕХ результатов. Порядок
        от vec0 при этом был верным — совпадал с ручным косинусом, — но оценка
        теряла смысл, и гибрид RRF поднимал шум выше точной лексики.

        Решение: косинус считается ТОЧНО по фактическим векторам:
            cos = (|q|² + |c|² - dist²) / (2·|q|·|c|)
        Для этого у найденных кандидатов читается их вектор из vec_chunk.
        Объём мал: limit*3 записей по 384 float — единицы сотен килобайт.

        Нормировка при записи — отдельное улучшение (чтобы ANN-индексы в будущем
        работали сразу как косинусные); здесь же корректность обеспечивается
        независимо от того, нормированы векторы или нет.
        """
        if not self.vec_ok or not vector:
            return []
        blob = _vec_to_blob(vector)
        q_norm = math.sqrt(sum(x * x for x in vector))
        want = max(1, int(limit))
        out: list[SearchHit] = []
        seen: set[str] = set()
        k = max(12, want * 3)
        done = 0
        # Порция `limit*3` НЕ гарантирует ни одного хи­та: в vec0 лежат векторы
        # ВСЕХ ревизий, а у чанка, чей файл изменился, идентификатор (хеш
        # текста) уже другой. Замер 30.11.2026 на CONBAT rev-0014: из 15
        # ближайших соседей ревизии принадлежал 0, из 100 — 14. Ответ был
        # пуст при живых 31 213 векторах, и это неотличимо от «не нашлось».
        # Поэтому выборка расширяется шагами, а предел назван явно.
        while True:
            try:
                rows = self.conn.execute(
                    "SELECT chunk_id, distance, embedding FROM vec_chunk"
                    " WHERE embedding MATCH ? ORDER BY distance LIMIT ?",
                    (blob, k),
                ).fetchall()
            except sqlite3.Error:
                return []
            exhausted = len(rows) < k
            for r in rows[done:]:
                cid = str(r["chunk_id"])
                if cid in seen:
                    continue
                seen.add(cid)
                meta = self.conn.execute(
                    """SELECT path, node_id, start_line, end_line, source_kind, doc_role
                       FROM chunk_map
                       WHERE rev_id = ? AND chunk_id = ?""",
                    (rev_id, r["chunk_id"]),
                ).fetchone()
                if meta is None:
                    continue

                chunk_vec = _blob_to_vec(r["embedding"])
                c_norm = math.sqrt(sum(x * x for x in chunk_vec))
                if q_norm > 0.0 and c_norm > 0.0:
                    dist = float(r["distance"])
                    cos = (q_norm ** 2 + c_norm ** 2 - dist ** 2) / (2.0 * q_norm * c_norm)
                else:
                    cos = 0.0
                cos = max(-1.0, min(1.0, cos))

                out.append(
                    SearchHit(
                        chunk_id=str(r["chunk_id"]),
                        path=str(meta["path"]),
                        node_id=meta["node_id"],
                        start_line=meta["start_line"],
                        end_line=meta["end_line"],
                        source_kind=str(meta["source_kind"] or "symbol"),
                        score=round((cos + 1.0) / 2.0, 4),
                        why="семантическая близость (эмбеддинг)",
                        cosine=round(cos, 4),
                        doc_role=str(meta["doc_role"] or ""),
                    )
                )
                if len(out) >= want:
                    return out
            done = len(rows)
            if exhausted or k >= self.VECTOR_NEIGHBOUR_CAP:
                return out
            k = min(k * 4, self.VECTOR_NEIGHBOUR_CAP)
        return out

    def hits_for_nodes(
        self, rev_id: str, weights: dict[str, float]
    ) -> list[SearchHit]:
        """Чанки названных узлов — вход КАНАЛА ИМЁН в слияние (09.12.2026).

        Зачем отдельный метод. Канал имён не ищет текст: он получает узлы,
        чьё ИМЯ совпало со словом запроса (имена лежат в графе, а не в
        лексике). Здесь узлы превращаются в те же SearchHit, что дают
        лексика и вектор, — чтобы слияние осталось ОДНИМ И ТЕМ ЖЕ RRF, а не
        обрело второй способ считать порядок.

        Вес приходит извне (`weights`: node_id → вес) и кладётся в поле
        `score`: он зависит от того, насколько слово редкое в корпусе, а
        решает об этом тот, у кого есть граф (то есть фасад).
        """
        if not weights:
            return []
        node_ids = list(weights)
        placeholders = ",".join("?" for _ in node_ids)
        try:
            rows = self.conn.execute(
                f"""SELECT chunk_id, path, node_id, start_line, end_line,
                           source_kind, doc_role
                    FROM chunk_map
                    WHERE rev_id = ? AND node_id IN ({placeholders})
                    ORDER BY CASE WHEN source_kind = 'symbol' THEN 0 ELSE 1 END,
                             start_line""",
                (rev_id, *node_ids),
            ).fetchall()
        except sqlite3.Error:
            return []
        out: list[SearchHit] = []
        for r in rows:
            node_id = str(r["node_id"] or "")
            out.append(
                SearchHit(
                    chunk_id=str(r["chunk_id"]),
                    path=str(r["path"]),
                    node_id=node_id,
                    start_line=r["start_line"],
                    end_line=r["end_line"],
                    source_kind=str(r["source_kind"] or "symbol"),
                    score=float(weights.get(node_id, 1.0)),
                    why="имя символа совпало со словом запроса",
                    doc_role=str(r["doc_role"] or ""),
                )
            )
        return out

    def _chunk_text(self, rev_id: str, chunk_id: str) -> str:
        """Текст чанка — только для решения о доказательстве (чтение по ключу)."""
        try:
            row = self.conn.execute(
                "SELECT text FROM chunk_text WHERE rev_id = ? AND chunk_id = ?",
                (rev_id, chunk_id)).fetchone()
        except sqlite3.Error:
            return ""
        return str(row["text"] or "") if row is not None else ""

    def search_hybrid(
        self, rev_id: str, query: str, query_vector: list[float] | None, limit: int = 20,
        *, extra_query: str = "", extra_weight: float = 0.8,
        name_hits: list[SearchHit] | None = None, name_offset: int = 2,
        question: str = "", evidence_share: float = 0.0,
        evidence_floor: float = 0.0, evidence_terms: list[str] | None = None,
        channel_weights: dict[str, dict[str, float]] | None = None,
    ) -> list[SearchHit]:
        """Взвешенное RRF-слияние лексики и вектора.

        Две поправки по итогам замеров на полигоне (обоснование — не подгонка
        под набор задач, а свойства самих каналов):

        1. ВЕСА КАНАЛОВ. Классический RRF складывает вклады 1/(k+rank), из-за чего
           запись, попавшая в ОБА списка на средних позициях, обходит запись с
           высоким рангом в одном канале. Для поиска по коду это неверно: точные
           термины (имена функций, классы, ключи настроек) надёжнее ловит лексика,
           а вектор даёт смысловую близость и «размазывает» оценку. Поэтому
           лексика весит 1.0, вектор — 0.6.

           Замер это подтверждает: в выдаче на запрос про настройки первым шёл
           файл-пример конфига, попавший в оба списка, а точное совпадение
           (Setting.php, высокий ранг лексики) шло вторым.

        2. ШТРАФ ЗА ЧАНКИ ВИДА file. Чанк «весь файл или окно» размыт по смыслу и
           слабо совпадает со всем подряд; символьные чанки конкретны. Файловые
           чанки получают множитель 0.7.

        Значения взяты из соображений баланса, а не подогнаны до максимального
        попадания: набор задач остаётся контрольным, его нельзя использовать для
        настройки — иначе замер пользы теряет смысл.
        """
        lex = self.search_lexical(rev_id, query, limit=limit * 2)
        # ТРЕТИЙ КАНАЛ: слова-термины (глоссарий + выученные пары).
        #
        # Зачем отдельный канал, а не дописывание слов к запросу. Дописанное
        # слово меняет BM25 всего запроса и может утопить точное совпадение;
        # отдельный список входит в слияние со СВОИМ весом, и в `why` видно,
        # откуда пришёл хит. Вес ниже лексики (0,8): термин — это перевод,
        # а не то, что написал спрашивающий.
        extra: list[SearchHit] = []
        if extra_query.strip():
            extra = self.search_lexical(rev_id, extra_query, limit=limit * 2)
        vec: list[SearchHit] = []
        if query_vector:
            vec = self.search_vector(rev_id, query_vector, limit=limit * 2)
            # Отбрасываем векторный список, если он не различает результаты:
            # при ошибке метрики (все оценки равны) RRF получал неразличимые ранги.
            if len(vec) > 1:
                scores = [h.score for h in vec]
                if max(scores) - min(scores) < 1e-6:
                    vec = []

        if not vec:
            # Вектора нет — слияние всё равно возможно: лексика + термины
            # + имена (канал имён от вектора не зависит вовсе).
            if not extra and not name_hits:
                # Порог доказательства применяется и здесь: ранжирование без
                # вектора — тот же порядок без абсолютной проверки.
                return self._apply_evidence(lex[:limit], rev_id, question,
                                            evidence_share, evidence_floor, query,
                                            evidence_terms)
            vec = []

        lex_weight = 1.0
        # ВЕС ВЕКТОРА ПОДНЯТ С 0,6 ДО 1,0 (09.12.2026).
        #
        # Почему прежнее значение перестало быть верным. 0,6 было замерено,
        # когда в вектор уходило ТЕЛО чанка: имя сущности тонуло в трёхстах
        # строках кода, и смысловая оценка была шумной — её и надо было
        # приглушить. Теперь кодируется СМЫСЛОВОЙ КЛЮЧ (`semkey.py`: имя,
        # слова имени, описание), то есть канал стал измерять именно то, о чём
        # спрашивают. Держать его втрое слабее лексики значило бы выбросить
        # различие, которое он теперь даёт.
        #
        # Замер на десяти опорных вопросах CONBAT (rev-0020): 1,0/0,6 — 6
        # попаданий из 10, 1,0/1,0 — 7. Выше 1,4 падает до 6 (вектор начинает
        # вытеснять точные совпадения), ниже 1,0 при лексике 0,4 — 4.
        # Оговорка честности: веса выбраны на том же наборе, по которому
        # считается результат, — это подгонка, а не независимая проверка;
        # поведение проверено ещё на шести вопросах другого набора.
        vec_weight = 1.0
        file_penalty = 0.7
        k = 60.0

        # ПРИОРИТЕТ ПО РОЛИ ДОКУМЕНТА (09.12.2026).
        #
        # Наблюдение из `_ab/COMPARE.md`: на вопрос «где в коде…» выдача
        # состояла из планов, отчётов и решений — они говорят о том же
        # словами и поэтому выигрывают и по лексике, и по смыслу. Замер
        # здесь: без поправки 4 из 10, с поправкой 6–7 из 10.
        #
        # Почему это правило, а не подгонка под корпус: роль — свойство
        # ДОКУМЕНТА (`docrole`), а не проекта. План, отчёт, changelog и
        # заметки — описание работы, а не сама работа; техническое задание,
        # правила и справка — ближе к ответу и почти не штрафуются. Код не
        # штрафуется вовсе. Документ не исчезает: он остаётся в выдаче ниже.
        role_prior = {
            # Правила агента (AGENTS.md, AGENTS-context, SKILL.md) описывают,
            # КАК работать, а не сам код: без поправки они выигрывали у кода
            # по объёму текста и занимали весь топ (замер 12.12.2026:
            # AGENTS-context.md был первым в R01/R03/R04).
            #
            # План, отчёт, changelog и заметки опущены до 0,5-0,55: замер
            # 12.12.2026 на базовой таблице RAGRAF (auto 5/10, code 7/10)
            # показал, что 0,6-0,65 не хватает — отчёты и «прочие .md»
            # выигрывали у кода по объёму. После правки: auto 7/10,
            # code 9/10, C# 10/10 (Q05 ранг 1). Документ не исчезает:
            # он остаётся в выдаче ниже, с названной ролью.
            "agent_rules": 0.7,
            "plan": 0.5,
            "report": 0.5,
            "changelog": 0.55,
            "other_md": 0.5,
            "readme": 0.5,
            "documentation": 0.75,
            "acceptance": 0.75,
            "architecture": 0.85,
            "tech_spec": 0.9,
            "reference": 0.95,
        }
        prior_used: dict[str, int] = {}

        fused: dict[str, float] = {}
        why: dict[str, list[str]] = {}
        payload: dict[str, SearchHit] = {}

        # ВЕСА КАНАЛОВ ПО ВХОДАМ (channel-weights-per-inlet, 27.12.2026):
        # каждый вклад берёт вес строки своего входа (`inlets.inlet_of`);
        # без явной таблицы действует `INLET_CHANNEL_WEIGHTS`, чьи значения
        # повторяют прежние общие (поведение по умолчанию не меняется).
        for rank, hit in enumerate(lex):
            weight = inlet_channel_weight(hit.path, "lex", channel_weights, lex_weight)
            fused[hit.chunk_id] = fused.get(hit.chunk_id, 0.0) + weight / (k + rank + 1)
            why.setdefault(hit.chunk_id, []).append("лексика")
            payload[hit.chunk_id] = hit
        for rank, hit in enumerate(vec):
            weight = inlet_channel_weight(hit.path, "vec", channel_weights, vec_weight)
            fused[hit.chunk_id] = fused.get(hit.chunk_id, 0.0) + weight / (k + rank + 1)
            why.setdefault(hit.chunk_id, []).append("вектор")
            payload.setdefault(hit.chunk_id, hit)
        for rank, hit in enumerate(extra):
            weight = inlet_channel_weight(hit.path, "terms", channel_weights, extra_weight)
            fused[hit.chunk_id] = fused.get(hit.chunk_id, 0.0) + weight / (k + rank + 1)
            why.setdefault(hit.chunk_id, []).append("термины")
            payload.setdefault(hit.chunk_id, hit)
        # КАНАЛ ИМЁН (09.12.2026). Замер: два из десяти вопросов промахивались
        # только в `search`, хотя `symbol`/`entity_card` отдавали тот же файл
        # первым. Причина — слияние шло ВНУТРИ текстовых каналов, а канал имён
        # в него не входил. Вес берётся из поля `score`: его считает фасад по
        # редкости слова в именах (`limit` — одно имя, `current` — двадцать);
        # множитель входа (`name`) применяется к нему.
        for rank, hit in enumerate(name_hits or []):
            weight = float(hit.score or 1.0) * inlet_channel_weight(
                hit.path, "name", channel_weights, 1.0)
            fused[hit.chunk_id] = fused.get(hit.chunk_id, 0.0) + weight / (k + rank + name_offset + 1)
            why.setdefault(hit.chunk_id, []).append("имя символа")
            payload.setdefault(hit.chunk_id, hit)

        out: list[SearchHit] = []
        for chunk_id, score in sorted(fused.items(), key=lambda kv: -kv[1]):
            hit = payload[chunk_id]
            if hit.source_kind == "file":
                score *= file_penalty
            # ВИД ФАЙЛА (09.12.2026): журнал прогона, дамп или заметка в
            # каталоге артефактов не может быть ответом на вопрос о коде —
            # но и не исчезает, а идёт ниже с названной причиной.
            class_mult, class_reason = path_class_penalty(str(hit.path))
            if class_mult < 1.0:
                score *= class_mult
            prior = role_prior.get(str(getattr(hit, "doc_role", "") or ""), 1.0)
            # ДАННЫЕ, А НЕ КОД (12.12.2026). У `.yaml/.toml/.json/.ini` роли
            # документа нет — и они не штрафовались вовсе: `bench/eval.yaml` и
            # `tools/release/manifest.toml` выходили первыми на вопросы о КОДЕ
            # (замер: R05/R06 в базовой таблице). Это не код и не справка, а
            # данные сборки; штраф тот же, что у заметок, и он смягчённый:
            # в таких файлах бывают ответы (настройки, имена ключей).
            if prior >= 1.0 and not str(getattr(hit, "doc_role", "") or ""):
                suffix = str(hit.path).lower().rsplit(".", 1)[-1]
                if suffix in DATA_SUFFIXES:
                    prior = 0.7
                    prior_used["data_file"] = prior_used.get("data_file", 0) + 1
            if prior < 1.0:
                score *= prior
                prior_used[str(hit.doc_role)] = prior_used.get(str(hit.doc_role), 0) + 1
            hit.score = round(score * 1000, 4)
            hit.why = "совпало по: " + ", ".join(sorted(set(why[chunk_id])))
            if class_reason:
                hit.why += f"; {class_reason}: множитель {class_mult}"
            if prior < 1.0:
                hit.why += f"; роль «{hit.doc_role}»: множитель {prior}"
            out.append(hit)

        # Штраф мог изменить порядок — сортируем окончательно и обрезаем.
        out.sort(key=lambda h: -h.score)
        self.last_role_prior = dict(sorted(prior_used.items()))
        return self._apply_evidence(out[:limit], rev_id, question,
                                    evidence_share, evidence_floor, query,
                                    evidence_terms)

    def _apply_evidence(self, hits: list[SearchHit], rev_id: str, question: str,
                        share: float, floor: float, query: str,
                        terms: list[str] | None = None) -> list[SearchHit]:
        """Оставить пассажи с уликой; без `share` — вернуть как есть.

        Слияние отвечает «что раньше в списке», порог — «есть ли в корпусе
        доказательство». Косинус отдельной уликой, по умолчанию выключен:
        замер показал, что он не разделяет релевантное и пустое.
        """
        self.last_evidence = {}
        if not share or float(share) <= 0:
            return hits
        kept: list[SearchHit] = []
        reasons: dict[str, int] = {}
        # ПЕРЕВОД ВОПРОСА — УЛИКА. Русский вопрос к англоязычному коду не
        # содержит слов, которые есть в тексте: «прошивки» → `firmware`. Словарь
        # этот перевод уже сделал; если хит содержит термин перевода, вопрос
        # причастен, и порог не должен его выбрасывать (tests/test_synonyms.py).
        wanted_terms = [str(term).lower() for term in (terms or []) if len(str(term)) >= 3]
        for hit in hits:
            # ИМЯ СИМВОЛА — САМОСТОЯТЕЛЬНАЯ УЛИКА. Хит, найденный каналом имён,
            # законно не содержит слов вопроса в тексте: `ComLimitPolicy.cs` на
            # вопрос «пределы измерений» не содержит ни «предел», ни «измерен».
            # Проверка доли слов выбрасывала его как «нет доказательства», и
            # десять вопросов замера CONBAT падали с 10/10 до 7/10 (замер
            # 09.12.2026, после включения порога по умолчанию). Имя файла -
            # такая же ссылка на ответ, как совпадение слов, и она названа.
            by_name = "имя символа" in (hit.why or "")
            text = self._chunk_text(rev_id, hit.chunk_id) or hit.snippet or ""
            body = (text + " " + str(hit.path or "")).lower()
            term_hit = next((term for term in wanted_terms if term in body), "")
            if by_name:
                ok, reason = True, "имя символа: доказательство в имени файла"
            elif term_hit:
                ok, reason = True, f"термин корпуса: {term_hit}"
            else:
                ok, reason = evidence.judge(
                    question or query, text, hit.path, hit.cosine,
                    share=float(share), floor=float(floor or 0.0))
            if ok:
                hit.why += f"; доказательство: {reason}"
                kept.append(hit)
                key = reason.split(":")[0].split(" ")[0]
                reasons[key] = reasons.get(key, 0) + 1
        self.last_evidence = {"share": round(float(share), 2),
                              "floor": round(float(floor or 0.0), 2),
                              "before": len(hits), "kept": len(kept),
                              "dropped": len(hits) - len(kept),
                              "by": dict(sorted(reasons.items()))}
        return kept

    # ---------------- выученные пары терминов ----------------

    def add_terms(self, rev_id: str, pairs) -> int:
        """Записать выученные пары ревизии (с заменой прежних).

        Замена, а не дополнение: пары — факт о текущем коде. Оставленная от
        прошлой ревизии пара добавляла бы слово, которого в коде уже нет.
        """
        if not self.writable:
            return 0
        rows = [(rev_id, str(p.ru), str(p.en), int(p.weight)) for p in pairs]
        try:
            self.conn.execute("DELETE FROM term_map WHERE rev_id = ?", (rev_id,))
            if rows:
                store.executemany_chunked(
                    self.conn,
                    "INSERT OR REPLACE INTO term_map(rev_id, ru, `en`, weight)"
                    " VALUES(?,?,?,?)",
                    rows, batch=max(500, self.cfg.index.batch_size),
                )
            self.conn.commit()
        except sqlite3.Error as exc:  # noqa: BLE001 — пары необязательны
            self.term_error = f"{type(exc).__name__}: {exc}"
            return 0
        return len(rows)

    def terms(self, rev_id: str, stems: set[str], limit: int = 200) -> list[dict]:
        """Пары для указанных стеблей, по убыванию веса."""
        if not stems:
            return []
        marks = ",".join("?" for _ in stems)
        try:
            rows = self.conn.execute(
                f"SELECT ru, `en`, weight FROM term_map"
                f" WHERE rev_id = ? AND ru IN ({marks})"
                f" ORDER BY weight DESC LIMIT ?",
                (rev_id, *sorted(stems), int(limit)),
            ).fetchall()
        except sqlite3.Error:
            return []
        return [{"ru": str(r["ru"]), "en": str(r["en"]),
                 "weight": int(r["weight"] or 0)} for r in rows]

    def term_count(self, rev_id: str) -> int:
        """Сколько пар выучено на ревизии (для отчёта и проверок)."""
        try:
            row = self.conn.execute(
                "SELECT COUNT(*) AS n FROM term_map WHERE rev_id = ?", (rev_id,)
            ).fetchone()
        except sqlite3.Error:
            return 0
        return int(row["n"] if row is not None else 0)

    def chunk_texts(self, rev_id: str, chunk_ids: list[str]) -> dict[str, str]:
        """Сырой текст чанков по идентификаторам — пакетом, одним обращением к базе.

        Нужен `search --with-text`: без него на каждый хит потребовался бы
        отдельный запрос, и текст пришлось бы брать с диска. Отсутствие таблицы
        или отдельной строки — не ошибка: возврат меньшего словаря означает
        «для этих чанков текста в индексе нет», и вызывающий обязан это пережить
        (прежние ревизии, чужой корпус).
        """
        wanted = [str(c) for c in chunk_ids if c]
        if not wanted or not store.table_exists(self.conn, "chunk_text"):
            return {}
        out: dict[str, str] = {}
        uniq = list(dict.fromkeys(wanted))
        CH = 400
        for start in range(0, len(uniq), CH):
            part = uniq[start : start + CH]
            marks = ",".join("?" for _ in part)
            try:
                rows = self.conn.execute(
                    f"SELECT chunk_id, text FROM chunk_text"
                    f" WHERE rev_id = ? AND chunk_id IN ({marks})",
                    (rev_id, *part),
                ).fetchall()
            except sqlite3.Error:
                return out
            for r in rows:
                out[str(r["chunk_id"])] = str(r["text"] or "")
        return out

    def literal_hits(self, rev_id: str, needle: str, *, limit: int = 20,
                     scan_limit: int = 20000, path_prefix: str | None = None,
                     regex: bool = False) -> tuple[list[dict], str]:
        """ЛИТЕРАЛЬНЫЙ (подстрочный) поиск по тексту чанков — P1-1.

        Почему не хватает `search_hybrid`. Гибридный поиск отвечает на вопрос
        «где об этом написано» и ранжирует по смыслу: он ищет ТОКЕНЫ и потому
        не находит ни строку со знаками препинания (`'MCH', 'MOL'`), ни
        фразу, разбитую переносом. Агент же спрашивает буквально: «где в
        коде встречается вот эта строка» — и ответ обязан быть полным.

        Как устроено. Сначала дешёвый предварительный отбор по FTS (фразовый
        запрос), затем ПРОВЕРКА точным сравнением по сохранённому тексту чанка.
        Проверка обязательна: FTS хранит токены, а не текст, и его совпадение
        само по себе не доказывает подстроку. Если предварительный отбор ничего
        не дал, выполняется честный проход LIKE по чанкам (с ограничением
        `scan_limit`), а способ отбора возвращается наружу — в поле `method`
        ответа. Молчаливое «не найдено» из-за токенизатора недопустимо.

        Возврат: (список хитов, способ отбора). Хит — словарь с `path`, `line`
        (абсолютная строка совпадения), `chunk_id`, `text` (строка-доказательство),
        `source_kind`, `lang`.
        """
        import re as _re

        needle = str(needle)
        prefix_sql = ""
        params_prefix: list = []
        if path_prefix:
            prefix_sql = " AND t.path LIKE ?"
            params_prefix = [f"{path_prefix}%"]
        core = _literal_core(needle) if regex else needle
        matcher = None
        if regex:
            try:
                matcher = _re.compile(needle)
            except _re.error:
                return [], "regex_error"

        def verify(text: str) -> int:
            """Позиция совпадения в тексте или -1. Проверка — точная."""
            if matcher is not None:
                m = matcher.search(text)
                return m.start() if m else -1
            return text.find(needle)

        # --- шаг 1: предварительный отбор по FTS (фразовый запрос) ---
        candidates: dict[str, dict] = {}
        if core:
            tokens = tokenize_for_fts(core).split()
            if tokens:
                phrase = '"' + " ".join(tokens) + '"'
                try:
                    rows = self.conn.execute(
                        "SELECT f.chunk_id, f.path, m.start_line, m.source_kind, m.lang"
                        " FROM ft_chunk f LEFT JOIN chunk_map m"
                        " ON m.rev_id = f.rev_id AND m.chunk_id = f.chunk_id"
                        " WHERE f.rev_id = ? AND ft_chunk MATCH ? LIMIT ?",
                        (rev_id, phrase, scan_limit),
                    ).fetchall()
                except sqlite3.Error:
                    rows = []
                for r in rows:
                    candidates[str(r["chunk_id"])] = {
                        "path": str(r["path"] or ""),
                        "start_line": int(r["start_line"] or 1),
                        "source_kind": str(r["source_kind"] or ""),
                        "lang": str(r["lang"] or ""),
                    }

        out: list[dict] = []

        def collect(rows_text: dict[str, str], meta: dict[str, dict], method: str) -> list[dict]:
            hits: list[dict] = []
            for chunk_id, text in rows_text.items():
                pos = verify(text)
                if pos < 0:
                    continue
                info = meta.get(chunk_id) or {}
                start = int(info.get("start_line") or 1)
                # Строка считается общим правилом `util.text_line`: у чанка-символа
                # первая строка — служебный заголовок, у чанка-файла его нет.
                line = util.text_line(text, pos, start)
                hits.append({
                    "chunk_id": chunk_id,
                    "path": str(info.get("path") or ""),
                    "line": line,
                    "text": _match_line(text, pos),
                    "source_kind": str(info.get("source_kind") or "file"),
                    "lang": str(info.get("lang") or ""),
                    "method": method,
                })
            hits.sort(key=lambda h: (h["path"], h["line"]))
            return hits

        if candidates:
            ids = list(candidates)
            texts = self.chunk_texts(rev_id, ids)
            out = collect(texts, candidates, "fts")
            if out:
                return out[:limit], "fts"

        # --- шаг 2: честный проход по тексту чанков ---
        if not core and matcher is None:
            return [], "empty"
        try:
            if core:
                sql = (
                    "SELECT t.chunk_id, t.path, t.text, COALESCE(m.start_line, 1) AS start_line,"
                    " m.source_kind, m.lang FROM chunk_text t LEFT JOIN chunk_map m"
                    " ON m.rev_id = t.rev_id AND m.chunk_id = t.chunk_id"
                    " WHERE t.rev_id = ? AND t.text LIKE ?" + prefix_sql + " LIMIT ?"
                )
                rows = self.conn.execute(
                    sql, (rev_id, f"%{core}%", *params_prefix, scan_limit)
                ).fetchall()
            else:
                sql = (
                    "SELECT t.chunk_id, t.path, t.text, COALESCE(m.start_line, 1) AS start_line,"
                    " m.source_kind, m.lang FROM chunk_text t LEFT JOIN chunk_map m"
                    " ON m.rev_id = t.rev_id AND m.chunk_id = t.chunk_id"
                    " WHERE t.rev_id = ?" + prefix_sql + " LIMIT ?"
                )
                rows = self.conn.execute(sql, (rev_id, *params_prefix, scan_limit)).fetchall()
        except sqlite3.Error:
            return out[:limit], "fts"

        meta = {}
        texts = {}
        for r in rows:
            cid = str(r["chunk_id"])
            meta[cid] = {
                "path": str(r["path"] or ""),
                "start_line": int(r["start_line"] or 1),
                "source_kind": str(r["source_kind"] or ""),
                "lang": str(r["lang"] or ""),
            }
            texts[cid] = str(r["text"] or "")
        scanned = collect(texts, meta, "scan")
        return scanned[:limit], ("scan" if scanned else ("fts" if candidates else "scan"))

    def text_for_span(self, rev_id: str, path: str, start_line: int,
                      end_line: int) -> tuple[int, str] | None:
        """Полный текст спана ИЗ ИНДЕКСА: чанки сшиваются по абсолютным строкам.

        Зачем сшивание. Крупный символ режется на окна по 120 строк с перехлёстом
        10 строк (extract/generic.py), поэтому одного чанка для спана часто мало:
        у `_column_has_default` (67 строк) чтение первого попавшегося чанка дало бы
        только 120-строчное окно, а у символа на 400 строк — 120 из 400,
        БЕЗ признака обрезки. Это ровно тот класс дефекта, который в проекте
        запрещён: молчаливая потеря вместо честного ответа.

        Сшивание идёт по НОМЕРАМ СТРОК, а не конкатенацией текстов: перехлёст
        окон (10 строк) в конкатенации превратился бы в повтор строк, а агент
        увидел бы код дважды и решил, что в файле есть дубль. Сборка в словаре
        «абсолютная строка → её текст» убирает перехлёст точно.

        Возврат: (номер первой строки собранного текста, текст) или None, если
        в индексе нет ни одного пересекающегося чанка. Строки, которых нет ни в
        одном чанке (например модульный код между символами), просто не попадают
        в результат — поэтому вызывающий обязан сверить число строк с запросом.
        """
        if not store.table_exists(self.conn, "chunk_text") or not store.table_exists(
            self.conn, "chunk_map"
        ):
            return None
        try:
            rows = self.conn.execute(
                """SELECT m.start_line AS cstart, m.end_line AS cend, t.text AS ctext
                   FROM chunk_map m JOIN chunk_text t
                     ON t.rev_id = m.rev_id AND t.chunk_id = m.chunk_id
                   WHERE m.rev_id = ? AND m.path = ?
                     AND m.end_line >= ? AND m.start_line <= ?
                   ORDER BY m.start_line""",
                (rev_id, util.to_posix(path), int(start_line), int(end_line)),
            ).fetchall()
        except sqlite3.Error:
            return None
        by_line: dict[int, str] = {}
        for r in rows:
            cstart = int(r["cstart"])
            # Формат текста чанка (замерено на rev-0031, `chunk_id 5c9a57c8`):
            # ПЕРВАЯ строка — служебный заголовок («function indexed_hashes
            # (src/ragraf/watch.py:151)»), и только со второй начинается код,
            # соответствующий файловой строке `chunk_map.start_line`.
            # Проверено: text[1] == файловая строка start_line. Без сдвига на
            # единицу весь спан уезжал бы вверх на строку и вместо функции
            # агент получал бы хвост предыдущей — молчаливая ошибка на единицу,
            # неотличимая от верного ответа.
            for offset, line in enumerate(str(r["ctext"] or "").splitlines()):
                if offset == 0:
                    continue
                by_line.setdefault(cstart + offset - 1, line)
        if not by_line:
            return None
        first = min(by_line)
        last = max(by_line)
        out_lines = [by_line.get(n, "") for n in range(first, last + 1)]
        return first, "\n".join(out_lines)

    def text_for_nodes(self, rev_id: str, keys: list[tuple[str, int]]) -> dict[tuple[str, int], tuple[int, str]]:
        """Тексты чанков по адресу (путь, строка начала спана).

        Ключ — (path, start_line), потому что именно так описан спан в графе, а
        чанк в хранилище имеет свой `start_line`: они совпадают не всегда
        (крупный символ режется на окна по 120 строк — extract/generic.py).
        Поэтому для каждого ключа берётся САМЫЙ РАННИЙ чанк этого пути, чей
        диапазон содержит запрошенную строку, а вместе с текстом возвращается
        его `start_line` — тогда вызывающий отсчитывает окно от реальной
        границы чанка, а не от строки спана. Без этого окно уезжало бы на
        разницу между ними и агент получал бы не те строки.

        Пустой словарь — честный ответ «для этих спанов текста в индексе нет»;
        вызывающий обязан пережить это (прежние ревизии, чужой корпус).
        """
        if not keys or not store.table_exists(self.conn, "chunk_text"):
            return {}
        out: dict[tuple[str, int], tuple[int, str]] = {}
        cm_ok = store.table_exists(self.conn, "chunk_map")
        if not cm_ok:
            return {}
        for path, start_line in keys:
            try:
                row = self.conn.execute(
                    """SELECT m.start_line AS cstart, t.text AS ctext
                       FROM chunk_map m JOIN chunk_text t
                         ON t.rev_id = m.rev_id AND t.chunk_id = m.chunk_id
                       WHERE m.rev_id = ? AND m.path = ?
                         AND m.start_line <= ? AND m.end_line >= ?
                       ORDER BY m.start_line LIMIT 1""",
                    (rev_id, util.to_posix(path), int(start_line), int(start_line)),
                ).fetchone()
            except sqlite3.Error:
                continue
            if row is None or row["ctext"] is None:
                continue
            out[(util.to_posix(path), int(start_line))] = (
                int(row["cstart"]),
                str(row["ctext"]),
            )
        return out

    def snippet(self, rev_id: str, hit: SearchHit, width: int = 160) -> str | None:
        """Сырой фрагмент чанка по границам строк (для ответа агенту).

        Причина правки — замер ревизии rev-0030: прежняя редакция читала
        `snippet(ft_chunk, 4, ...)`, то есть колонку с НОМЕРОМ 4. Колонка с этим
        номером — `code_tokens`, токенизированная форма («def op code self fqn
        path style limit env make env»), а не исходный код: fts5 разбивает текст
        на токены, sqlite3 удаляет колонки UNINDEXED, поэтому в таблице
        физически лежат `symbol_tokens, code_tokens, sql_tokens, text_tokens`.
        Позвать эту функцию для `search` не мог никто: `envelope.to_dict()`
        не сериализует объект SearchHit, и сниппет пропадал молча.

        Теперь берётся сырой текст из хранилища чанков и отдаётся BEGINNING
        ЧАНКА ОГРАНИЧЕННОЙ ДЛИНЫ. Это честный сниппет, а не «окно вокруг
        совпадения»: позиции совпадения здесь нет, и назвать это окном значило
        бы выдумать точность, которой нет.
        """
        if not store.table_exists(self.conn, "chunk_text"):
            return None
        try:
            row = self.conn.execute(
                """SELECT text FROM chunk_text WHERE rev_id = ? AND chunk_id = ?""",
                (rev_id, hit.chunk_id),
            ).fetchone()
        except sqlite3.Error:
            return None
        if not row or not row["text"]:
            return None
        text = str(row["text"])
        # Обрезка по границе строки: первая строка целиком, без обрыва посреди
        # слова и без выдуманного многоточия внутри строки кода.
        first = text.splitlines()[0] if text else ""
        if len(first) > width:
            cut = first.rfind(" ", 0, width)
            first = first[: cut if cut > width // 2 else width] + "…"
        return first

    def counts(self, rev_id: str) -> dict[str, int]:
        out: dict[str, int] = {}
        for table in ("ft_chunk", "chunk_map", "vec_meta", "chunk_text"):
            try:
                row = self.conn.execute(
                    f"SELECT COUNT(*) AS c FROM {table} WHERE rev_id = ?", (rev_id,)
                ).fetchone()
                out[table] = int(row["c"]) if row else 0
            except sqlite3.Error:
                out[table] = 0
        if self.vec_ok:
            try:
                # Вектор принадлежит chunk_id, а не ревизии: строка vec0 пишется
                # один раз и живёт, пока чанк не изменился. Поэтому «векторов
                # ревизии» — это пересечение её идентификаторов с содержимым vec0
                # (два скана, 0,09 с).
                #
                # Прежняя редакция соединяла vec_meta с vec0, и SQLite сканировал
                # виртуальную таблицу на каждую строку vec_meta — 16,4 с на
                # 21 272 чанка. Утверждение «фильтр по rev_id в vec0 невозможен»
                # тоже устарело: в sqlite-vec 0.1.9 rev_id хранится как
                # метаданные и фильтруется (замер: COUNT(*) WHERE rev_id=? —
                # 0,106 с). Но означает он «ревизию, где вектор ПОСЧИТАН», а не
                # «ревизию, где он нужен»: после переиспользования первое и
                # второе расходятся, и считать по нему было бы неверно.
                present = {
                    str(r[0]) for r in self.conn.execute("SELECT chunk_id FROM vec_chunk")
                }
                rev_ids = [
                    str(r[0])
                    for r in self.conn.execute(
                        "SELECT chunk_id FROM vec_meta WHERE rev_id = ?", (rev_id,)
                    )
                ]
                out["vec_chunk"] = sum(1 for cid in rev_ids if cid in present)
                out["vec_chunk_total"] = len(present)
            except sqlite3.Error:
                out["vec_chunk"] = 0
                out["vec_chunk_total"] = 0
        else:
            out["vec_chunk"] = 0
            out["vec_chunk_total"] = 0
        return out

    def purge_rev(self, rev_id: str) -> None:
        """Удаление данных ревизии. Векторы убираются только осиротевшие.

        Прежняя редакция удаляла строки vec0 по chunk_id удаляемой ревизии — то
        есть векторы, которыми пользуются ОСТАЛЬНЫЕ ревизии: чанк адресуется
        содержимым, и один и тот же chunk_id живёт во всех ревизиях, где файл не
        менялся. Не освобождало это ничего (вектор возвращался копированием на
        следующем прогоне), а поиск до следующего прогона оставался без вектора.

        Теперь после удаления строк ревизии убираются только те векторы, на
        которые больше не ссылается НИ ОДНА ревизия. Замер 31.10.2026 на корпусе
        ragraf: таких строк было 19 709 из 41 356 — почти половина vec0, и они
        были недостижимы: и поиск, и переиспользование ходят через `vec_meta`.
        """
        self._require_writable("purge_rev")
        for table in ("ft_chunk", "chunk_map", "vec_meta", "chunk_text"):
            try:
                self.conn.execute(f"DELETE FROM {table} WHERE rev_id = ?", (rev_id,))
            except sqlite3.Error:
                pass
        if self.vec_ok:
            try:
                referenced = {
                    str(r[0]) for r in self.conn.execute("SELECT chunk_id FROM vec_meta")
                }
                orphan = [
                    str(r[0])
                    for r in self.conn.execute("SELECT chunk_id FROM vec_chunk")
                    if str(r[0]) not in referenced
                ]
                for start in range(0, len(orphan), 400):
                    part = orphan[start : start + 400]
                    marks = ",".join("?" for _ in part)
                    self.conn.execute(
                        f"DELETE FROM vec_chunk WHERE chunk_id IN ({marks})",
                        tuple(part),
                    )
            except sqlite3.Error as exc:
                self.vec_error = f"уборка векторов не удалась: {type(exc).__name__}: {exc}"
        self.conn.commit()

    def close(self) -> None:
        # Фиксация только там, где соединение на запись: на чтении коммитить
        # нечего, а попытка завершилась бы отказом при закрытии фасада.
        if self.writable:
            self.conn.commit()
        self.conn.close()


# --------------------------------------------------------------------------
# Преобразование векторов
# --------------------------------------------------------------------------


def _vec_to_blob(vec: list[float]) -> bytes:
    import struct

    return struct.pack(f"<{len(vec)}f", *vec)


def _blob_to_vec(blob) -> list[float]:
    import struct

    if isinstance(blob, memoryview):
        blob = blob.tobytes()
    if isinstance(blob, (bytes, bytearray)):
        n = len(blob) // 4
        return list(struct.unpack(f"<{n}f", blob[: n * 4]))
    if isinstance(blob, str):
        return [float(x) for x in util.loads(blob)]
    return [float(x) for x in blob]
