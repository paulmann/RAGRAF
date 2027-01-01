"""Фасад: 17 операций (ФТ-14..ФТ-23) и единый конверт ответа (ФТ-16).

Конверт обязателен для каждого ответа:
    op, index_rev, capability, drift, provenance, limits, result, stale_warnings

Принципы (архитектура §7):
  * агенту НЕ доступен язык запросов к графу — только фиксированные операции (ФТ-15);
  * каждый факт несёт path:line (ФТ-17);
  * impact разделяет доказанные и эвристические связи (ФТ-18);
  * slice отдаёт структуру без тел функций (ФТ-19), тела — только операция code;
  * при отсутствии релевантного результата отдаётся явный «не найдено» + live_read (ФТ-21).
"""

from __future__ import annotations

import hashlib
import json as _json
import os
import re
import sqlite3
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import __version__, analysis, db_marks, store, util
from . import budget as budget_mod
from . import edition as edition_mod
from . import evidence as evidence_mod
from . import formats as formats_mod
from . import pathclass as pathclass_mod
from .config import ProjectConfig
from .embeddings import Embedder
from .lexvec import LexVecStore
from .revisions import ControlStore
from .telemetry import CallRecord, Telemetry, memory_fields, normalize_arg


class IndexNotBuilt(sqlite3.OperationalError):
    """Индекс корпуса ещё не собран — это СОСТОЯНИЕ, а не сбой чтения.

    ПОЧЕМУ ОТДЕЛЬНЫЙ ТИП. `store.connect(readonly=True)` на отсутствующем файле
    базы бросает `sqlite3.OperationalError` с текстом `<путь> не существует`, и
    исключение вылетало прямо из `Facade.__init__` — то есть ДО ветки «индекс не
    создан» в `op_index_status`. Замер 04.11.2026 на корпусе без `.ragraf`:
    `ragraf status` падал кодом 1, а MCP-инструменты отвечали голым именем
    класса (`OperationalError`), потому что общий перехватчик MCP отдавал только
    имя типа. По такому ответу нельзя ни понять, что индекса нет, ни собрать его
    повторно: агент начинал чинить несуществующую поломку.

    ПОЧЕМУ НАСЛЕДНИК `OperationalError`. Существующие обработчики ловят именно
    его (панель, поиск соседей, хранилища). Новый тип, не связанный с прежним,
    сломая бы их молча.
    """


def watch_hashes(cfg: ProjectConfig) -> tuple[str, str, int, dict[str, str]]:
    """Суммы корпуса и конфигурации (обёртка для операций фасада).

    Вынесено отдельной функцией, чтобы фасад не тянул приватные детали модуля
    сторожа: контракт — четыре значения, и он стабилен.
    """
    from .watch import current_hashes

    return current_hashes(cfg)

DEFINED_LIMITS = ["статический анализ; динамика (значения во время выполнения) не покрыта"]

# Порог достоверности рёбер для обходов (callers / callees / impact / slice /
# references / policy_trace): ребро слабее порога в ответ не попадает.
#
# ЗАЧЕМ ПОРОГ (измеренный дефект B5). `callees` отдавал связь на узел-заглушку
# `cwd` с путём ЧУЖОГО файла `tools/ragraf-mcp-http.py:138`. Заглушка внешней
# цели ровно одна на весь корпус (`extract/generic.py:585`), а ключ таблицы
# `node` — `(rev_id, node_id)` и запись идёт `INSERT OR REPLACE`: у общей
# заглушки оставался путь ПОСЛЕДНЕГО файла, который её упомянул. Рёбра на такие
# заглушки пишет извлекатель с достоверностью 0.4 — «цель не объявлена в этом
# файле, имя угадано» (`extract/generic.py:596`). Замер rev-0073: ВСЕ 28 463
# ребра с достоверностью 0.4 ведут на узлы `kind='external'`.
#
# НА КАКОМ ЗАМЕРЕ ВЫБРАНО ЗНАЧЕНИЕ. Распределение `confidence` по рёбрам
# (rev-0070 из задания, подтверждено на живом rev-0073):
#     0.4  derived calls_heuristic — 28 179 (rev-0073: 28 463) ← «имя без файла»
#     0.6  derived calls_heuristic —  1 202 (rev-0073:  1 134) ← один кандидат
#     0.6  derived extends         —     11
#     0.8  derived extends         —      1
#     0.8/0.9/1.0 stated           —  3 222 (rev-0073: 3 291 calls + contains и др.)
# Рёбер 0.5 и 0.7 в графе НЕТ. Значит 0.5 — единственная точка отсечения,
# попадающая в пустоту распределения: она отделяет «выведено по имени, файла
# нет» (0.4) от «выведено по имени с единственным кандидатом или по
# наследованию» (0.6). Порог 0.7 отсекал бы уже и проверенные выводы, порог 0.4
# не отсекал бы ничего.
#
# ЧЕГО ПОРОГ НЕ ТРОГАЕТ. Доказанные рёбра (`provenance='stated'`) не отсекаются
# никогда, даже при низкой достоверности: снять производную связь — снизить шум,
# снять доказанную — потерять факт. Сравнение нестрогое, поэтому привязка к
# методу базового класса с достоверностью 0.5 (`cpg.py`, MRO) остаётся.
#
# ГРАНИЦА ДОВЕРИЯ: `graph_algo.expand` (обход на матрице, раздел 7 паспорта)
# этот порог пока НЕ применяет — совпадение двух исполнителей обхода проверено
# по направлению и списку видов рёбер, а не по достоверности.
MIN_EDGE_CONFIDENCE = 0.5

#: Версия формата снимка `index_status`. Снимок другой версии не отдаётся: в нём нет
#: полей, которые ответ обязан называть (этап 8 добавил `edge_kinds`). Замер 30.10.2026:
#: без версии старый снимок выдавался как свежий и не содержал разбивки по видам рёбер.
#: Версия 4 (12.12.2026): отпечаток `storages` сузился до тяжёлой части (`graph` + `lexvec`),
#: а `control.sqlite` перестал его обесценивать — его изменчивые поля считаются живьём.
#: Старый снимок по новой проверке был бы признан годным и отдал бы прошлые
#: `drift`/`quality.journal`/размер `control`, поэтому версия поднята.
#: Версия 5 (19.12.2026): добавлен блок `inlets` (числа и суммы входов
#: «код»/«документы» активной ревизии); старый снимок без него не отдаётся.
#: Версия 6 (24.12.2026): добавлен блок `cpg` (режим CPG, причина и инициатор
#: отключения, причина понижения покрытия); старый снимок без него не отдаётся.
#: Версия 7 (24.12.2026): добавлен блок `counter_check` (сверка счётчиков
#: ревизии: coverage, edge_kinds, таблицы и rev_history).
#: Версия 8 (27.12.2026): в `inlets.<вход>` добавлена ревизия входа `rev`
#: (code-docs-split, срез 5: две ревизии входа); старый снимок не отдаётся.
STATUS_SNAPSHOT_VERSION = 8

# Срок жизни кэша ответа `catalog` (шаг 0.4 плана). Измерено 23.10.2026:
# полный ответ стоил 242 255 мс, потому что пересчитывал контрольные суммы
# 36 корпусов. За 60 с состав реестра практически не меняется, а любая
# правка файла реестра кэш обесценивает немедленно (сверка mtime).
CATALOG_CACHE_TTL_SEC = 60.0



def edge_floor(value: Any = None) -> float:
    """Порог достоверности связей: из параметра операции либо значение по умолчанию.

    ЗАЧЕМ ПАРАМЕТР (этап 10). Порог 0,5 был зашит в `MIN_EDGE_CONFIDENCE`, и
    агент, не увидевший знакомой связи, не мог отличить «связи нет» от «связь
    отсечена правилом, о котором он не знает». Теперь порог задаётся вызовом
    (`--min-confidence` в CLI, `min_confidence` у операции), а ответ называет
    и значение, и правило: сколько связей отсечено и что доказанные (`stated`)
    не отсекаются ни при каком пороге.

    Значение по умолчанию НЕ МЕНЯЕТСЯ: 0,5 — измеренная граница, и менять её
    можно только замером, а не удобством.
    """
    if value is None:
        return MIN_EDGE_CONFIDENCE
    try:
        threshold = float(value)
    except (TypeError, ValueError):
        raise ValueError(
            f"порог достоверности должен быть числом 0..1, получено {value!r}"
        ) from None
    if not 0.0 <= threshold <= 1.0:
        raise ValueError(
            f"порог достоверности вне диапазона 0..1: {threshold}"
        )
    return threshold


def floor_note(threshold: float, skipped: int) -> str:
    """Строка для ответа: какое правило отсекло сколько связей."""
    source = ("по умолчанию" if threshold == MIN_EDGE_CONFIDENCE
              else "задан параметром min_confidence")
    return (f"порог достоверности {threshold:g} ({source}): отсечено связей "
            f"{skipped}; доказанные связи (stated) не отсекаются ни при каком "
            f"пороге")


def _edge_passes_floor(provenance: Any, confidence: Any,
                       threshold: float | None = None) -> bool:
    """Пропускать ли ребро в обход по достоверности (см. `edge_floor`).

    Правило одно на весь модуль: оно применяется и в SQL обхода (`_bfs`), и на
    выходе операции (`_graph_walk`), чтобы порог не зависел от одной строки SQL
    и не разошёлся между операциями.
    """
    if threshold is None:
        threshold = MIN_EDGE_CONFIDENCE
    if str(provenance or "") == "stated":
        return True
    try:
        return float(confidence or 0.0) >= threshold
    except (TypeError, ValueError):
        # Нечисловая достоверность — не повод выдать связь за проверенную.
        return False


def callers_verdict(stated: int, derived: int, *, cpg_used: bool,
                   name_links: int = 0) -> dict:
    """Можно ли строить утверждение на ответе `callers`/`callees` (W5).

    ЗАМЕР 30.11.2026 (корпус CONBAT): `callers` ответил `stated=0`,
    `derived=20`, достоверность 0,4 — всё в одном ответе. Прочитать это как
    «вызывают 20 мест» можно, но доказать нельзя ни одного: все двадцать —
    вывод по имени, а граф свойств кода не строился. Цена ошибки — не токены,
    а неверный вывод о коде.

    ПОЧЕМУ «ДОКАЗАНО» ТРЕБУЕТ CPG. Разбор деревом видит вызов и имя; что этот
    вызов ведёт ИМЕННО к этому определению, доказывает только граф свойств кода
    (Joern). Поэтому без CPG ответ честно называется выводом, даже когда все
    рёбра помечены `stated`: `stated` здесь — «разбор нашёл обращение», а не
    «связь подтверждена».

    Возвращает словарь с `proven`, `cpg` и `proven_reason` — тремя полями,
    которые видит агент; текст причины не пересказывает числа, а называет
    условие.
    """
    cpg = "used" if cpg_used else "none"
    total = int(stated) + int(derived)
    proven = bool(cpg_used) and int(derived) == 0 and int(name_links) == 0 and total > 0
    if proven:
        reason = "все связи подтверждены графом свойств кода (CPG)"
    elif not cpg_used:
        reason = ("граф свойств кода не строился (CPG нет): связи получены разбором "
                  "и сопоставлением по имени — это вывод, а не доказательство")
    elif int(derived):
        reason = (f"связей по имени {int(derived)} из {total}: вывод по имени не "
                  f"является доказательством; для ответа-доказательства — `--hard`")
    elif int(name_links):
        reason = (f"есть обращения к имени без привязки к определению ({int(name_links)}): "
                  f"связь не доказана")
    else:
        reason = "связей нет: утверждать нечего"
    return {"proven": proven, "cpg": cpg, "proven_reason": reason}


_CYRILLIC_RE = None


#: Слова, которые в ИМЕНИ символа ничего не различают: они встречаются
#: в сотнях имён и потому не годятся как признак. Список закрытый и с
#: причиной: `test`, `form`, `form1` — имена файлов стенда, а не смысл.
_NAME_STOP = frozenset({
    "test", "tests", "form", "form1", "form2", "main", "file", "item",
    "data", "value", "name", "text", "code", "info", "list", "init",
    "helper", "helpers", "base", "common", "util", "utils", "model",
})

#: Предел редкости слова в именах. Счёт идёт по РАЗНЫМ ФАЙЛАМ, а не по узлам:
#: в этом корпусе 45 копий `Form1.cs`, и слово `transposition` встречается
#: в 46 УЗЛАХ при ОДНОМ файле с таким именем. Счёт по узлам отверг бы самое
#: точное слово как «общее» — это измерено 09.12.2026 и было ошибкой первой
#: редакции канала.
_NAME_MAX_FILES = 12

#: Сколько СЛОВ запроса может привести улики из имён. Замер 09.12.2026: канал,
#: берущий все слова, отдаёт восемь имён с полным весом и вытесняет точные
#: лексические совпадения; два слова дают попадание без потери порядка.
_NAME_MAX_WORDS = 2

#: Сколько РАЗНЫХ файлов могут содержать слово в своём имени, чтобы это
#: считалось сильной уликой. Слово limit — один файл, слово report — десяток;
#: разница измерена: второе вытесняет верный ответ с шестого места на девятое.
_NAME_MAX_NAMED_FILES = 3


def _latin_words(text: str) -> list[str]:
    """Латинские слова запроса длиной от 4: их можно искать в именах как есть."""
    import re as _re

    return [w.lower() for w in _re.findall(r"[A-Za-z][A-Za-z0-9_]{3,}", text or "")]


def _name_weight(count: int) -> float:
    """Вес улики по числу РАЗНЫХ ФАЙЛОВ, в именах которых встретилось слово.

    Зачем не константа. `limit` в этом корпусе есть в одном имени
    (`ComLimitPolicy`), `current` — в тридцати. Одинаковый вес означал бы,
    что редкое и общее слово — одна и та же улика, и канал имён вытеснял бы
    точное лексическое совпадение шумом.
    """
    if count <= 2:
        return 1.0
    if count <= 5:
        return 0.8
    return 0.5


def _vector_text(query: str, glossary_words: list[str]) -> str:
    """Текст запроса ДЛЯ МОДЕЛИ: исходный запрос плюс слова глоссария.

    Почему отдельной функцией. Замер 09.12.2026: модель сопоставляет русскую
    фразу с английским ключом слабо (0,44), а ту же фразу со словами перевода —
    заметно лучше; на десяти вопросах это дало 7/10 → 8/10 попаданий. Правило
    маленькое, но проверяемое: `tests/test_glossary_terms.py` сверяет состав
    текста, а эффект — `tools/bench_csharp_queries.py`.

    Слова глоссария, а не выученные пары: вторые тянут лишние термины и
    размывают вектор (замер: ранг 3,2 против 4,1).
    """
    words = [w for w in (glossary_words or []) if w]
    if not words:
        return query
    return f"{query} {' '.join(words)}"


def _has_cyrillic(text: str) -> bool:
    """Есть ли в запросе русские слова (только тогда работает глоссарий).

    Проверка по символам, а не по языку: запрос может быть смешанным
    («политика Discharge»), и тогда перевод нужен именно для русской части.
    """
    global _CYRILLIC_RE
    if _CYRILLIC_RE is None:
        import re as _re

        _CYRILLIC_RE = _re.compile(r"[А-Яа-яЁё]")
    return bool(_CYRILLIC_RE.search(text or ""))


def _snippet_head(raw: str, width: int) -> str:
    """Фрагмент чанка: служебный заголовок плюс первая строка кода, в границах width.

    Формат текста чанка (замерено на rev-0031): строка 0 — заголовок вида
    «function indexed_hashes (src/ragraf/watch.py:151)», строки с 1 — сам код,
    соответствующий `chunk_map.start_line`. Заголовок один давал агенту адрес и вид
    символа, но не содержание: `def f(...)` без тела не отвечает на вопрос
    «тот ли это фрагмент». Заголовок плюс первая строка кода отвечает, и это
    остаётся дешёвым (две строки вместо всего чанка на 1 672 символа).

    Обрезка — по границе слова в пределах первой строки кода: идентификатор,
    разрезанный посередине (`set_te`), агент читает как другое имя.
    """
    lines = raw.splitlines()
    if not lines:
        return ""
    head = lines[0].strip()
    body = next((ln for ln in lines[1:] if ln.strip()), "")
    out = f"{head} — {body.strip()}" if body else head
    if len(out) > width:
        cut = out.rfind(" ", 0, width)
        out = out[: cut if cut > width // 2 else width] + "…"
    return out


def _payload_weight(entry: dict) -> int:
    """Фактическая длина полезной нагрузки ОДНОЙ записи repo_map, в символах.

    Считается тем же сериализатором, которым ответ уходит наружу (UTF-8, без
    экранирования не-ASCII): «символов» на диске и «символов» в ответе — разные
    величины (замер: 4 360 803 байта = 3 389 418 символов, ×1,29 из-за
    кириллицы), и бюджет обязан считаться во вторых, потому что именно они
    попадают в контекст.
    """
    import json as _json

    return len(_json.dumps(entry, ensure_ascii=False))


def _payload_weight_list(entries: list[dict]) -> int:
    """Длина списка записей ровно в том виде, в каком он уходит в ответ.

    Отличие от суммы весов записей — разделители: между записями есть `,`,
    и на 78 файлах это +77 символов. Замер rev-0032: бюджет 6 400 при заявленных
    6 389 и фактических 6 417 — именно из-за непосчитанных разделителей.
    Бюджет, который «почти» соблюдён, не худший случай: агент считает себя
    в пределах лимита, когда уже нет. Поэтому считается целый список.
    """
    import json as _json

    if not entries:
        return 0
    return len(_json.dumps(entries, ensure_ascii=False))


def _span_or_none(path, start_line, end_line, fqn):
    """Спан символа или None, если узла нет в корпусе.

    Замер 28.10.2026: `code --fqn record_fingerprint` падал с
    `TypeError: int() argument must be ... not 'NoneType'` — у имени два узла,
    определение в корпусе и внешняя заглушка (`kind='external'`, `path` пуст,
    границы NULL), а границы приводились к int без проверки. Тело при этом БЫЛО
    доступно: ответ не выдавался вовсе, то есть отказ вместо деградации.

    Поэтому адресуемость проверяется по значениям, а не `try/except`: исключение
    здесь означало бы «данные неверны», а они верны — просто узел внешний.
    """
    if not path:
        return None
    if start_line is None or end_line is None:
        return None
    return (str(path), int(start_line), int(end_line), fqn)


# Закрытые перечни значений параметров: ОДНА точка на весь фасад.
#
# Замер 28.10.2026: `code(style="нет-такого")` молча работал как «по умолчанию»,
# `search(kinds=["code"])` давал тихий ноль при error=None. Клиент выбирает
# поведение параметром, поэтому неизвестное значение — отказ с перечнем, а не
# молчаливое умолчание: иначе опечатка неотличима от «ничего не найдено».
# Перечни совпадают с `choices` CLI там, где они объявлены (`--style`, `--detail`).
OP_CHOICES: dict[tuple[str, str], tuple[str, ...]] = {
    ("code", "style"): ("compact", "signatures"),
    ("code", "source"): ("auto", "index", "disk"),
    ("search", "kinds"): ("symbol", "file", "doc", "db-structure", "db-sample"),
    # Режимы поиска (этап 4). `auto` — прежнее поведение; `docs`/`themes` включают
    # уровень «тема» (возможность doc-graph, издание pro); `code` фильтрует материал.
    ("search", "mode"): ("auto", "code", "docs", "themes"),
    # Dual-level поиск (этап 4): два уровня одним ответом. `local` — только чанки
    # с адресами (работает под любым изданием), `global` — сущности и связи из
    # документного графа, `both` — оба уровня со связями `via_chunk`/`via_entities`.
    ("doc_search_levels", "mode"): ("local", "global", "both"),
    ("impact", "mode"): ("full", "hard", "all"),
    ("slice", "direction"): ("back", "forward"),
    ("repo_map", "detail"): ("normal", "deep", "compact"),
    ("table_usage", "mode"): ("all", "read", "write"),
    ("class_usage", "mode"): ("all", "missing", "unused"),
}


def _column_list(columns) -> list[str]:
    """Колонки из строки или списка — одна точка разбора.

    Замер 28.10.2026: `write_check(table, "No,Status")` разбирал строку посимвольно
    (`list("No,Status")`), и ответ называл 21 «неизвестную колонку» вида `N`, `o`, `,`
    с подсказками «N → Comments». Через MCP это достижимо: `list(str)` даёт то же.
    Строка режется по запятой (как в CLI), элементы списка — тоже: клиент вправе
    передать «a,b».
    """
    if columns is None:
        return []
    raw = [columns] if isinstance(columns, str) else list(columns)
    out: list[str] = []
    for item in raw:
        for part in str(item).split(","):
            name = part.strip()
            if name:
                out.append(name)
    return out


def _require_choice(env, op: str, param: str, value, *, many: bool = False) -> bool:
    """Проверить значение по закрытому перечню; False — ответ уже заполнен отказом.

    Одна функция на все параметры: два расходящихся механизма проверки — это тот же
    дефект, что отсутствие проверки, только позже.
    """
    allowed = OP_CHOICES.get((op, param))
    if allowed is None:
        return True
    # Не задано — значит «все допустимые»: `None` и пустой список не опечатка, и
    # отвергать их значило бы сломать вызов без параметра (замер: `kinds=None`
    # получал отказ «неизвестное значение kinds: None»).
    if value is None or (many and not value):
        return True
    values = list(value) if many and isinstance(value, (list, tuple, set)) else [value]
    unknown = [str(v) for v in values if str(v) not in allowed]
    if not unknown:
        return True
    env.found = False
    env.error = (f"неизвестное значение {param}: {', '.join(unknown)}; "
                 f"допустимо: {', '.join(allowed)}")
    env.extra["allowed"] = list(allowed)
    return False


def _window_overlap(env, spans, start, end):
    """Отобрать спаны, пересекающиеся с окном; пустой отбор — отказ, а не «найдено».

    Окно — ФИЛЬТР ОТБОРА и применяется ДО `limit`: иначе окно, не попавшее в первые
    спаны файла, давало found=True и пустой текст (замер 28.10.2026: `--start 2500
    --end 2510` отдавал спаны 33-41 и 88-101 и ошибку «окно вне спана» в каждом).
    Возвращает (спаны, отказ): при отказе env заполнен причиной и границами чисел.
    """
    if start is None and end is None:
        return spans, False
    lo = int(start) if start is not None else 1
    hi = int(end) if end is not None else 10 ** 9
    if lo > hi:
        # Перевёрнутое окно — не «ничего не найдено», а неверный запрос:
        # причина называется, чтобы клиент не искал дефект в индексе.
        env.found = False
        env.error = f"окно задано наоборот: начало {lo} больше конца {hi}"
        return [], True
    overlapping = [s for s in spans if s[1] <= hi and s[2] >= lo]
    if spans and not overlapping:
        nearest = min(spans, key=lambda s: abs(s[1] - lo))
        env.found = False
        env.error = (f"окно {lo}-{hi} не пересекает ни один спан файла: "
                     f"ближайший {nearest[0]}:{nearest[1]}-{nearest[2]}, "
                     f"всего спанов {len(spans)}")
        env.extra["window"] = {"start": lo, "end": hi}
        env.extra["spans_total"] = len(spans)
        return [], True
    return overlapping, False


def _drop_nested(spans: list[tuple[str, int, int, str | None]]) -> list[tuple[str, int, int, str | None]]:
    """Убрать спаны, ЦЕЛИКОМ вложенные в другой спан (без частичных пересечений).

    Замер rev-0031 на `src/ragraf/facade.py`: 61 спан, из них 50 вложенных —
    51 метод внутри класса-контейнера `Facade`. Сумма строк со вложенными —
    6 482 при файле в 2 264 строки: 51 метод посчитан дважды (как часть класса
    и сам по себе), и именно это давало Σtext = 180 507 при файле 100 354 (×1,80).

    Границы важны: у `to_dict` и `close` конец СПАДАЕТ с концом контейнера
    (`to_dict` 208-227 внутри `Envelope` 194-227; `close` 2549-2552 внутри
    `Facade` 299-2552), поэтому строгое «конец меньше» их пропускал — дубль
    оставался в выдаче. Здесь вложенность считается нестрого (<=), но только
    при РАЗНЫХ границах: два одинаковых спана — не вложенность, а повтор,
    и лишний из них убирается отдельно по порядку следования.
    """
    keep: list[bool] = [True] * len(spans)
    for i, a in enumerate(spans):
        for j, b in enumerate(spans):
            if i == j or not keep[j]:
                continue
            if a[0] != b[0]:
                continue
            same = a[1] == b[1] and a[2] == b[2]
            if same:
                if j < i:
                    keep[j] = False
            elif a[1] <= b[1] and b[2] <= a[2]:
                keep[j] = False
    return [s for s, k in zip(spans, keep, strict=False) if k]

LANG_OF_EXT = {".php": "php", ".md": "markdown", ".sql": "sql"}

# Кэш признака DEFAULT по (ревизия, таблица) и корень корпуса для чтения миграций.
_DEFAULT_CACHE: dict[str, set[str]] = {}
_CURRENT_ROOT: str | None = None


def _parse_array_shapes(docblock: str) -> dict[str, dict]:
    """Разобрать psalm-описания массивов из docblock'а: `array{key:type, key?:type}`.

    Возвращает {имя_параметра: {ключи}} — например для
    `@param array{action:string, user_id?:int} $data` будет
    {'data': {'action': {'type': 'string', 'required': True},
              'user_id': {'type': 'int', 'required': False}}}.

    Знак `?` после имени ключа означает необязательность — именно это отличает
    контракт от простого перечисления. Разбор нужен потому, что сигнатура
    `array $data` для агента бесполезна: она не говорит, какие ключи обязательны.
    """
    import re as _re

    out: dict[str, dict] = {}
    # Один @param на строку; массив может переноситься, поэтому берём многострочно.
    for m in _re.finditer(
        r"@param\s+array\s*\{(?P<body>[^}]*)\}\s*\$(?P<name>[A-Za-z_][A-Za-z0-9_]*)",
        docblock,
        _re.DOTALL,
    ):
        keys: dict[str, dict] = {}
        # Из многострочного docblock в текст попадают ведущие символы комментария
        # ("* from:?string"): без очистки они становятся частью имени ключа.
        raw_body = m.group("body")
        raw_body = raw_body.replace("*", " ")
        body = " ".join(raw_body.split())
        for part in body.split(","):
            part = part.strip()
            if not part or ":" not in part:
                continue
            key, _, typ = part.partition(":")
            key = key.strip()
            optional = key.endswith("?")
            key = key.rstrip("?")
            if not key:
                continue
            keys[key] = {"type": typ.strip() or "mixed", "required": not optional}
        if keys:
            out[m.group("name")] = keys
    return out


#: Ключи, под которыми в ответах лежат СПИСКИ ФАКТОВ.
#:
#: Список пополняется ВМЕСТЕ с новой операцией, и это не формальность:
#: измерено на `search_multi` — ответ с 19 семействами и ссылками `path:line`
#: давал в сводке `usage` НОЛЬ фактов, потому что сборщик знал только старые
#: ключи (`references`, `files`, ...). Ноль фактов у операции, которая отдаёт
#: ссылки, делает метрику эффекта недостоверной — а по ней решают, окупается
#: ли индекс (пункт P2-4 ТЗ).
FACT_LIST_KEYS = (
    "references", "sql_literals", "affected_files", "stated", "derived",
    "files", "symbols", "columns", "steps", "nodes", "edges", "items", "hits",
    "matches", "direct", "indirect",
    # Ответы операций P1: поиск по нескольким запросам, копии, точки входа,
    # мёртвый код. Контейнеры (`queries`, `families`, `groups`) здесь НЕ
    # перечислены: это не факты, а оболочки — обход заходит внутрь них сам
    # и считает `hits`, `members`, `evidence`.
    "members", "member_details", "evidence",
    "referenced_in_text", "referenced_outside_hits", "entrypoints", "refuted",
    "referenced_by", "referenced_by_code", "referenced_by_text",
    # Ответы P2: сверка «код ↔ база» (что не нашлось, что не используется, кто
    # пишет), дифф ревизий (что добавилось/исчезло, кто потерял вызывающих) и
    # заметки. Без этих ключей новая операция снова показывала бы ноль фактов.
    "used_missing", "unused", "name_links", "write_paths", "case_mismatch",
    "changed", "added", "removed", "sources", "dynamic_sql",
)

#: symbol-exact-first-multi-hit (24.12.2026): виды узлов-типов для точного
#: совпадения «по имени типа» (раньше `symbol Cli` отдавал 50 попаданий по
#: вхождению в fqn без приоритета — 34 916 символов на один запрос).
SYMBOL_TYPE_KINDS = ("class", "interface", "trait", "enum", "struct",
                     "record", "union", "type_alias", "module")
#: Сколько попаданий ещё отдаются полными записями; больше — компактный вид
#: (точный элемент полностью, остальные строкой `name — kind — path:line`).
SYMBOL_COMPACT_THRESHOLD = 10
#: Сколько точных элементов в компактном виде остаются полными записями.
SYMBOL_COMPACT_FULL_MAX = 5

#: Отбор чанков для сверки «код ↔ база» (db_cross). Фразовый запрос FTS по
#: ключевым словам SQL: полный проход текста на BWO (101 957 чанков) занимал
#: 41 с и делал операцию непригодной для вопроса «перед тем как писать SQL».
#: Лимит нужен как страховка от корпуса, где SQL встречается в каждом файле:
#: способ отбора и число просмотренных чанков возвращаются в ответе, поэтому
#: усечение видно, а не молчит.
SV_SQL_FTS_QUERY = "from OR insert OR update OR delete OR join"
SV_SQL_CHUNK_LIMIT = 40000
#: Чанк крупнее этого размера в разбор SQL не берётся. Замер на BWO: из 273 МБ
#: текста 71 % приходится на сотню чанков, а три самых больших — 110 МБ, 45 МБ
#: и 35 МБ (выгрузки и минифицированные библиотеки). Разбор их стоит десятки
#: секунд и даёт мусорные имена (`tables`, `country` из демо-данных DataTables),
#: а разработчик такие файлы не правит. Пропуск называется числом в ответе.
SV_SQL_MAX_CHUNK_CHARS = 400_000
#: Бюджет символов на текстовый проход: второя страховка (первая — размер чанка).
SV_SQL_TEXT_BUDGET = 20_000_000


def _collect_fact_items(value, out: list[dict], depth: int = 0) -> None:
    """Собрать словари-факты из вложенного ответа (до четырёх уровней).

    Глубина ограничена: ответы операций вложены не более чем на четыре уровня
    (`families → members → evidence`), а безлимитный обход рискует уйти в
    служебные структуры и посчитать одно и то же дважды.
    """
    if depth > 4:
        return
    if isinstance(value, dict):
        for key, val in value.items():
            if key in FACT_LIST_KEYS and isinstance(val, list):
                # Список фактов: его элементы считаются фактами, и внутрь них
                # обход идёт отдельно — там лежат вложенные ссылки
                # (`members[].evidence[]` с путём и строкой). Повторного счёта
                # не будет: каждый словарь встречается в ответе один раз.
                dicts = [x for x in val if isinstance(x, dict)]
                out.extend(dicts)
                for item in dicts:
                    _collect_fact_items(item, out, depth + 1)
                continue
            if isinstance(val, (dict, list)):
                _collect_fact_items(val, out, depth + 1)
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                out.append(item)
                # Внутрь элемента тоже заходим: у семейства копий ссылки
                # лежат в `members[].evidence[]`, и без этого «фактов 5, со
                # строкой 0» — то есть ссылки есть, а проверить их нельзя.
                _collect_fact_items(item, out, depth + 1)
            elif isinstance(item, (list, dict)):
                _collect_fact_items(item, out, depth + 1)


def _answer_sources(items: list[dict], *, limit: int = 8) -> tuple[list[dict], int]:
    """Ссылки `path:line` для текстового ответа — и полное их число.

    Возврат: (первые `limit` ссылок, сколько их всего). Число нужно отдельно:
    ответ «показаны 8 из 37» честнее, чем молчаливые 8.
    """
    out: list[dict] = []
    seen: set[tuple[str, int]] = set()
    total = 0
    for item in items:
        path = str(item.get("path") or item.get("evidence_path") or "")
        line = item.get("line", item.get("start_line", item.get("evidence_line")))
        if not path:
            continue
        key = (path, int(line or 0))
        total += 1
        if key in seen or len(out) >= limit:
            continue
        seen.add(key)
        out.append({"path": path, "line": int(line or 0),
                    "label": str(item.get("name") or item.get("fqn")
                                 or item.get("kind") or "")})
    return out, total


def _answer_text(title: str, sources: list[dict], total: int, *,
                 notes: list[str] | None = None) -> str:
    """Сформулированный ответ: заголовок, ссылки `файл:строка`, оговорки.

    Почему это отдельный режим, а не украшение. Замер по журналу обращений:
    средний ответ операции — около 1,5 КБ структурного JSON, из которого агент
    всё равно собирает фразу сам. Режим `answer` отдаёт готовую фразу и ссылки,
    укладываясь в 1–2 КБ (требование P2-2 ТЗ), и при этом не теряет
    проверяемости: каждая ссылка — `файл:строка`.
    """
    lines = [f"**{title}**"]
    if not sources:
        lines.append("Ничего не найдено: это ответ индекса, а не отказ операции.")
    for src in sources:
        label = f" — {src['label']}" if src.get("label") else ""
        lines.append(f"- `{src['path']}:{src['line']}`{label}")
    if total > len(sources):
        lines.append(f"…и ещё {total - len(sources)}; полный список — без `answer=true`.")
    for note in notes or []:
        lines.append(f"> {note}")
    return "\n".join(lines)


def summarize_result(data: dict | None) -> tuple[int, int, int]:
    """Сводка по результату операции: (фактов, фактов со строкой, символов).

    Факт — элемент результата, к которому может относиться ссылка на код.
    Фактом со строкой считается тот, у которого есть и путь, и номер строки:
    именно такие ответы агент может проверить по коду, а непроверяемые для нас
    бесполезны (ФТ-17).

    Символы считаются по сериализованному результату: это объём, который агент
    получил из индекса вместо чтения файлов.
    """
    if not data:
        return 0, 0, 0

    try:
        chars = len(_json.dumps(data.get("result"), ensure_ascii=False))
    except Exception:
        chars = 0

    # Разбор результата: либо список фактов, либо словарь с несколькими списками
    # (у impact, table_usage, repo_map факты лежат под разными ключами), либо
    # вложенная структура новых операций (families → members → evidence).
    items: list[dict] = []
    res = data.get("result")
    if isinstance(res, list):
        items = [x for x in res if isinstance(x, dict)]
    elif isinstance(res, dict):
        _collect_fact_items(res, items)

    spans = 0
    for item in items:
        path = item.get("path") or item.get("evidence_path") or item.get("file")
        line = item.get("line", item.get("start_line", item.get("evidence_line")))
        if path and line is not None:
            spans += 1
    return len(items), spans, chars


#: Известные ключи-списки выдачи для `result_hits` (ab-v2-journal-complete).
_HIT_LIST_KEYS = ("hits", "results", "facts", "items", "families", "pairs",
                  "intervals")


def result_hits(data: dict | None) -> int | None:
    """Число элементов выдачи (ab-v2-journal-complete). None — не применимо.

    Результат операции лежит под `result`: список — его длина; словарь —
    длина первого известного списка из `_HIT_LIST_KEYS`. Скаляр, пусто или
    словарь без известного списка — None («не применимо»), а не 0: ноль
    означал бы «выдача пуста» и смешивал бы разные вещи.
    """
    if not isinstance(data, dict):
        return None
    res = data.get("result")
    if isinstance(res, list):
        return len(res)
    if isinstance(res, dict):
        for key in _HIT_LIST_KEYS:
            value = res.get(key)
            if isinstance(value, list):
                return len(value)
    return None


def _count_by(items) -> dict[str, int]:
    """Сколько раз встретилось каждое значение (детерминированный словарь)."""
    out: dict[str, int] = {}
    for it in items:
        key = str(it)
        out[key] = out.get(key, 0) + 1
    return dict(sorted(out.items()))


def _activity_verdict(kn, path: str) -> str:
    """Короткий вердикт о файле: точка входа / рабочий / копия / мёртвый.

    Формулировки намеренно разделяют «достижим» и «есть входящие ссылки»:
    файл может быть достижим только потому, что его подключает другой
    мёртвый файл, и тогда называть его рабочим нельзя.
    """
    if kn.is_entrypoint(path):
        return "точка входа"
    if path in kn.reachable:
        return "достижим из точки входа"
    if kn.incoming(path):
        return "есть входящие ссылки, но из точек входа не достижим"
    return "мёртвый: нет входящих ссылок и достижимости"


@dataclass
class Envelope:
    op: str
    index_rev: str | None
    capability: str
    drift: dict
    provenance: str
    #: Составная ревизия входов `code:rev-N/docs:rev-M` (code-docs-split, срез 6):
    #: `index_rev` остаётся последней запечатанной ревизией — по ней читаются
    #: хранилища; составная показывает, какая ревизия пересобирала каждый вход.
    index_rev_composite: str = ""
    limits: list[str] = field(default_factory=lambda: list(DEFINED_LIMITS))
    result: Any = None
    stale_warnings: list[dict] = field(default_factory=list)
    found: bool = True
    error: str | None = None
    extra: dict = field(default_factory=dict)
    freshness: dict | None = None
    # Издание и его возможности идут рядом с ревизией и режимом: клиент должен
    # видеть, ЧТО ему разрешено, не спрашивая отдельной операции. Набор
    # возможностей — измеренный: возможность без кода в сборке сюда не попадает
    # (см. src/ragraf/edition.py), иначе ответ обещал бы то, чего нет.
    edition: str = ""
    features: list[str] = field(default_factory=list)
    edition_notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        out: dict[str, Any] = {
            "op": self.op,
            "index_rev": self.index_rev,
            "index_rev_composite": self.index_rev_composite,
            "capability": self.capability,
            "edition": self.edition,
            "features": self.features,
            "drift": self.drift,
            # Нет выданных данных — нет источника. Прежде отказ `code` объявлял
            # live (источник конверта), хотя текста не было ни символа; отчёт
            # расходился с фактом (замер 28.10.2026). Правило живёт здесь, а не
            # в операциях, чтобы не появилось второй редакции.
            "provenance": self.provenance if self.found else "none",
            "limits": self.limits,
            "result": self.result,
            "stale_warnings": self.stale_warnings,
            "found": self.found,
        }
        if not self.index_rev_composite:
            out.pop("index_rev_composite", None)
        if self.error:
            out["error"] = self.error
        # Свежесть идёт рядом с ревизией: агент должен одновременно видеть,
        # на какую ревизию опирается ответ и совпадает ли она с кодом сейчас.
        if self.freshness is not None:
            out["freshness"] = self.freshness
        # Пометки слоя изданий печатаются только когда они есть: пустой список
        # в каждом ответе занимал бы место и ничего не сообщал.
        if self.edition_notes:
            out["edition_notes"] = self.edition_notes
        out.update(self.extra)
        return out


def _column_has_default(rev: str, table: str, column: str) -> bool:
    """Есть ли у колонки значение по умолчанию (по тексту SQL-миграций корпуса).

    Признак нужен, чтобы не объявлять обязательными колонки, которым СУБД сама
    подставляет значение (`Deleted DEFAULT 0`, `Status DEFAULT 'draft'`) — иначе
    проверка выдавала бы ложные «обязательные», и агент перестал бы ей доверять.

    Источник — файлы миграций корпуса, а не граф: SQL-текст в графе отдельным
    видом чанков не хранится (в нём только comment и docblock — замерено),
    а подключение к базе запрещено: индексация работает без СУБД.

    Разбор кэшируется по (ревизия, таблица): список колонок одной таблицы
    проверяется за один проход чтения файла.
    """
    key = f"{rev}|{table.lower()}"
    if key in _DEFAULT_CACHE:
        return column.lower() in _DEFAULT_CACHE[key]

    import re as _re
    from pathlib import Path as _Path

    # Карта колонок с DEFAULT по таблице: собирается один раз на таблицу.
    defaults: set[str] = set()
    autoincrement: set[str] = set()
    try:
        cfg_root = _CURRENT_ROOT
        if cfg_root:
            for path in sorted(_Path(cfg_root).glob("migrations/*.sql")):
                text = path.read_text(encoding="utf-8", errors="replace")
                m = _re.search(
                    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"]?"
                    + _re.escape(table) + r"[`\"]?\s*\(",
                    text, _re.IGNORECASE,
                )
                if not m:
                    continue
                # Тело таблицы — до парной закрывающей скобки.
                depth, i = 0, m.end() - 1
                while i < len(text):
                    if text[i] == "(":
                        depth += 1
                    elif text[i] == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    i += 1
                body = text[m.end():i]
                # Признак AUTO_INCREMENT: в разборе миграций колонка с ним
                # не получает ключ PRI (ключ задаётся отдельной строкой
                # `PRIMARY KEY (ID)`), поэтому проверяется текст строки.
                for line in body.splitlines():
                    cm = _re.match(r"\s*[`\"]?([A-Za-z_][A-Za-z0-9_]*)[`\"]?\s", line)
                    if not cm:
                        continue
                    col_name = cm.group(1).lower()
                    if _re.search(r"\bAUTO_INCREMENT\b", line, _re.IGNORECASE):
                        autoincrement.add(col_name)
                    if _re.search(r"\bDEFAULT\b", line, _re.IGNORECASE):
                        defaults.add(col_name)
    except Exception:
        defaults = set()

    # Колонки с AUTO_INCREMENT тоже считаются «заполняемыми СУБД»: их значение
    # генерирует база, и требовать их от агента нельзя (иначе проверка давала бы
    # ложное «обязательная колонка ID не задана» — найдено прогоном).
    _DEFAULT_CACHE[key] = defaults | autoincrement
    return column.lower() in _DEFAULT_CACHE[key]


def rev_pointer_guard(data: dict, active: dict | None) -> dict:
    """Паспорт ревизии (`rev.json`) против ЗАПЕЧАТАННОЙ ревизии хранилища.

    Вынесено в функцию, чтобы правило проверялось без сборки фасада: указатель —
    ускорение и паспорт, а активную ревизию выбирает хранилище (этап 11).
    Замер 31.10.2026: указатель называл `rev-1083`, удалённую ротацией, при
    активной `rev-1087`; фасад отвечал «ревизия без данных: 0 файлов», и чекер
    осматривал ноль рёбер, объявляя находкой пустоту.
    """
    if not active:
        return data
    rev_id = str(active.get("rev_id") or "")
    if not rev_id or str((data or {}).get("rev_id") or "") == rev_id:
        return data
    merged = dict(data or {})
    merged.update({
        "rev_id": rev_id,
        "capability": active.get("capability") or (data or {}).get("capability"),
        "joern_used": bool(active.get("joern_used")),
        "sealed_at": active.get("sealed_at") or (data or {}).get("sealed_at"),
        "pointer_rev_id": str((data or {}).get("rev_id") or ""),
        "pointer_note": ("паспорт rev.json называл другую ревизию; активная "
                         "взята из хранилища"),
    })
    return merged


def _excludes_apply(env, cfg, action: str = "show", dirs: str = "",
                    force: bool = False) -> dict:
    """Тело операции `excludes` — общее для фасада и пути ДО первого индекса."""
    from . import excludes as excludes_mod
    from . import settings as settings_mod

    act = str(action or "show").lower()
    current = excludes_mod.describe(cfg)
    raw = str(dirs or "").strip() or ",".join(current["dirs"] or [])
    try:
        names = excludes_mod.normalize(raw)
    except excludes_mod.ExcludeError as exc:
        env.found = False
        env.error = str(exc)
        return env.to_dict()

    if act in ("show", "impact", "check"):
        data = excludes_mod.impact(cfg, names)
        env.result = {"current": current, "impact": data}
        env.found = True
        env.extra["source"] = "settings"
        env.extra["note"] = (
            "эффект посчитан тем же сканером, что и индексация, при "
            "выключенном профиле: это ответ «что выпадет», а не «что уже "
            "выпало»"
        )
        return env.to_dict()

    if act not in ("apply", "enable", "disable", "add", "remove"):
        env.found = False
        env.error = (f"неизвестное действие {act!r}: допустимы "
                     "show, impact, apply, add, remove, disable")
        return env.to_dict()

    if act == "disable":
        written = settings_mod.write_project_settings(
            cfg.config_path, {"exclude_noisy_enabled": False})
        env.result = {"written": written, "dirs": names}
        env.found = True
        env.extra["next"] = ("профиль выключен: состав корпуса вернулся к "
                             "прежнему, переиндексация не требуется")
        return env.to_dict()

    if act == "remove":
        # Удаление НЕ проверяется на «безопасность»: оно возвращает файлы в
        # индекс, а не выбрасывает их. Отсутствующее имя — факт, а не отказ.
        kept, missing = excludes_mod.remove_name(current["dirs"], raw)
        written = settings_mod.write_project_settings(
            cfg.config_path,
            {"exclude_noisy_enabled": bool(kept),
             "exclude_noisy_dirs": ",".join(kept)},
        )
        env.result = {"written": written, "dirs": kept,
                      "removed": [n for n in names if n not in kept],
                      "missing": missing}
        env.found = True
        env.extra["next"] = (
            "имя убрано из профиля: состав корпуса вырос — переиндексация "
            "вернёт эти файлы в индекс"
        )
        return env.to_dict()

    if act == "add":
        # Добавление — надстройка над текущим набором, а не замена: агент
        # говорит «исключи .tmp», не выясняя сперва, что уже исключено.
        names = excludes_mod.add_name(current["dirs"], raw)

    report = excludes_mod.apply(cfg, cfg.config_path, names,
                                force=bool(force))
    if not report.get("ok"):
        env.result = report.get("impact")
        env.found = False
        env.error = str(report.get("error") or "")
        return env.to_dict()

    env.result = {"written": report.get("written"),
                  "impact": report.get("impact"),
                  "dirs": report.get("dirs"),
                  "forced": report.get("forced")}
    env.found = True
    env.extra["next"] = (
        "настройка записана; состав корпуса изменился, поэтому нужна "
        "переиндексация: ragraf reindex (или check)"
    )
    return env.to_dict()


def excludes_preindex(cfg, *, action: str = "show", dirs: str = "",
                      force: bool = False) -> dict:
    """`excludes` без фасада: настройка исключений работает и до первой сборки.

    Фасад требует собранный индекс (граф + лексика), а настройка исключений
    нужна ДО первой индексации: иначе служебный каталог агента (.ghagent,
    _ab, _work, BASE) попадает в rev-0001 и его приходится исключать уже
    после сборки (замер A/B MD.Viewer.Windows: .ghagent дал 11 markdown в
    первом индексе). Логика та же, что у Facade.op_excludes.
    """
    env = Envelope(op="excludes", index_rev=None, capability="degraded",
                   drift={"files": 0, "symbols": 0, "entries": 0},
                   provenance="settings")
    env.extra["note"] = "индекс ещё не создан: исключения считаются по конфигу и сканеру"
    return _excludes_apply(env, cfg, action=action, dirs=dirs, force=force)

class Facade:
    """Все операции чтения. Индекс не изменяется (ФТ-24)."""

    def __init__(self, cfg: ProjectConfig, tool: str = "unknown",
                 telemetry: bool = True, watch: bool = True,
                 agent: str = "unknown", agent_kind: str = "unknown",
                 task: str = "", token_id: str = "",
                 token_label: str = "",
                 reindex_on_read: bool | None = None,
                 measure_phase: str = "", measure_query: str = "",
                 budget: bool = True) -> None:
        """Фасад операций чтения.

        Параметры `tool` и `agent` РАЗНЫЕ и не заменяют друг друга:
          * `tool` — канал вызова: mcp, cli, admin, dev, selftest;
          * `agent` — имя агента, который работает с RAGRAF
            (например `AutoClaw`, `MD.Viewer`, `RdpAudit`);
          * `agent_kind` — семейство: `autoclaw`, `external` или `internal`.

        Разделение нужно для статистики: владелец хочет видеть как каждого
        агента отдельно, так и все агенты AutoClaw вместе. Раньше поле `tool`
        несло обе роли сразу, и отфильтровать по агенту было невозможно.
        """
        self.cfg = cfg
        self.tool = tool
        self.agent = agent
        self.agent_kind = agent_kind
        # Метка задачи: нужна, чтобы собрать вклад RAGRAF в одну задачу
        # пользователя (см. команду `/RAGRAF` в SagaAI). Если клиент её не задал,
        # берётся активный сеанс гейта: иначе CLI и MCP-вызовы попадали в
        # «(без задачи)», и метрика «доля задач с обращением к индексу» (§3.4)
        # считала бы провал там, где индексом пользовались. В документах корпуса z
        # четыре отчёта подряд фиксируют «инструментов `ragraf_*` в сеансе нет —
        # работал через CLI» — то есть MCP-только метрика показывала бы ноль.
        # `task_source` называет, откуда метка взялась: explicit (аргумент/env),
        # named (task_set для этого корня), session (активный сеанс гейта).
        self.task_source = "explicit" if task else ""
        if not task:
            try:
                from . import gate as gate_mod

                # Порядок: названная задача (клиент её не передаёт — метку задаёт
                # агент вызовом `ragraf_task`), затем активный сеанс гейта.
                _named = gate_mod.state().current_task(str(cfg.root))
                if _named:
                    task = _named
                    self.task_source = "named"
                else:
                    _active = gate_mod.active_task(cfg.root)
                    if _active:
                        task = _active
                        self.task_source = "session"
            except Exception:  # noqa: BLE001 — привязка задачи не имеет права падать
                task = None
        self.task = task
        # TOKEN-ATTRIBUTION-PATCH: выданный доступ, которым пришёл вызов. Пусто — без него
        # (CLI, тесты, прежние записи).
        self.token_id = token_id
        self.token_label = token_label
        # Корень корпуса нужен разбору DEFAULT в миграциях — запоминается на модуль.
        global _CURRENT_ROOT
        _CURRENT_ROOT = str(cfg.root)
        # Проверка стоит ДО открытия хранилищ: иначе исключение уходит раньше,
        # чем операция успевает назвать причину (см. `IndexNotBuilt`).
        _absent = [str(p) for p in (cfg.graph_db, cfg.lexvec_db)
                   if not os.path.exists(p)]
        if _absent:
            # Одна команда в самом исключении: перехвативший его агент не должен
            # угадывать путь к конфигу — он уже известен здесь.
            _advice = util.next_action(
                "index", util.to_posix(getattr(cfg, "config_path", "")),
                kind="no_index", detail="нет файла " + ", ".join(_absent))
            raise IndexNotBuilt("индекс не создан: " + str(
                _advice.get("action") or "запустите индексацию корпуса"))
        self.control = ControlStore(cfg)
        self.graph = store.connect(cfg.graph_db, readonly=True)
        self.lexvec = LexVecStore(cfg)
        # Операции чтения НЕ скачивают модель: только кэш (иначе обычный запрос агента
        # неожиданно тянет сотни мегабайт из сети).
        self.embedder = Embedder(cfg, allow_download=False)
        self._rev_cache: dict[str, Any] | None = None
        # Отпечаток файла ревизии (время правки, размер): по нему видно, что
        # ревизию сменил ДРУГОЙ процесс, — см. `rev_info`.
        self._rev_stat: tuple[int, int] | None = None
        self._drift_cache: dict | None = None
        self._freshness: dict | None = None
        # Когда свежесть проверена последний раз: окно кэша дешёвой проверки.
        # Без него серия вызовов подряд обходила бы дерево корпуса каждый раз.
        self._fresh_checked_at: float = 0.0
        # Кэш центральности графа на ревизию: считается один раз, а не на
        # каждый вызов карты репозитория.
        self._graph_cache: dict[str, Any] | None = None
        self.category = ""
        self.watch_enabled = watch
        # W1 (замер A/B 30.11.2026): ЧТЕНИЕ НЕ ПЕРЕСОБИРАЕТ ИНДЕКС.
        #
        # Прежнее поведение: сторож при каждом читающем вызове мог запустить
        # переиндексацию ДО ответа. На корпусе CONBAT это давало 25,6–36,5 с
        # на `symbol` и девять пересборок за девять минут работы агента —
        # замер и был поставлен, чтобы это увидеть. Теперь по умолчанию сторож
        # только СВЕРЯЕТ суммы и возвращается, а устаревание уходит в ответ
        # полями `stale`/`stale_reason` и в текст. Пересобирает явная команда:
        # `ensure`, `index`, `freshness --force`, `query … --reindex-on-stale`
        # (или `index.read_reindex: true` в конфиге корпуса).
        self.reindex_on_read = bool(
            getattr(getattr(cfg, "index", None), "read_reindex", False)
            if reindex_on_read is None else reindex_on_read
        )
        # Сквозные метки замера (W7): фаза опыта и номер вопроса. Пустые строки —
        # «не замер», а не «пустая метка».
        self.measure_phase = str(measure_phase or "")
        self.measure_query = str(measure_query or "")
        # Кэш карты копий на ревизию: считается один раз (W3).
        self._canon_cache: dict | None = None

        # Сторож контрольных сумм: перед работой сверяется, совпадает ли индекс
        # с кодом, и при расхождении выполняется реиндексация. Требование
        # владельца: агент не должен получать факты о прошлом состоянии кода,
        # не зная об этом. Проверка кэшируется на несколько секунд, поэтому
        # серия вызовов не сканирует корпус каждый раз.
        if self.watch_enabled:
            # Дешёвая сверка по отпечатку, а полная — только если он разошёлся.
            # Иначе создание фасада читало бы весь корпус при каждом запуске.
            self._ensure_fresh()

        # Телеметрия: журнал обращений для замера эффекта от внедрения.
        # Отключается парметром telemetry=False для модельных прогонов тестов,
        # чтобы проверки не засоряли статистику.
        self.telemetry = (
            Telemetry(self.control, tool=tool, agent=agent,
                      agent_kind=agent_kind, task=task,
                      token_id=token_id, token_label=token_label,
                      phase=self.measure_phase, query_id=self.measure_query)
            if telemetry else None
        )
        if self.telemetry is not None:
            self._install_telemetry()
        # Сторож на каждый вызов ставится ВСЕГДА, независимо от журнала: это
        # разные обязанности. Свежесть — гарантия ответа, журнал — статистика.
        self._install_guard()
        # Бюджет ответа — после сторожа и ДО гейта изданий: отказ издания не
        # режется и не считается, а сторож успевает пересобрать индекс до ответа.
        self.budget_enabled = bool(budget)
        if self.budget_enabled:
            self._install_budget()
        # Гейт издания ставится ПОСЛЕДНИМ, то есть оказывается самой внешней
        # обёрткой: операция вне издания не должна ни сверять свежесть, ни
        # попадать в журнал как выполненная.
        self._install_edition_gate()

    def _centrality(self, rev: str) -> dict[str, Any]:
        """Центральность узлов по файлам (PageRank на разрежённой матрице).

        Зачем: архитектура (ARCHITECTURE.md, §7, операция `repo_map`) требует
        ранжировать файлы «по связности и по „центральности“ в графе», а код
        сортировал их только по числу символов. Это разные величины: файл с
        многими мелкими символами обгонял файл, на который опирается вся
        остальная кодовая база.

        Считается лениво и кэшируется на ревизию: граф и результат не меняются
        в пределах ревизии (инвариант ФТ-24), поэтому второй вызов бесплатен.
        Любая ошибка расчёта не роняет операцию: карта репозитория не должна
        становиться недоступной из-за отсутствия torch. В этом случае
        возвращается пустая карта оценок и причина — вызывающая сторона обязана
        сказать об этом в `limits`, а не выдать понижение за норму.
        """
        cached = self._graph_cache
        if cached is not None and cached.get("rev") == rev:
            return cached
        result: dict[str, Any] = {
            "rev": rev, "scores": {}, "scores_ordered": [], "status": None, "error": ""
        }
        try:
            from . import graph_algo

            arrays = graph_algo.load_graph(self.graph, rev)
            scores, compute = graph_algo.pagerank(arrays, self.cfg)
            ordered = graph_algo.centrality_by_file(arrays, scores)
            result["scores"] = dict(ordered)
            result["scores_ordered"] = ordered
            result["status"] = compute.to_dict()
            result["nodes"] = arrays.n
            result["edges"] = arrays.m
        except Exception as exc:  # noqa: BLE001 — карта не должна падать из-за графа
            result["error"] = f"{type(exc).__name__}: {exc}"
        self._graph_cache = result
        return result

    def graph_compute_state(self, compute: bool = False) -> dict[str, Any]:
        """Состояние графового вычислителя — для `index_status`, не для правки.

        Показывает, где считаются графовые алгоритмы и почему (карта, порог
        окупаемости, отсутствие torch), плюс время и объём графа.

        `compute=False` (по умолчанию) НЕ СЧИТАЕТ PageRank и не поднимает torch.
        Причина измерена 06.11.2026: первое вычисление на карте стоит 15–17 с
        (инициализация CUDA-контекста), и эта цена падала на ПЕРВЫЙ вызов
        `index_status` в каждом процессе сервера — ответ 20,3 с там, где
        требуется секунды. Статус обязан называть ПОЛИТИКУ (где будет считаться
        и почему) и ОБЪЁМ, а не результат алгоритма: оценки центральности
        считает `repo_map`, и если они уже есть в этом процессе, они и
        названы (`files_ranked`, `ranked_in_process: true`).
        """
        rev = self.current_rev()
        if not rev:
            return {}
        cached = self._graph_cache
        have_scores = bool(cached is not None and cached.get("rev") == rev)
        if compute or have_scores:
            data = self._centrality(rev)
            out: dict[str, Any] = {
                "nodes": data.get("nodes", 0),
                "edges": data.get("edges", 0),
                "files_ranked": len(data.get("scores") or {}),
                "ranked_in_process": True,
            }
            if data.get("status"):
                out.update(data["status"])
            if data.get("error"):
                out["error"] = data["error"]
            return out

        # Дешёвый путь: только объёмы из хранилища и политика из настроек.
        # Счётчики — SQL по индексу `(rev_id)`, без загрузки графа в память.
        try:
            nodes = int(self.graph.execute(
                "SELECT count(*) FROM node WHERE rev_id = ?", (rev,)).fetchone()[0])
            edges = int(self.graph.execute(
                "SELECT count(*) FROM edge WHERE rev_id = ?", (rev,)).fetchone()[0])
        except Exception:  # noqa: BLE001 — статус не должен падать из-за счётчиков
            nodes = edges = 0
        threshold = int(getattr(self.cfg.index, "graph_gpu_min_nodes", 5000) or 5000)
        enabled = bool(getattr(self.cfg.index, "graph_gpu", False))
        if not enabled:
            planned, notes = "torch-cpu", ["графовый анализ на карте выключен в настройках"]
        elif nodes < threshold:
            planned = "torch-cpu"
            notes = [f"узлов {nodes} меньше порога окупаемости {threshold}: "
                     "считается на процессоре"]
        else:
            planned = "torch-gpu"
            notes = ["узлов не меньше порога: карта будет выбрана при первом вычислении"]
        out = {
            "nodes": nodes,
            "edges": edges,
            "files_ranked": 0,
            "ranked_in_process": False,
            "backend": planned,
            "device": "cuda:0" if planned == "torch-gpu" else "cpu",
            "nodes_threshold": threshold,
            "notes": notes,
            "reason": "оценки центральности в этом процессе не считались: "
                      "их считает repo_map при необходимости",
        }
        return out

    def _install_telemetry(self) -> None:
        """Обернуть ВСЕ операции фасада записью в журнал.

        Сделано обёрткой, а не правкой 17 методов: так нельзя забыть добавить
        запись в новую операцию. Обёртка ничего не меняет в результате и при
        любой своей ошибке возвращает исходный ответ как есть.
        """
        for name in list(vars(type(self))):
            if not name.startswith("op_") or name.startswith("op__"):
                continue
            method = getattr(self, name)
            if not callable(method):
                continue
            setattr(self, name, self._wrap_op(name, method))

    def _wrap_op(self, name: str, method):
        """Обёртка одной операции: замер времени и запись в журнал."""

        def wrapped(*args, **kwargs):
            t0 = time.perf_counter()
            error: str | None = None
            try:
                data = method(*args, **kwargs)
            except Exception as exc:   # ошибка операции пишется в журнал и прокидывается
                error = f"{type(exc).__name__}"
                self._record(name, 0.0, {}, error, args, kwargs)
                self._measure(name, {}, (time.perf_counter() - t0) * 1000.0, error, args, kwargs)
                raise
            elapsed = (time.perf_counter() - t0) * 1000.0
            self._record(name, elapsed, data, None, args, kwargs)
            self._measure(name, data, elapsed, None, args, kwargs)
            return data

        return wrapped

    def _measure(self, name: str, data: dict, elapsed_ms: float,
                 error: str | None, args: tuple, kwargs: dict | None = None) -> None:
        """Дописать запись в журнал замера (W7), если он включён.

        Запись делается ДО возврата ответа: агент, прервавший вывод, всё равно
        оставляет след. Ошибка самой записи не глушится — она попадает в
        stderr, потому что «включил замер и не увидел записей» — это дефект
        инструмента, а не агента.

        measure-args-digest-kwargs (24.12.2026): args_digest считается по
        каноническому JSON args+kwargs (CLI вызывает операции kwargs, и
        прежний args_text из первого позиционного аргумента давал sha256
        пустой строки у 14/50 строк). args_label называет опции для глаза:
        detail=normal; budget_tokens=2000. Вызов без аргументов — явный
        признак no_args.
        """
        try:
            from . import measure as measure_mod

            if not measure_mod.enabled():
                return
            payload = util.dumps(data or {}) if isinstance(data, dict) else str(data or "")
            op = name[3:] if name.startswith("op_") else name
            canonical, label = measure_mod.call_signature(args, kwargs)
            found = bool((data or {}).get("found")) if isinstance(data, dict) else False
            phase_explicit = str(self.measure_phase or "").strip()
            query_explicit = str(self.measure_query or "").strip()
            measure_mod.record(
                op=op, payload=payload, ms=elapsed_ms,
                found=found,
                stale=bool((data or {}).get("stale")) if isinstance(data, dict) else False,
                rev=str((data or {}).get("index_rev") or "") if isinstance(data, dict) else "",
                exit_code=1 if error else 0,
                phase=self.measure_phase, query_id=self.measure_query,
                args_text=args[0] if args and isinstance(args[0], (str, int)) else "",
                args_canonical=canonical, args_label=label,
                phase_source="cli" if phase_explicit else (
                    "env" if measure_mod.context_phase() else "none"),
                query_id_source="cli" if query_explicit else (
                    "env" if measure_mod.context_query() else "none"),
                extra={"error": error} if error else None,
                hits=result_hits(data if isinstance(data, dict) else None),
                accepted=1 if (found and not error) else 0,
            )
        except Exception as exc:  # noqa: BLE001 — но сказать о нём обязательно
            print(f"[ragraf-measure] запись не выполнена: {type(exc).__name__}: {exc}",
                  file=sys.stderr)

    def _install_guard(self) -> None:
        """Обернуть ВСЕ операции серверной проверкой свежести.

        Почему обёртка, а не вызов внутри каждой операции. Требование владельца:
        устаревший индекс не должен попадать в ответ НИКОГДА, и это гарантия
        сервера, а не правило поведения агента, которое можно не выполнить.
        Процесс MCP живёт долго: правка кода в середине сессии до следующего
        явного `ensure` иначе остаётся невидимой, и ответ приходит о прошлом
        состоянии кода (измерено — ради этого и заведён сторож).

        `op_freshness` пропускается: это и есть сама проверка, оборачивать её
        значило бы делать двойную работу.
        """
        for name in list(vars(type(self))):
            if not name.startswith("op_") or name.startswith("op__"):
                continue
            if name == "op_freshness":
                continue
            method = getattr(self, name)
            if not callable(method):
                continue
            setattr(self, name, self._wrap_guard(name, method))

    def _wrap_guard(self, name: str, method):
        """Обёртка одной операции: сверка свежести ПЕРЕД работой.

        После работы пометка устаревания ДОБАВЛЯЕТСЯ в ответ, если сторож
        нашёл расхождение, а пересбор не выполнялся (W1). Это не оформление:
        без пометки ответ по отставшему индексу читается как ответ по коду.
        """

        def wrapped(*args, **kwargs):
            self._ensure_fresh()
            data = method(*args, **kwargs)
            self._mark_stale_answer(data)
            return data

        return wrapped

    def _mark_stale_answer(self, data) -> None:
        """Назвать устаревание в самом ответе: `stale` + `stale_reason`.

        Поля ставятся только когда расхождение есть: `stale: false` в каждом
        ответе превратило бы признак в шум. Список `stale_warnings` не
        дублируется: у операции он уже есть по затронутым путям, здесь —
        общая причина для всего ответа.
        """
        if not isinstance(data, dict) or data.get("stale") is not None:
            return
        fresh = self._freshness or {}
        if not fresh.get("stale"):
            return
        reason = str(fresh.get("note") or fresh.get("warning") or "")
        data["stale"] = True
        data["stale_reason"] = reason or "индекс не совпал с кодом"
        data.setdefault("stale_warnings", [])
        data["stale_warnings"].append({
            "path": "",
            "reason": data["stale_reason"],
            "suggest": ("пересоберите явно: `index`, `ensure` или "
                        "`query … --reindex-on-stale`"),
        })

    # ---------------- издание ----------------

    def operation_names(self) -> list[str]:
        """Операции, объявленные в этой сборке (без префикса `op_`).

        Источник — объявления класса, а не список в данных: иначе «есть в
        сборке» определялось бы тем же файлом, который это утверждает.
        """
        names = {
            name[3:] for name in vars(type(self))
            if name.startswith("op_") and not name.startswith("op__")
        }
        return sorted(names)

    def edition_state(self):
        """Разрешённое издание: считается один раз на фасад.

        `edition_mod.resolve` не поднимает исключений на «нет данных»: он
        возвращает состояние с причиной, и здесь она не подменяется.
        """
        cached = getattr(self, "_edition_cache", None)
        if cached is not None:
            return cached
        state = edition_mod.resolve(operations=self.operation_names())
        self._edition_cache = state
        return state

    def _install_budget(self) -> None:
        """Бюджет ответа: объявленный потолок токенов и видимый расход (answer-budget).

        Обёртка только у пяти операций чтения (`budget.BUDGET_OPS`) и только
        вокруг ответа: она не меняет работу операции, а смотрит на готовый
        конверт. Ошибка учёта токенов не отнимает ответ — причина ложится в
        `limits`, а ответ остаётся целым (деградация с причиной).
        """
        for op in budget_mod.BUDGET_OPS:
            name = f"op_{op}"
            method = getattr(self, name, None)
            if not callable(method):
                continue
            setattr(self, name, self._wrap_budget(name, method))

    def _wrap_budget(self, name: str, method):
        """Обёртка одной операции чтения: поле `budget` и сокращение по рангу."""
        op = name[3:]

        def wrapped(*args, **kwargs):
            data = method(*args, **kwargs)
            try:
                full = bool(kwargs.get("full", False))
                if not full:
                    original = getattr(type(self), name, None)
                    if original is not None:
                        import inspect

                        try:
                            bound = inspect.signature(original).bind_partial(*args, **kwargs)
                            full = bool(bound.arguments.get("full", False))
                        except Exception:  # noqa: BLE001 — не привязалось — считаем по kwargs
                            full = bool(kwargs.get("full", False))
                return budget_mod.apply(op, data, full=full)
            except Exception as exc:  # noqa: BLE001 — бюджет не отнимает ответ
                try:
                    limits = data.setdefault("limits", [])
                    if isinstance(limits, list):
                        limits.append(f"бюджет ответа не посчитан: {type(exc).__name__}: {exc}")
                except Exception:  # noqa: BLE001
                    pass
                return data

        return wrapped

    def _install_edition_gate(self) -> None:
        """Обернуть ВСЕ операции проверкой издания.

        Почему обёртка, а не проверка внутри каждой операции. Требование слоя
        изданий: операция вне издания получает ОТКАЗ С ПРИЧИНОЙ, а не тихо
        работает. Проверка в 40 методах была бы забыта в первом же новом, и
        отказ перестал бы быть гарантией. Здесь же одна точка, и она стоит
        СНАРУЖИ остальных обёрток: отказанная операция не должна даже сверять
        свежесть корпуса (это чтение дерева и, при расхождении, переиндексация).
        """
        for name in list(vars(type(self))):
            if not name.startswith("op_") or name.startswith("op__"):
                continue
            method = getattr(self, name)
            if not callable(method):
                continue
            setattr(self, name, self._wrap_edition(name, method))

    def _wrap_edition(self, name: str, method):
        """Обёртка операции: сначала издание, потом работа (режим — из именованного `mode`: у офлайн-лицензии две стороны, и заявка покупателя не требует платного издания)."""
        def wrapped(*args, **kwargs):
            decision = self.edition_state().decide(
                name[3:], mode=str(kwargs.get("mode") or ""))
            if decision.get("allowed"):
                return method(*args, **kwargs)
            return self._edition_refusal(name, decision)

        return wrapped

    # ---------------- отсутствие модуля возможности ----------------
    #
    # Почему отказ, а не исключение. Платный модуль может не входить в сборку:
    # это отдельная поставка или урезанное издание. Пока импорт стоит ВНЕ try,
    # операция падает ModuleNotFoundError, и клиент получает трассировку вместо
    # «возможности нет в этой сборке» — то есть обещание, которое нельзя
    # проверить. Дефект назван в `enterprise/PRO-TIER.md` §5 и закрыт здесь: отказ
    # идёт ТЕМ ЖЕ конвертом, что у `EditionRefusal`, с разделом `refused`.

    def _feature_module(self, operation: str, module: str, feature: str):
        """Импорт модуля платной возможности: (модуль, None) либо (None, отказ).

        Отличается отсутствие модуля от ошибки внутри него: `ImportError`, у
        которого `name` равно нашему модулю (или пусто), означает «модуля нет в
        сборке»; другое имя означает «нет его зависимости». Второй случай тоже
        отказ, но с названной причиной: «модуль есть, а части не хватает» — не то
        же, что «кода нет вовсе», и скрывать разницу значило бы врать о сборке.
        """
        import importlib

        whole = f"{__package__}.{module}"
        try:
            return importlib.import_module(f".{module}", __package__), None
        except ImportError as exc:
            missing = str(getattr(exc, "name", "") or "")
            if missing in ("", whole):
                absence = f"модуля «{module}.py» нет в этой сборке"
            else:
                absence = (
                    f"в этой сборке нет части «{missing}», без которой модуль "
                    f"«{module}.py» не загружается"
                )
            reason = (
                f"возможность «{feature}» объявлена, но {absence}: операция не "
                f"выполняется. Это состояние сборки, а не ошибка вызова"
            )
            return None, self._feature_refusal(operation, feature, module, reason, exc)

    def _feature_refusal(self, operation: str, feature: str, module: str,
                         reason: str, error: BaseException) -> dict:
        """Конверт отказа «возможности нет в сборке» — как у отказа по изданию."""
        env = self.make_env(operation)
        env.found = False
        env.error = f"FeatureUnavailable: {reason}"
        env.extra["refused"] = {
            "reason": reason,
            "operation": operation,
            "feature": feature,
            "module": f"{module}.py",
            "error": type(error).__name__,
            "edition": self.edition_state().effective,
            "suggest": "какие возможности есть в сборке: python tools/ragraf.py edition",
            "next_action": util.next_action(operation, self._config_hint(),
                                            kind="feature", detail=f"модуля «{module}.py» нет"),
        }
        payload = env.to_dict()
        self._record(operation, 0.0, payload, env.error, (), {})
        self._record_denied(operation, reason, "feature")
        return payload

    def _edition_refusal(self, name: str, decision: dict) -> dict:
        """Отказ с причиной: конверт того же вида, что у обычного ответа.

        Отказ не исключение: клиент получает разбираемый ответ с `error`,
        `found=false` и разделом `refused`, а не трассировку стека. При этом
        отказ ВИДЕН в журнале обращений и в журнале доступа, а не только в
        тексте для человека.
        """
        op = name[3:] if name.startswith("op_") else name
        reason = str(decision.get("reason") or "операция вне издания")
        env = self.make_env(op)
        env.found = False
        env.error = f"EditionRefusal: {reason}"
        env.extra["refused"] = {
            "reason": reason,
            "operation": op,
            "feature": decision.get("feature"),
            "requires_edition": decision.get("requires_edition"),
            "edition": self.edition_state().effective,
            "suggest": "какое издание действует: python tools/ragraf.py edition",
            # Вид отказа различает «издание не то» и «лицензия недействительна»:
            # советы у них разные, и сводить их к одному значит давать неверный.
            "next_action": util.next_action(
                op, self._config_hint(),
                kind="license" if str(decision.get("license") or "") else "edition",
                detail=reason),
        }
        payload = env.to_dict()
        self._record(name, 0.0, payload, env.error, (), {})
        self._record_edition_denied(op, reason)
        return payload

    def _record_edition_denied(self, operation: str, reason: str) -> None:
        """Отказ по изданию пишется в журнал доступа."""
        self._record_denied(operation, reason, "edition")

    def _record_denied(self, operation: str, reason: str, kind: str) -> None:
        """Отказ пишется в журнал доступа: `edition:` или `feature:`.

        Без этой записи отказ виден только вызвавшему: владелец не узнает, что
        кто-то бился в платную операцию. Журнал вспомогательный и не имеет
        права ломать ответ, но и молчать о своей ошибке он не должен — причина
        уходит в stderr. `kind` различает два разных отказа: «это издание не
        даёт права» и «в этой сборке нет кода возможности».
        """
        try:
            from .access import AccessLog

            log = AccessLog(control=self.control)
            if not getattr(self, "_access_log_ready", False):
                log.ensure_schema()
                self._access_log_ready = True
            log.record(
                surface=str(self.tool or "unknown"),
                operation=operation,
                result="denied",
                reason=f"{kind}: {reason}",
                detail=f"edition={self.edition_state().effective}; refusal={kind}",
            )
        except Exception as exc:  # noqa: BLE001 — журнал не ломает ответ
            print(f"[ragraf-facade] отказ по изданию не записан в журнал доступа: "
                  f"{type(exc).__name__}", file=sys.stderr)

    def _ensure_fresh(self) -> None:
        """Свежесть перед операцией: сначала дешёвый отпечаток, потом полная сверка.

        Порядок по цене, а не по важности. `watch.quick_check` отвечает «вход не
        менялся» по путям, размерам и времени правки, НЕ читая файлы корпуса.
        Если доказать не удалось — идёт обычный `_run_guard()`: полная сверка
        контрольных сумм и, при расхождении, переиндексация.

        Результат дешёвой проверки кэшируется на то же окно, что и полная
        (`FRESHNESS_TTL_SEC`): серия вызовов подряд не должна обходить дерево
        каждый раз, но правка, сделанная агентом, обязана быть замечена в
        пределах окна.
        """
        if not self.watch_enabled:
            return
        try:
            from . import watch as watch_mod

            cached = self._freshness or {}
            if (cached.get("verified_by") == "fingerprint"
                    and (time.time() - self._fresh_checked_at) < watch_mod.FRESHNESS_TTL_SEC):
                return
            quick = watch_mod.quick_check(self.cfg)
            if quick is not None:
                # Смена ревизии ДРУГИМ процессом видна и на дешёвом пути: если
                # отпечаток говорит о другой ревизии, кэш ревизии и соединения
                # обязаны обновиться, иначе фасад ответит прошлым состоянием
                # (см. `rev_info`).
                quick_rev = str(getattr(quick, "rev_id", "") or "")
                if quick_rev and quick_rev != (self.current_rev() or ""):
                    self._reopen_stores()
                    self._rev_cache = None
                    self._rev_stat = None
                self._freshness = quick.to_dict()
                self.category = quick.category
                self._fresh_checked_at = time.time()
                return
        except Exception as exc:  # noqa: BLE001 — дешёвый путь не имеет права падать
            # Не смогли доказать дёшево — это не ошибка, а повод пойти полным
            # путём. Молчать нельзя: причина видна в stderr.
            print(f"[ragraf-facade] дешёвая сверка не удалась: {type(exc).__name__}", file=sys.stderr)
        self._run_guard()

    def _pickup_named_task(self) -> None:
        """Подхватить названную метку задачи, если процесс её ещё не имеет.

        Долгоживущий MCP-сервер читает `RAGRAF_TASK` один раз при старте, а
        `task_set` может быть назван позже; фасад из пула к этому моменту уже
        создан без метки. Здесь метка перечитывается из состояния гейта по
        корню корпуса — иначе вызовы процесса после `task_set` писались бы без
        задачи (замер A/B 23.12.2026: метка была у 8 вызовов из 31).
        """
        if not self.telemetry or getattr(self.telemetry, "task", ""):
            return
        try:
            from . import gate as gate_mod

            named = gate_mod.state().current_task(str(self.cfg.root))
        except Exception:  # noqa: BLE001 — метка не имеет права ломать вызов
            return
        if named:
            self.task = named
            self.task_source = "named"
            self.telemetry.set_task(named)

    def _record(self, name: str, duration_ms: float, data: dict, error: str | None,
                args: tuple = (), kwargs: dict | None = None) -> None:
        """Записать одну операцию в журнал (никогда не ломает ответ).

        Первичный аргумент сохраняется в виде хеша и короткого дайджеста:
        без него нельзя отличить запрос схемы одной таблицы от другой, а значит
        нельзя измерить эффект улучшений отчёта.
        """
        if self.telemetry is None:
            return
        # Хранилище только для чтения (чужой каталог без права записи): запись
        # невозможна, и утверждать, что обращение записано, нельзя. Панель
        # читает такую разработку ради статистики, а не ради её пополнения.
        if getattr(self.control, "readonly", False):
            return
        self._pickup_named_task()
        try:
            facts, spans, chars = summarize_result(data)
            saved_chars = self._saved_chars(data)
            # Первичный аргумент — самая содержательная часть вызова: имя
            # символа, таблицы, поисковый запрос. CLI передаёт их kwargs, а не
            # позиционно (measure-args-digest-kwargs), поэтому при пустом
            # позиционном аргументе берётся значимый именованный; если нет и
            # его — подпись опций вызова (`limit=50`) или no_args, а не пустая
            # строка.
            primary = ""
            if args:
                first = args[0]
                if isinstance(first, (str, int)):
                    primary = str(first)
            if not primary and kwargs:
                for _key in ("name", "fqn", "target", "table", "text", "query",
                             "symbol", "doc", "path", "scope"):
                    _val = kwargs.get(_key)
                    if isinstance(_val, (str, int)) and str(_val).strip():
                        primary = str(_val)
                        break
            if primary:
                arg_hash, arg_digest = normalize_arg(primary)
            else:
                from . import measure as measure_mod

                _canon, _label = measure_mod.call_signature(args, kwargs)
                if _canon:
                    arg_hash = hashlib.sha1(
                        _canon.encode("utf-8"), usedforsecurity=False).hexdigest()[:12]
                    arg_digest = _label[:60]
                else:
                    arg_hash, arg_digest = "", measure_mod.NO_ARGS
            # Метрики P2-4: ответ с пометкой устаревания и честное «не найдено»
            # без ошибки. Считаются здесь, потому что только обёртка видит
            # ПОЛНЫЙ ответ (`stale_warnings` и `found`).
            stale = bool(data.get("stale_warnings")) if data else False
            # Ответ, отданный по ревизии, которая уже не активна, — это тот же
            # stale, даже если `stale_warnings` пуст: измерено 14.10.2026, когда
            # долгоживущий сервер отвечал по `rev-0106` при активной `rev-0120`.
            # Без этой проверки метрика `stale_served = 0` остаётся зелёной и не
            # осматривает самый опасный класс ответов.
            if not stale and data:
                answered = str(data.get("index_rev") or "")
                active = self.current_rev() or ""
                if answered and active and answered != active:
                    stale = True
                    data.setdefault("stale_warnings", []).append({
                        "path": "",
                        "reason": "ответ отдан по неактивной ревизии",
                        "suggest": f"активная ревизия {active}, ответ по {answered}",
                    })
            missed = bool(data) and not bool(data.get("found")) and not error
            # X6: хеш описания операции, которым сделан вызов. Считается из
            # `surface` (кэш по времени правки facade.py), поэтому вызов не
            # платит разбором AST. Пустая строка — «объявление недоступно»,
            # и это отличается от «хеш совпал».
            observed = self._observed_hash(name)
            served = ""
            if isinstance(data, dict) and data.get("served_context"):
                try:
                    served = util.dumps(data.get("served_context"))
                except Exception:
                    served = ""
            # input-source-in-intent-record: что было ПРОЧИТАНО для этого
            # ответа — документы, их ревизия и хеш (не только ответ и не
            # только ранг). Ошибка сбора не имеет права отнять запись.
            input_source = ""
            if isinstance(data, dict):
                try:
                    input_source = self._input_sources(
                        data, str(data.get("index_rev") or "") or None)
                except Exception:  # noqa: BLE001
                    input_source = ""
            # memory-telemetry-fields: поля памяти в журнал вызова —
            # сколько истёкших фактов скрыто и машинный код отказа отдельным
            # полем (значения фактов не пишутся). Считается ДО записи, чтобы
            # запись несла их даже тогда, когда data не словарь.
            try:
                mem_hidden, mem_code = memory_fields(
                    name, data if isinstance(data, dict) else None, error)
            except Exception:  # noqa: BLE001 — журнал не ломает вызов
                mem_hidden, mem_code = None, ""
            # denied-name-reached-prompt-audit (28.12.2026): два поля отказа —
            # унифицированный код (не раскрывает существование объекта) и
            # попало ли имя запрещённого объекта в model-visible текст:
            # первичный аргумент (сам вопрос), след промпта (`served_context`)
            # и текст ошибки. Схема/примеры здесь недоступны — это граница:
            # модель прав в RAGRAF пока без `scope`; поле ляжет в `refused.scope`,
            # когда он появится.
            refused_name_in_prompt = None
            try:
                from . import deniedaudit as _deniedaudit

                _audit = _deniedaudit.analyze_refusal(
                    data if isinstance(data, dict) else None, error or "",
                    question=primary, prompt=served,
                    schema_text="", examples_text="")
                if not mem_code and _audit.get("refusal_code"):
                    mem_code = str(_audit["refusal_code"])
                refused_name_in_prompt = _audit.get("refused_name_in_prompt")
            except Exception:  # noqa: BLE001 — аудит не ломает вызов
                refused_name_in_prompt = None
            self.telemetry.record(
                CallRecord(
                    op=name[3:] if name.startswith("op_") else name,
                    rev_id=data.get("index_rev") if data else self.current_rev(),
                    capability=str(data.get("capability") or self.capability()) if data else self.capability(),
                    duration_ms=round(duration_ms, 3),
                    found=bool(data.get("found")) if data else False,
                    fact_count=facts,
                    facts_with_span=spans,
                    result_chars=chars,
                    error=error,
                    tool=self.tool,
                    arg_hash=arg_hash,
                    stale=stale,
                    missed=missed,
                    arg_digest=arg_digest,
                    replaces_chars=saved_chars,
                    observed_hash=observed,
                    served_context=served,
                    input_source=input_source,
                    # ab-v2-journal-complete: поля A/B v2. `accepted` — эвристика
                    # слоя (найдено и без ошибки); `hits` — длина выдачи (None —
                    # не применимо); `exit` — 0/1 слоя (1 при ошибке).
                    accepted=1 if (bool(data.get("found")) and not error) else 0,
                    hits=result_hits(data),
                    exit_code=1 if error else 0,
                    mem_expired_hidden=mem_hidden,
                    mem_refused_code=mem_code,
                    refused_name_in_prompt=refused_name_in_prompt,
                )
            )
            if observed:
                from . import pin as pin_mod

                pin_mod.observe(self.control.conn, name[3:] if name.startswith("op_")
                                else name, observed, root=self.cfg.root)
        except Exception:
            pass

    def _observed_hash(self, name: str) -> str:
        """Хеш объявления операции. Пусто — объявление не прочиталось.

        Исключение здесь не поднимается: журнал вспомогателен, и его сбой не
        имеет права ломать ответ операции (то же правило, что у телеметрии).
        """
        try:
            from . import pin as pin_mod

            op = name[3:] if name.startswith("op_") else name
            return pin_mod.hash_of(self.cfg.root, op)
        except Exception:  # noqa: BLE001 — причина видна в поле «пусто»
            return ""

    MAX_INPUT_DOCS = 25
    MAX_INPUT_SOURCE_CHARS = 4000

    def _input_sources(self, data, rev: str | None = None,
                       limit: int | None = None) -> str:
        """Запись намерения: какие документы и на какой ревизии прочитаны (JSON).

        Идея input-source-in-intent-record: в записи о вызове — не только
        ответ, но и вход. `id документа` — путь из ФАКТИЧЕСКИ выданных в
        ответе путей (те же ключи, что у оценки экономии); `ревизия` — rev_id
        конверта и corpus_hash активной ревизии; `хеш` — sha256 файла ИЗ
        ИНДЕКСА этой ревизии (`graph.file.sha256`), а не с диска: запись
        говорит о ревизии источника, а не о текущем файле. Путь, которого нет
        в `file` ревизии (чужой корпус, сосед), в `docs` не входит и считается
        в `unresolved`; путей нет вовсе — пустая строка (источник не
        выдумывается). Потолок: MAX_INPUT_DOCS документов и
        MAX_INPUT_SOURCE_CHARS символов JSON, при превышении `truncated=true`.
        """
        if not isinstance(data, dict):
            return ""
        limit = int(limit or self.MAX_INPUT_DOCS)
        paths: list[str] = []
        seen: set[str] = set()
        overflow = False

        def walk(node, depth: int = 0) -> None:
            nonlocal overflow
            if depth > 6 or len(seen) >= limit * 4:
                return
            if isinstance(node, dict):
                for key in ("path", "source_path", "doc_path"):
                    value = node.get(key)
                    if isinstance(value, str) and value:
                        path = util.to_posix(value).strip()
                        while path.startswith("./"):
                            path = path[2:]
                        if path and path not in seen:
                            seen.add(path)
                            paths.append(path)
                for value in node.values():
                    walk(value, depth + 1)
            elif isinstance(node, list):
                for value in node[:limit * 4]:
                    walk(value, depth + 1)

        try:
            walk(data)
        except Exception:  # noqa: BLE001 — запись намерения не отнимает ответ
            return ""
        if not paths:
            return ""
        rev_id = str(rev or data.get("index_rev") or self.current_rev() or "")
        corpus_hash = ""
        hashes: dict[str, str] = {}
        try:
            info = self.rev_info() or {}
            if str(info.get("rev_id") or "") == rev_id:
                corpus_hash = str(info.get("corpus_hash") or "")
            if rev_id:
                marks = ",".join("?" for _ in paths)
                rows = self.graph.execute(
                    f"SELECT path, sha256 FROM file WHERE rev_id = ? AND path IN ({marks})",
                    (rev_id, *paths)).fetchall()
                for row in rows:
                    hashes[str(row["path"])] = str(row["sha256"] or "")
        except Exception:  # noqa: BLE001 — нет индекса/ревизии — хеш неизвестен
            hashes = {}
        matched = [{"path": path, "sha256": hashes[path], "rev_id": rev_id,
                    "in_index": True} for path in paths if hashes.get(path)]
        unresolved = len(paths) - len(matched)
        if not matched:
            return ""
        docs = matched[:limit]
        truncated = bool(overflow or unresolved > 0 or len(matched) > len(docs))
        payload = {"rev_id": rev_id, "corpus_hash": corpus_hash,
                   "count": len(docs), "unresolved": unresolved,
                   "truncated": truncated, "docs": docs}
        try:
            text = util.dumps(payload)
        except Exception:  # noqa: BLE001
            return ""
        if len(text) > self.MAX_INPUT_SOURCE_CHARS:
            keep: list[dict] = []
            for doc in docs:
                keep.append(doc)
                probe = dict(payload, docs=keep, count=len(keep), truncated=True)
                if len(util.dumps(probe)) > self.MAX_INPUT_SOURCE_CHARS:
                    keep.pop()
                    break
            payload = dict(payload, docs=keep, count=len(keep), truncated=True)
            text = util.dumps(payload)
        return text

    def _saved_chars(self, data: dict, limit: int = 200) -> int:
        """Сколько символов агент не прочитал благодаря этому ответу (шаг 0.6).

        Считается по ФАКТИЧЕСКИ выданным путям: уникальные `path`/`file` из
        ответа, размер каждого файла. Это нижняя оценка экономии — файл целиком
        обычно больше процитированного фрагмента, поэтому завышения здесь быть
        не может, только занижение.

        Оценка намеренно грубая и помечена как оценка: размер берётся в байтах
        (для UTF-8 кириллица даёт больше байт, чем символов). Выдавать её за
        точное число символов нельзя, и в отчёте она названа «символы (по
        размеру файла)».
        """
        if not data:
            return 0
        paths: list[str] = []
        seen: set[str] = set()

        def walk(node, depth: int = 0) -> None:
            if depth > 6 or len(seen) >= limit:
                return
            if isinstance(node, dict):
                for key in ("path", "file", "source_path", "doc_path"):
                    value = node.get(key)
                    if isinstance(value, str) and value and value not in seen:
                        seen.add(value)
                        paths.append(value)
                for value in node.values():
                    walk(value, depth + 1)
            elif isinstance(node, list):
                for value in node[:limit]:
                    walk(value, depth + 1)

        try:
            walk(data)
        except Exception:  # noqa: BLE001 — оценка не имеет права ломать ответ
            return 0
        if not paths:
            return 0
        from pathlib import Path as _Path

        root = _Path(self.cfg.root)
        total = 0
        for raw in paths:
            candidate = _Path(raw)
            if not candidate.is_absolute():
                candidate = root / raw
            try:
                total += candidate.stat().st_size
            except OSError:
                continue
        return int(total)

    def record_external_call(self, op: str, data: dict, duration_ms: float) -> None:
        """Записать в журнал операцию, выполненную ВНЕ фасада (никогда не ломает ответ).

        Зачем. `ensure` и `use_project` живут в MCP-сервере: `ensure` умеет
        переиндексировать корпус, а фасад только читает готовый индекс, и
        `use_project` меняет конфиг самого сервера. Обёртка телеметрии
        навешивается на методы `op_*` фасада, поэтому эти две операции
        в журнал НЕ попадали вовсе — измерено 13.10.2026: в сводке `usage`
        есть `index_status` и `catalog`, а `ensure` с `use_project` отсутствуют,
        хотя вызывались из того же процесса. Прямое следствие: нельзя было
        ответить на вопрос «соблюдают ли агенты правило первого шага», потому что
        первый шаг и был невидим.

        Запись идёт той же точкой `Telemetry.record`, чтобы сводка по агенту,
        задачам и операциям оставалась единой.
        """
        if self.telemetry is None:
            return
        try:
            self._record(f"op_{op}", duration_ms, data or {}, None)
        except Exception:  # noqa: BLE001 — учёт не должен ломать ответ операции
            pass

    # ---------------- слой баз данных ----------------

    def _db_disabled(self, op: str) -> dict:
        """Отказ выключенного слоя баз — с пометкой, что вопрос о вызове к нему не применяется.

        Требование этапа 10: ответ, который отдал бы связь, обязан назвать вид
        доказательства ЛИБО прямо сказать, что вопрос не применяется. Молчаливый
        отказ читался агентом как «связь есть, но доказательства нет», хотя здесь
        причина другая — слой выключен в конфиге корпуса.
        """
        env = self.make_env(op)
        env.found = False
        env.error = ("структура баз выключена в конфиге корпуса "
                     "(db.enabled: false): включите сбор в разделе «Базы данных» "
                     "или в config-файле корпуса")
        env.extra["evidence"] = {
            "applies_to_calls": False,
            "note": ("вид доказательства вызова к связям таблиц не применяется; "
                     "слой структуры баз выключен, поэтому ни объявленных, ни "
                     "выведенных связей в ответе нет"),
        }
        env.limits.append(
            "структура баз выключена: пустой ответ означает «сбор не ведётся», "
            "а не «связей нет»")
        return env.to_dict()

    def op_db_schema(self, table: str | None = None, database: str | None = None,
                     limit: int = 200) -> dict:
        """23. Структура живых баз: таблицы, колонки, типы, индексы.

        Источник — живая СУБД, а не миграции. Расхождение с `op_schema`
        (которая читает миграции) само по себе находка: оно показывает, что
        миграции и база разошлись.
        """
        if not getattr(self.cfg.db, "enabled", False):
            return self._db_disabled("db_schema")
        from . import db_ops

        env = self.make_env("db_schema")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        rows = db_ops.schema(self.graph, rev, table=table, database=database,
                             limit=max(1, min(int(limit), 500)))
        env.result = {"tables": rows, "info": db_ops.summary(self.graph, rev)}
        env.found = bool(rows)
        if not rows:
            env.error = ("слой баз не собран для этой ревизии: включите сбор в "
                         "разделе «Базы данных» панели")
        return env.to_dict()

    def op_db_table(self, table: str, database: str | None = None) -> dict:
        """24. Одна таблица подробно: колонки, индексы, связи, скрытые поля."""
        if not getattr(self.cfg.db, "enabled", False):
            return self._db_disabled("db_table")
        from . import db_ops

        env = self.make_env("db_table")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        detail = db_ops.table_detail(self.graph, rev, table, database)
        if detail is None:
            env.found = False
            env.error = f"таблица не найдена в слое баз: {table}"
            return env.to_dict()
        env.result = detail
        env.found = True
        return env.to_dict()

    def op_db_relations(self, table: str) -> dict:
        """25. Связи таблицы: объявленные и выведенные по именам — раздельно."""
        if not getattr(self.cfg.db, "enabled", False):
            return self._db_disabled("db_relations")
        from . import db_ops

        env = self.make_env("db_relations")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        data = db_ops.relations(self.graph, rev, table)
        env.result = data
        env.found = bool(data.get("stated") or data.get("derived"))
        # Этап 10: вопрос «чем подтверждён вызов» к связи таблиц НЕ применяется,
        # и это говорится прямо. Иначе отсутствие вида доказательства читается
        # как «связь не проверена», хотя разделение здесь другое и более
        # сильное: объявленный внешний ключ — факт структуры, совпадение имён —
        # вывод с достоверностью не выше 0,5.
        env.extra["evidence"] = {
            "applies_to_calls": False,
            "stated": len(data.get("stated") or []),
            "derived": len(data.get("derived") or []),
            "note": ("вид доказательства вызова к связям таблиц не применяется: "
                     "«stated» — объявленный внешний ключ (факт структуры), "
                     "«derived» — вывод по имени колонки, достоверность не выше 0,5"),
        }
        env.limits.append(
            "«derived» — это ВЫВОД по имени колонки, а не структура: в живых "
            "базах внешние ключи часто не объявлены, поэтому вывод остаётся "
            "единственным способом увидеть связь, но ссылаться на него как на "
            "структуру нельзя")
        if not env.found:
            env.extra["note"] = ("связей не найдено: у таблицы нет объявленных "
                                 "внешних ключей и не нашлось совпадений по именам")
        return env.to_dict()

    def op_db_sample(self, table: str, database: str | None = None) -> dict:
        """26. Пример строк таблицы: снимок с пометкой устаревания."""
        if not getattr(self.cfg.db, "enabled", False):
            return self._db_disabled("db_sample")
        from . import db_ops

        env = self.make_env("db_sample")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        data = db_ops.sample(self.graph, rev, table, database)
        if data is None:
            env.found = False
            env.error = f"пример для таблицы не найден: {table}"
            return env.to_dict()
        # Снимок — это ТЕКСТ в лексике по адресу `db://<база>/<таблица>#sample`.
        # Замер 31.10.2026: ревизия rev-1074 снимков не содержит вовсе (последняя
        # с ними — rev-0996, до настройки `db_samples_in_fast`), а ответ говорил
        # `found=True` и советовал читать текст по адресу, которого нет. Агент шёл
        # по адресу и получал пустоту, не понимая, что снимка не было.
        has_text = self._sample_chunks(rev, data["path"])
        if has_text == 0:
            any_samples = self._sample_chunks(rev, None)
            env.found = False
            env.error = (
                "снимок строк не собран в этой ревизии: быстрая переиндексация "
                "(настройка db_samples_in_fast=false). Структура собрана — смотрите "
                "db_table и db_schema; снимок соберёт полный пересбор"
                if not any_samples else
                f"снимка для таблицы {table} в этой ревизии нет: строки не попали "
                "в снимок (пустая таблица или отбор); структура — в db_table"
            )
            return env.to_dict()
        env.result = data
        env.found = True
        return env.to_dict()

    def _sample_chunks(self, rev_id: str, path: str | None) -> int:
        """Сколько чанков-снимков БД в ревизии (и по конкретному адресу, если задан).

        Отдельный счётчик нужен, чтобы «снимка нет у этой таблицы» и «снимков нет
        во всей ревизии» не выглядели одинаково: причины разные и действия разные.
        """
        sql = "SELECT COUNT(*) FROM chunk_map WHERE rev_id = ? AND path LIKE 'db://%#sample'"
        params: list[object] = [rev_id]
        if path:
            sql += " AND path = ?"
            params.append(path)
        try:
            row = self.lexvec.conn.execute(sql, params).fetchone()
        except Exception:  # noqa: BLE001 — слой лексики может быть недоступен
            return 0
        return int((row or [0])[0] or 0)

    def op_db_drift(self, previous_rev: str | None = None) -> dict:
        """27. Что изменилось: между ревизиями И между миграциями и базой (P1-4).

        Два разных вопроса в одном ответе, и они не заменяют друг друга:
          * `drift` — что изменилось в ЖИВОЙ базе между двумя ревизиями индекса;
          * `migrations_vs_live` — какие таблицы и колонки описаны миграциями,
            но отсутствуют в живой базе (миграция не применена) и наоборот.

        Второй вопрос до этой правки не задавался никем: `db_drift` сравнивал
        две ревизии, `db_cross` — живую базу с именами таблиц из кода, а
        «миграции против базы» не проверял ни один инструмент.
        """
        # Отказа по `db.enabled` здесь нет намеренно: операция сравнивает
        # СНИМКИ структуры двух ревизий, живая база ей не нужна. «Сбор выключен»
        # не значит «сравнивать нечего»: пустой снимок назовётся `compared=false`
        # с причиной. Проверка — tests/test_text_from_index.py.
        from . import db_ops

        env = self.make_env("db_drift")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        prev = previous_rev or self._previous_rev(rev) or rev
        data = db_ops.drift(self.graph, rev, prev)
        live = db_ops.migrations_vs_live(self.graph, rev)
        env.result = {"from": prev, "to": rev, "drift": data,
                      "migrations_vs_live": live}
        env.found = True
        if prev == rev:
            env.extra["note"] = ("предыдущая ревизия не найдена: сравнение пустое, "
                                 "это не значит «ничего не менялось»")
        # Второе состояние может отсутствовать или быть собранным неполно, и тогда
        # списки «добавлено/удалено» — не изменение структуры. Замер 28.10.2026:
        # `previous_rev=rev-0010` (живой схемы нет) → `tables_added=200` при 315
        # таблицах и `columns_added=300`, без единого слова о причине; `rev-0443`
        # собрана по одной базе из трёх → 198 «удалённых» таблиц. Причина приходит
        # из `db_ops.drift` (`compared`, `note`), а не выводится второй раз здесь.
        drift_note = str(data.get("note") or "")
        if drift_note:
            env.limits.append(drift_note)
            if data.get("compared") is False and not env.extra.get("note"):
                env.extra["note"] = drift_note
        if not live["plausible"]:
            env.limits.append(live["note"])
        env.extra["migrations_only"] = len(live["only_in_migrations"])
        env.extra["live_only"] = len(live["only_live"])
        return env.to_dict()

    def op_contract_drift(self, manifest_path: str | None = None,
                          source: str = "manifest") -> dict:
        """29. Сверка замысла и кода по FQN: модули, зависимости, контракты.

        Замысел живёт ВНЕ кода — во внешнем YAML-манифесте проекта, — и здесь
        сверяется с вычисленным графом. Операция только читает: манифест пишет
        проект, RAGRAF его не создаёт и не правит. Причина такого разделения
        измерена: замысел, размазанный комментариями внутри кода, нельзя ни
        проверить, ни потребовать; манифест можно.

        С этапа X3 есть второй вход — ЯКОРЯ в комментариях (`source=anchors` или
        `both`). Якоря не отменяют решение выше, а подчинены ему: манифест
        главнее, расхождение — находка `anchor_conflict` с двумя адресами, и
        якоря проверяются (закрытый список ключей, парность, `MODULE_MAP` против
        экспортов). В режиме `manifest` (по умолчанию) код читается по-прежнему
        только из индекса: поведение не меняется ни на бит.

        Ответ:
          * `binds` — сколько контрактов привязано к узлам: `resolved` (полное
            fqn, факт), `derived` (пара файл+имя, вывод), `unresolved` (отказ);
          * `drift` — находки с `path:line`: `unbound_fqn`, `stale_crosslink`,
            `contract_violation` и остальные виды из закрытого списка;
          * `comparison` — полные счётчики рядом с усечёнными списками.

        Нет манифеста — `found=false` с причиной `no manifest` и кодом 0: это
        нормальное состояние проекта, а не ошибка вызова. Модуль возможности
        берётся через `_feature_module`: в сборке без него ответ — отказ с
        названной причиной, а не трассировка.
        """
        env = self.make_env("contract_drift")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        contracts_mod, refusal = self._feature_module(
            "contract_drift", "contracts", "contract-drift")
        if refusal is not None:
            return refusal
        source = str(source or "manifest").strip().lower()
        if source not in ("manifest", "anchors", "both"):
            env.found = False
            env.error = (f"source={source!r} не поддерживается: ожидается "
                         "manifest, anchors или both")
            env.extra["suggest"] = ["contract_drift --source manifest"]
            return env.to_dict()
        anchors = None
        if source in ("anchors", "both"):
            from . import anchors as anchors_mod

            anchors = anchors_mod.load(self.cfg.root, self.graph, rev)
        manifest: dict | None = None
        target = Path(manifest_path) if manifest_path else \
            contracts_mod.default_manifest_path(self.cfg.root)
        if source in ("manifest", "both"):
            if target.is_file():
                try:
                    manifest = contracts_mod.load_manifest(target)
                except contracts_mod.ManifestError as exc:
                    # Ошибка входа, а не сбой сборки: ответ называет её и не
                    # роняет вызывающего трассировкой.
                    env.found = False
                    env.error = f"ManifestError: {exc}"
                    env.extra["manifest"] = util.to_posix(target)
                    env.extra["reason"] = "invalid manifest"
                    return env.to_dict()
            elif source == "manifest":
                env.found = False
                env.extra["manifest"] = util.to_posix(target)
                env.extra["reason"] = "no manifest"
                env.extra["note"] = (
                    "манифест не найден: сверять замысел не с чем. Это не ошибка — "
                    "манифест пишет проект, RAGRAF его не выдумывает. Якоря в коде "
                    "можно проверить отдельно: `--source anchors`")
                env.extra["suggest"] = (
                    "укажите путь: query contract_drift --manifest <path> "
                    f"(по умолчанию {contracts_mod.MANIFEST_NAME} в корне корпуса)")
                return env.to_dict()
            else:
                env.limits.append(
                    "манифест не найден: сверка идёт только по якорям (source=both)")
        if manifest is None:
            manifest = {"schema": contracts_mod.SCHEMA, "modules": [],
                        "contracts": [], "strict_code_coverage": False,
                        "path": "", "lines": {"modules": [], "contracts": []}}
        if source != "manifest" and target.is_file() and source == "anchors":
            env.limits.append(
                "манифест не читался: source=anchors, замысел берётся только из якорей")
        if source == "anchors" and not (anchors or {}).get("modules"):
            env.found = False
            env.extra["anchors"] = (anchors or {}).get("stats") or {}
            env.extra["reason"] = "no anchors"
            env.extra["note"] = (
                "якорей не найдено: в комментариях файлов нет ни одного "
                "START_MODULE_CONTRACT. Это не ошибка — якоря ставит проект")
            env.extra["suggest"] = [
                "добавьте якорь в файл или используйте --source manifest"]
            return env.to_dict()
        data = contracts_mod.analyze(self.graph, rev, manifest,
                                     capability=self.capability(),
                                     source=source, anchors=anchors)
        env.result = data
        env.found = bool(data.get("compared"))
        if not data.get("compared"):
            env.extra["note"] = data.get("note") or "сверка не выполнена"
        env.extra["manifest"] = data["manifest"]["path"]
        env.extra["source"] = source
        env.extra["binds"] = data["binds"]
        env.extra["declared"] = data.get("declared") or {}
        if data.get("anchors") is not None:
            env.extra["anchors"] = data["anchors"]
        env.extra["drift_total"] = data["drift"]["total"]
        for item in data.get("limits") or []:
            env.limits.append(item)
        return env.to_dict()

    def op_preflight(self, root: str = "", sample: int = 50) -> dict:
        """51. Цена и границы ДО индексации: что будет стоить и что не покроется.

        Зачем до, а не после. Время индексации узнавали по факту, а слепые зоны
        (динамические вызовы вроде `$obj->$method()` и `getattr`) — по кривым
        ответам уже после сборки. Здесь ответ даётся до того, как что-либо
        создано, и операция НИЧЕГО не создаёт: ни `.ragraf`, ни каталога, ни
        файла. Это проверяется свойством набора, а не обещанием в тексте.

        `root` по умолчанию — корень корпуса фасада; исключения берутся из его
        конфига. При осмотре ДРУГОГО каталога правила исключения не применяются
        (у чужого каталога свой конфиг или его нет), и это названо в ответе.

        Итог всегда содержит `timing.available`: «время не оценено» и «время
        ноль» — разные состояния, и смешивать их значило бы обещать мгновенную
        сборку там, где парсер недоступен.
        """
        env = self.make_env("preflight", provenance="live")
        preflight_mod, refusal = self._feature_module(
            "preflight", "preflight", "preflight")
        if refusal is not None:
            return refusal
        target = str(root or self.cfg.root)
        same_corpus = util.to_posix(Path(target).resolve()) == util.to_posix(
            Path(self.cfg.root).resolve())
        skip = tuple(self.cfg.exclude or ()) if same_corpus else ()
        try:
            data = preflight_mod.scan(target, sample=int(sample or 50),
                                      skip_globs=skip)
        except Exception as exc:  # noqa: BLE001 — причина названа, а не спрятана
            data = {"exists": False, "root": util.to_posix(target),
                    "reason": f"осмотр не выполнен: {type(exc).__name__}: {exc}"}
        env.result = data
        env.found = bool(data.get("exists"))
        if not same_corpus:
            env.limits.append(
                "осмотрен каталог вне корпуса фасада: правила исключения его "
                "конфига не применялись")
        if not env.found:
            advice = util.next_action("preflight", self._config_hint(),
                                      kind="bad_input",
                                      detail=str(data.get("reason") or "каталог не найден"))
            env.error = f"PreflightRefusal: {advice['problem']}"
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["index_status", "edition"]
            return env.to_dict()
        files = data.get("files") or {}
        timing = data.get("timing") or {}
        dynamic = data.get("dynamic") or {}
        env.extra["files"] = int(files.get("total") or 0)
        env.extra["code_files"] = int(files.get("code_files") or 0)
        env.extra["generated_share_promille"] = int(
            (data.get("generated") or {}).get("share_promille") or 0)
        env.extra["estimated_total_ms"] = timing.get("estimated_total_ms")
        env.extra["timing_available"] = bool(timing.get("available"))
        env.extra["dynamic_spots"] = int(dynamic.get("count") or 0)
        for item in data.get("limits") or []:
            env.limits.append(str(item))
        if not timing.get("available"):
            env.limits.append("время разбора не оценено: " + str(timing.get("reason") or ""))
        return env.to_dict()

    def op_contract_pin_sample(self, mode: str = "compare", op: str = "",
                               limit: int = 50, by: str = "", note: str = "",
                               only_changed: bool = False,
                               except_ops: str = "") -> dict:
        """54. Проба ПОВЕДЕНИЯ: что операция возвращает, а не какой у неё вид.

        Зачем. Пин видит форму: имя, параметры с умолчаниями, ключи ответа.
        Правка, которая форму не меняет, но меняет результат, для пина невидима;
        это было названо в §6 документа и ничем не проверялось. Здесь ответ
        вызывается и хешируется без изменчивых полей (ревизия, свежесть,
        длительности, номера сеансов).

        Два режима записи и один чтения: `take` записывает пробу, `compare` сверяет
        с записанной и НИЧЕГО не пишет в описание, `accept` принимает текущее
        поведение как новое — с обязательным именем человека и строкой истории
        (вид `sample`), чтобы «изменилось» нельзя было погасить молча. Ворота
        берут готовый итог сверки из журнала — сами пробы не запускают.

        Границы названы прямо: проба видит только то, что можно вызвать (остальное
        — `not_sampled` с причиной), а поведение — предупреждение, а не отказ.
        """
        env = self.make_env("contract_pin_sample", provenance="journal")
        pin_mod, refusal = self._feature_module(
            "contract_pin_sample", "pin", "contract-pin")
        if refusal is not None:
            return refusal
        wanted_mode = str(mode or "compare").strip().lower()
        if wanted_mode not in ("take", "compare", "accept"):
            env.found = False
            env.error = (f"режим {wanted_mode!r} вне списка: take, compare или accept "
                         f"(взять пробу, сверить или принять новое поведение)")
            return env.to_dict()
        if wanted_mode == "accept" and not str(by or "").strip():
            env.found = False
            env.error = ("принятие поведения требует имени: без `--approved-by` "
                         "смена не отличается от самопринятия")
            env.extra["next_action"] = util.next_action(
                "contract_pin_sample", self._config_hint(), kind="no_data",
                detail="не назван принимающий поведение")
            return env.to_dict()
        wanted = [item.strip() for item in str(op or "").split(",") if item.strip()]
        skip = {item.strip() for item in str(except_ops or "").split(",") if item.strip()}
        try:
            pin_mod.ensure_schema(self.control.conn)
            # Отбор: имена из `op`, минус `except`, а при `only_changed` — только
            # разошедшиеся при последней сверке. Иначе приём одной правки
            # подписывает весь набор.
            selected = [name for name in (wanted or sorted(pin_mod.PROBES))
                        if name not in skip]
            if only_changed:
                changed_now = set(pin_mod.changed_ops(self.control.conn))
                selected = [name for name in selected if name in changed_now]
            # Предел числа проб: каждая проба — реальный вызов операции, и
            # прогон всех сразу дорог. Сверх предела пробы не пропадают молча —
            # они получают вид `not_sampled` с причиной, а в `limits` появляются
            # числа (объявленный и неиспользуемый `limit` ловила проверка).
            deferred: list[str] = []
            try:
                wanted_limit = int(limit)
            except (TypeError, ValueError):
                wanted_limit = 0
            if wanted_limit > 0 and len(selected) > wanted_limit:
                deferred = selected[wanted_limit:]
                selected = selected[:wanted_limit]
            if wanted or skip or only_changed:
                unknown = [name for name in selected if name not in pin_mod.PROBES]
                selected = [name for name in selected if name in pin_mod.PROBES]
                if wanted:
                    unknown = sorted(set(wanted) - set(pin_mod.PROBES))
                if unknown:
                    env.limits.append(
                        f"имени нет в списке проб: {', '.join(unknown)} "
                        f"(пробуются {', '.join(sorted(pin_mod.PROBES))})")
                if not selected:
                    env.found = False
                    env.error = ("отбор проб пуст: под условия не попала ни одна проба "
                                 "(проверьте --op/--except/--only-changed)")
                    return env.to_dict()
            if wanted_mode == "take":
                data = pin_mod.take(self.control.conn, self.cfg.root,
                                    call=self._sample_call, ready=self._probe_ready,
                                    ops=selected or None)
            elif wanted_mode == "accept":
                data = pin_mod.accept(self.control.conn, self.cfg.root, by=str(by),
                                      note=str(note), call=self._sample_call,
                                      ready=self._probe_ready, ops=selected or None)
            else:
                data = pin_mod.compare(self.control.conn, self.cfg.root,
                                       call=self._sample_call, ready=self._probe_ready,
                                       ops=selected or None)
            state = pin_mod.sample_state(self.control.conn)
        except Exception as exc:  # noqa: BLE001 — причина названа
            env.found = False
            env.error = f"PinRefusal: {type(exc).__name__}: {exc}"
            env.extra["next_action"] = util.next_action(
                "contract_pin_sample", self._config_hint(), kind="no_data",
                detail="проба поведения не выполнена")
            return env.to_dict()
        env.result = {"mode": wanted_mode, **data, "state": state,
                      "selected": selected,
                      "probes": {name: {"args": item.get("args") or {},
                                         "needs": str(item.get("needs") or ""),
                                         "why": str(item.get("why") or "")}
                                 for name, item in pin_mod.PROBES.items()},
                      "scope": ("поведение, а не форма: ответ вызывается и "
                                "канонизируется без ревизии, свежести, "
                                "длительностей и номеров сеансов")}
        checks = data.get("checks") or [{"op": item["op"],
                                          "verdict": item.get("status"),
                                          "detail": item.get("detail")}
                                         for item in (data.get("taken")
                                                      or data.get("accepted") or [])]
        env.extra["sampled"] = len(checks)
        env.extra["selected"] = list(selected)
        env.extra["changed"] = [item["op"] for item in checks
                                if item.get("verdict") == "changed"]
        env.extra["not_sampled"] = [item["op"] for item in checks
                                    if item.get("verdict") == "not_sampled"]
        env.extra["state"] = str(state.get("state") or "none")
        env.found = bool(checks)
        for item in data.get("unknown") or []:
            env.limits.append(f"имени {item!r} нет в списке проб: пробуются "
                              f"{', '.join(sorted(pin_mod.PROBES))}")
        if env.extra["changed"]:
            env.limits.append(
                f"поведение изменилось: {', '.join(env.extra['changed'])} — "
                "форму пин при этом мог не менять")
        if env.extra["not_sampled"]:
            env.limits.append(
                f"пустая проба не считается совпадением: {len(env.extra['not_sampled'])} "
                f"из {len(checks)} вызовов не пробовались (причина в detail)")
        if deferred:
            env.extra["not_sampled"] = list(env.extra["not_sampled"]) + deferred
            env.limits.append(
                f"предел проб: за прогон взято {len(checks)}, отложено "
                f"{len(deferred)} — повторите с большим `limit` или назовите "
                "нужные имена в `op`")
        if not checks:
            env.limits.append("проб нет: `mode=take` записывает первую; ворота "
                              "показывают только итог уже сделанной сверки")
        return env.to_dict()

    def _sample_call(self, op: str, args: dict) -> dict:
        """Вызов операции для пробы: ответ фасада как есть.

        Отдельный метод, а не лямбда: проверки подставляют свою пробу и должны
        видеть ровно ту же форму ответа, что и боевой путь. Имя метода берётся из
        объявления пробы: замер 10.11.2026 — для `usage` собирательное `op_usage`
        не существует (в CLI он идёт в `usage_summary`), и проба молча попадала в
        `not_sampled`.
        """
        from . import pin as pin_mod  # локальный импорт: циклов на уровне модуля нет

        name = pin_mod.probe_method(op)
        method = getattr(self, name, None)
        if method is None:
            raise AttributeError(f"метода {name} нет в этой сборке")
        return method(**dict(args or {}))
    def _probe_ready(self, need: str) -> bool:
        """Готово ли условие пробы: `config`, `index`, `journal`.

        Проверка своя у каждого условия, и она дешёвая: `index` смотрит наличие
        ревизии, `journal` — что журнал открыт, `config` — что корень выбран.
        Неизвестное условие считается НЕ выполненным: лучше `not_sampled` с
        причиной, чем проба, которая делает вид, что прошла.
        """
        key = str(need or "").strip().lower()
        if key == "config":
            return bool(getattr(self.cfg, "root", ""))
        if key == "journal":
            return getattr(self, "control", None) is not None
        if key == "index":
            try:
                return bool(self.current_rev())
            except Exception:  # noqa: BLE001 — нет индекса и есть причина
                return False
        return False

    def op_contract_pin_history(self, kind: str = "", op: str = "",
                                limit: int = 50) -> dict:
        """53. Журнал смен набора: кто менял, когда и с какого хеша на какой.

        Зачем. `contract_pin_status` называет ПОСЛЕДНЮЮ смену, но вопроса «кто
        ломал контракт в этот месяц и сколько раз он менялся» он не отвечает —
        пин хранит одну строку на объект. Здесь каждая смена — строка, а сверху
        сводка по авторам и объектам.

        Счётчик, а не оценка: одна смена может быть крупной правкой, другая —
        подъёмом версии. Поэтому ответ называет это сам (`note`).

        Ничего не меняет: чистка истории — часть подтверждения.
        """
        env = self.make_env("contract_pin_history", provenance="journal")
        pin_mod, refusal = self._feature_module(
            "contract_pin_history", "pin", "contract-pin")
        if refusal is not None:
            return refusal
        wanted = str(kind or "").strip()
        if wanted == "all":
            wanted = ""
        if wanted and wanted not in pin_mod.HISTORY_KINDS:
            env.found = False
            env.error = (f"вид {wanted!r} вне списка: "
                         f"{', '.join(pin_mod.HISTORY_KINDS)} (пусто или all — все)")
            return env.to_dict()
        try:
            pin_mod.ensure_schema(self.control.conn)
            rows = pin_mod.history(self.control.conn, limit=int(limit or 50),
                                   kind=wanted, op=str(op or ""))
            summary = pin_mod.authors(self.control.conn)
        except Exception as exc:  # noqa: BLE001 — причина названа
            env.found = False
            env.error = f"PinRefusal: {type(exc).__name__}: {exc}"
            env.extra["next_action"] = util.next_action(
                "contract_pin_history", self._config_hint(), kind="no_data",
                detail="история смен не прочитана")
            return env.to_dict()
        env.result = {
            "changes": rows,
            "summary": summary,
            "filter": {"kind": wanted, "op": str(op or ""), "limit": int(limit or 50)},
            "retention": (f"хранится {pin_mod.HISTORY_KEEP_PER_OBJECT} последних смен "
                          f"на объект и все за {pin_mod.HISTORY_KEEP_DAYS} дней; "
                          f"строки со ссылкой из журнала не удаляются"),
            "total": summary.get("total", 0),
        }
        env.found = bool(rows)
        env.extra["changes"] = len(rows)
        env.extra["changes_total"] = int(summary.get("total") or 0)
        env.extra["top_author"] = str(summary.get("top_author") or "")
        env.extra["top_object"] = str(summary.get("top_object") or "")
        env.extra["retention"] = env.result["retention"]
        if rows:
            latest = rows[0]
            env.extra["latest"] = {"op": latest["op"], "kind": latest["kind"],
                                   "approved_at": latest["approved_at"],
                                   "approved_by": latest["approved_by"]}
            # Адрес смены в журнале: без него строка — пересказ, а не факт.
            env.extra["latest_citation"] = {
                "source": "пин", "locator": f"pin_history#{latest['id']}",
                "quote": (f"{latest['op']} ({latest['kind']}): "
                          f"{latest['approved_by']}, {latest['approved_at']}, "
                          f"было {(latest['previous_hash'] or 'пина не было')[:12]}"),
            }
        else:
            # Пустая история — названное состояние, а не пустой список молча:
            # «не было смен» и «история не ведётся» выглядят одинаково.
            env.limits.append(
                "история смен пуста: набор ещё не подтверждали — "
                "`contract_pin_approve` ставит пин и пишет первую строку")
        env.limits.append(str(summary.get("note") or ""))
        return env.to_dict()

    def op_contract_pin_status(self, limit: int = 50) -> dict:
        """52. Пиннинг подписи операций: что подтверждено, что разошлось.

        Зачем. Поверхность продукта описывается данными (`surface`), но никто не
        следил, что клиент вызывает то описание, на которое рассчитывал: правка
        умолчания параметра или исчезнувший ключ ответа выглядели как «индекс
        врёт», а не как «изменился контракт». Здесь видно расхождение и его
        возраст.

        Ничего не меняет: подтверждение — отдельная операция и отдельное решение
        человека. Автоподтверждения нет: самоподпись скрывала бы ровно то, ради
        чего пин нужен.
        """
        env = self.make_env("contract_pin_status", provenance="journal")
        pin_mod, refusal = self._feature_module(
            "contract_pin_status", "pin", "contract-pin")
        if refusal is not None:
            return refusal
        try:
            pin_mod.ensure_schema(self.control.conn)
            data = pin_mod.status(self.control.conn, self.cfg.root,
                                  limit=int(limit or 50))
        except Exception as exc:  # noqa: BLE001 — причина названа
            env.found = False
            env.error = f"PinRefusal: {type(exc).__name__}: {exc}"
            env.extra["next_action"] = util.next_action(
                "contract_pin_status", self._config_hint(), kind="no_data",
                detail="пин не прочитан")
            return env.to_dict()
        env.result = data
        totals = data.get("totals") or {}
        pin_state = data.get("pin_state") or {}
        env.extra["pin_state"] = str(pin_state.get("state") or "")
        env.extra["pin_age_seconds"] = pin_state.get("pin_age_seconds")
        # Смена набора — отдельно от возраста пина: «принято давно, а менялось
        # вчера» и «принято вчера, с тех пор не менялось» — разные ответы.
        env.extra["pin_changed_at"] = str(data.get("changed_at") or "")
        env.extra["pin_changed_age_seconds"] = data.get("changed_age_seconds")
        env.extra["pin_changes"] = len(data.get("history") or [])
        env.extra["pinned"] = int(totals.get("pinned") or 0)
        env.extra["mismatches"] = int(totals.get("mismatches") or 0)
        env.extra["unpinned"] = int(totals.get("unpinned") or 0)
        env.extra["breaks"] = int(totals.get("breaks") or 0)
        env.found = bool(totals.get("pinned"))
        for item in data.get("limits") or []:
            env.limits.append(str(item))
        # Состояние набора — то же, по которому решает ворота выпуска
        # (`tools/release/gate_release.py`): расхождение останавливает выпуск,
        # неполный набор тоже, отсутствие пина — только предупреждает.
        if str(pin_state.get("state") or "") == "diverged":
            env.limits.append(
                "выпуск заблокирован: описание разошлось с пином "
                f"({len(pin_state.get('diverged') or [])} операций) — "
                "подтверждение принимает человек")
        elif str(pin_state.get("state") or "") == "partial":
            env.limits.append(
                "выпуск заблокирован: набор не полон — не подтверждено "
                f"{int(pin_state.get('unpinned') or 0)} из "
                f"{int(pin_state.get('total_ops') or 0)}")
        elif not env.found:
            env.limits.append(
                "ни один пин не поставлен: подтверждать нечего — "
                "`contract_pin_approve` ставит пин на текущее описание")
        history = data.get("history") or []
        if history:
            env.limits.append(
                f"последняя смена набора: {history[0].get('op')} "
                f"({history[0].get('approved_by')}), было "
                f"{(history[0].get('previous_hash') or 'пина не было')[:12]}")
        return env.to_dict()

    def op_contract_pin_approve(self, op: str = "", everything: bool = False,
                                by: str = "", note: str = "",
                                kind: str = "op") -> dict:
        """53. Подтвердить текущее описание операции (или всех) человеком.

        Автор обязателен: пин без автора неотличим от самоподписи, а весь смысл
        пина — в том, что кто-то сказал «это описание я принимаю».
        """
        env = self.make_env("contract_pin_approve", provenance="journal")
        pin_mod, refusal = self._feature_module(
            "contract_pin_approve", "pin", "contract-pin")
        if refusal is not None:
            return refusal
        try:
            data = pin_mod.approve(self.control.conn, self.cfg.root, op=str(op or ""),
                                   everything=bool(everything), by=str(by or ""),
                                   note=str(note or ""), kind=str(kind or "op"))
        except pin_mod.PinRefusal as exc:
            env.found = False
            env.error = f"PinRefusal: {exc}"
            env.extra["next_action"] = util.next_action(
                "contract_pin_approve", self._config_hint(), kind="bad_input",
                detail=str(exc))
            env.extra["suggest"] = ["contract_pin_status"]
            return env.to_dict()
        except Exception as exc:  # noqa: BLE001 — причина названа
            env.found = False
            env.error = f"PinRefusal: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.extra["approved"] = int(data.get("total") or 0)
        return env.to_dict()

    def op_contract_diff(self, before: str = "", after: str = "") -> dict:
        """54. Сводка изменений контракта между двумя выпусками (X10).

        Два файла `ops_pins.json` — до и после — дают отчёт «что добавилось,
        что исчезло, что изменилось», с разделением на ломающее и совместимое.
        Ничего не подтверждает: решение остаётся человеку, а пин ставит
        `contract_pin_approve`.
        """
        env = self.make_env("contract_diff", provenance="journal")
        diff_mod, refusal = self._feature_module(
            "contract_diff", "contract_diff", "contract-pin")
        if refusal is not None:
            return refusal
        try:
            data = diff_mod.diff(str(before or ""), str(after or ""))
        except diff_mod.ContractDiffError as exc:
            env.found = False
            env.error = f"ContractDiffError: {exc}"
            env.extra["next_action"] = util.next_action(
                "contract_diff", self._config_hint(), kind="bad_input", detail=str(exc))
            return env.to_dict()
        except Exception as exc:  # noqa: BLE001 — причина названа
            env.found = False
            env.error = f"ContractDiffError: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        totals = data.get("totals") or {}
        env.extra["breaking"] = int(totals.get("breaking") or 0)
        env.extra["compatible"] = int(totals.get("compatible") or 0)
        env.extra["verdict"] = str(data.get("verdict") or "")
        env.found = True
        for item in data.get("limits") or []:
            env.limits.append(str(item))
        return env.to_dict()

    def op_db_cross(self) -> dict:
        """28. Сверка «код ↔ база»: что не сходится и кто что делает.

        Имена таблиц из кода приходят с ДОКАЗАТЕЛЬСТВАМИ: рёбра `@table:` —
        факт разбора языка (имя, вид доступа, `path:line`), текстовый образец
        SQL — эвристика для корпусов без рёбер. Смешивать их молча нельзя,
        поэтому у каждого имени назван источник.

        Отдельно называется СЛЕПАЯ ЗОНА: места, где имя таблицы собирается во
        время выполнения (`FROM $table`, `FROM " . $t . "`). Без них ответ
        «таблица в коде не встречается» читался бы как «можно удалять», хотя
        статический разбор там просто бессилен.
        """
        if not getattr(self.cfg.db, "enabled", False):
            return self._db_disabled("db_cross")
        from . import db_ops

        env = self.make_env("db_cross")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        facts, detail = self._code_table_facts(rev)
        data = db_ops.cross_check(self.graph, rev, facts)
        env.result = {
            **data,
            "dynamic_sql": detail["dynamic"],
            "code_names": detail["names_in_code"],
        }
        env.found = bool(data.get("used_missing") or data.get("unused"))
        env.extra["used_sources"] = {
            "tables_in_code": detail["names_in_code"],
            "names_from_edges": detail["from_edges"],
            "edge_mentions": detail["edge_mentions"],
            "names_from_text_only": detail["from_text_only"],
            "edges_used": detail["edges_used"],
            "chunks_scanned": detail["chunks_scanned"],
            "chunks_skipped_large": detail["chunks_skipped_large"],
            "text_chars_scanned": detail["text_chars_scanned"],
            "dynamic_sites": detail["dynamic_sites"],
            "note": (
                "имена из рёбер — факт разбора кода (с видом доступа); имена "
                "«только из текста» — текстовый образец SQL, он может поймать имя "
                "в комментарии; «dynamic_sql» — места, где имя таблицы вычисляется "
                "во время выполнения и статически неизвестно"
            ),
        }
        if not detail["edges_used"]:
            env.limits.append(
                "рёбер @table: в ревизии нет (корпус собран до их появления): "
                "имена таблиц взяты только текстовым образцом — поможет переиндексация"
            )
        if detail["dynamic_sites"]:
            env.limits.append(
                f"мест с именем таблицы, вычисляемым во время выполнения: "
                f"{detail['dynamic_sites']} (полный список — в `dynamic_sql`); "
                f"по ним статический вывод «таблица не используется» недопустим"
            )
        if detail["chunks_skipped_large"]:
            env.limits.append(
                f"чанков крупнее {SV_SQL_MAX_CHUNK_CHARS} символов пропущено: "
                f"{detail['chunks_skipped_large']} — это выгрузки и минифицированные "
                f"библиотеки; SQL в них не разбирается намеренно"
            )
        if detail["text_scan_capped"]:
            env.limits.append(
                f"текстовый проход остановлен по бюджету {SV_SQL_TEXT_BUDGET} "
                f"символов: часть файлов не просмотрена, имена таблиц в них не "
                f"проверены"
            )
        if data.get("case_mismatch"):
            env.limits.append(
                f"имён, совпавших с базой только по регистру: "
                f"{len(data['case_mismatch'])} — на регистрозависимой базе такой "
                f"запрос таблицу не найдёт"
            )
        return env.to_dict()

    def _previous_rev(self, rev: str) -> str | None:
        """Предыдущая ревизия по номеру: порядок задаёт нумерация, не время.

        Таблица `rev_history` лежит в CONTROL-хранилище, а не в графе: первая
        редакция спрашивала её у графа и падала с `no such table: rev_history`
        (измерено). Это разные базы, и запрос обязан идти в свою.
        """
        try:
            row = self.control.conn.execute(
                "SELECT rev_id FROM rev_history WHERE rev_id < ? "
                "ORDER BY rev_id DESC LIMIT 1", (rev,)).fetchone()
        except Exception:
            return None
        if not row:
            return None
        try:
            return str(row["rev_id"])
        except Exception:
            return str(row[0])

    def _code_table_facts(self, rev: str) -> tuple[dict[str, dict], dict]:
        """Таблицы в коде С ДОКАЗАТЕЛЬСТВАМИ: что за имя, откуда и что с ним делают.

        Два источника, и они не равноценны:

          * **рёбра `@table:`** — их ставит извлекатель языка (PHP/Perl/SQL)
            после разбора литерала: имя, вид доступа (`select`, `insert`,
            `update`, `delete`, `ddl`) и способ вызова вычислены грамматикой.
            Это ФАКТ из кода;
          * **текстовый образец** — разбор законченных SQL-конструкций по
            сохранённому тексту чанков. Нужен для корпусов, собранных до
            появления рёбер, и как дополнение там, где извлекатель литерал не
            увидел. Это ЭВРИСТИКА (замер: 73 ложные находки на 86 таблиц, см.
            ловушку 31) — поэтому имена «только из текста» отдаются отдельно.

        Зачем ФАКТЫ, а не имена. Ответ «таблица X не найдена в базе» бесполезен,
        если агент не может проверить, откуда взялось имя: строка в комментарии
        и настоящий `INSERT INTO` выглядят одинаково. Поэтому каждое имя несёт
        `path:line` и текст конструкции, а для рёбер — ещё и вид доступа.

        Возврат: (`facts` по имени в нижнем регистре, разбор по источникам).
        Каждый факт: `{"name", "edges": [{path, line, access, via, sql}],
        "text": [{path, line, sql}]}`.
        """
        facts: dict[str, dict] = {}

        def fact(name: str) -> dict:
            key = name.lower()
            item = facts.get(key)
            if item is None:
                item = {"name": name, "edges": [], "text": []}
                facts[key] = item
            return item

        # --- 1. Рёбра: факт разбора кода ---
        edges_used = 0
        try:
            for row in self.graph.execute(
                "SELECT dst, props, evidence_path, evidence_line FROM edge"
                " WHERE rev_id = ? AND dst >= '@table:' AND dst < '@tablf'",
                (rev,),
            ).fetchall():
                name = str(row["dst"])[len("@table:"):].strip()
                if not name or name.startswith("_"):
                    continue
                props: dict = {}
                raw = row["props"]
                if raw:
                    try:
                        props = _json.loads(raw) if isinstance(raw, str) else dict(raw)
                    except Exception:
                        props = {}
                access = str(props.get("access") or props.get("write") or "").strip()
                item = fact(name)
                item["edges"].append({
                    "path": str(row["evidence_path"] or ""),
                    "line": row["evidence_line"],
                    "access": access,
                    "via": str(props.get("via") or ""),
                    "sql": str(props.get("sql") or "")[:160],
                })
                edges_used += 1
        except Exception:
            pass

        # --- 2. Текст чанков: имена, доказательства и СЛЕПЫЕ ЗОНЫ ---
        #
        # Отбор чанков идёт через FTS, а не полным проходом: на BWO полный
        # проход 101 957 чанков занимал 41 с, и операция становилась
        # непригодной для вопроса «перед тем как писать SQL». Фразовый отбор по
        # ключевым словам SQL берёт только те чанки, где запрос вообще может
        # быть, и стоит доли секунды.
        #
        # Слой баз (`db://…`) исключён сознательно: это описания таблиц, а не
        # код. Если считать их «кодом», каждая таблица «используется» сама
        # собой, и сверка «код ↔ база» теряет смысл.
        text_names: set[str] = set()
        dynamic: list[dict] = []
        chunks = 0
        skipped_large = 0
        scanned_chars = 0
        capped = False
        method = "fts"
        sql = (
            "SELECT t.text, m.path, COALESCE(m.start_line, 1) AS start_line,"
            " COALESCE(m.lang, '') AS lang"
            " FROM ft_chunk f"
            " JOIN chunk_map m ON m.rev_id = f.rev_id AND m.chunk_id = f.chunk_id"
            " JOIN chunk_text t ON t.rev_id = f.rev_id AND t.chunk_id = f.chunk_id"
            " WHERE f.rev_id = ? AND ft_chunk MATCH ?"
            " AND m.path NOT LIKE 'db://%'"
            # Порядок — от МАЛЕНЬКИХ чанков к большим: тогда бюджет символов
            # тратится на файлы, которые разработчик правит, а не на выгрузку
            # на 110 МБ, которая всё равно будет пропущена по размеру.
            " ORDER BY LENGTH(t.text) ASC LIMIT ?"
        )
        try:
            rows = self.lexvec.conn.execute(
                sql, (rev, SV_SQL_FTS_QUERY, SV_SQL_CHUNK_LIMIT)).fetchall()
        except Exception:
            # FTS может быть недоступен (старое хранилище): тогда честный
            # полный проход, но с ограничением и названным способом отбора.
            method = "scan"
            try:
                rows = self.lexvec.conn.execute(
                    "SELECT t.text, m.path, COALESCE(m.start_line, 1) AS start_line,"
                    " COALESCE(m.lang, '') AS lang"
                    " FROM chunk_text t LEFT JOIN chunk_map m"
                    " ON m.rev_id = t.rev_id AND m.chunk_id = t.chunk_id"
                    " WHERE t.rev_id = ? AND t.path NOT LIKE 'db://%' LIMIT ?",
                    (rev, SV_SQL_CHUNK_LIMIT)).fetchall()
            except Exception:
                rows = []
        for row in rows:
            text = row["text"] or ""
            if not text:
                continue
            if len(text) > SV_SQL_MAX_CHUNK_CHARS:
                skipped_large += 1
                continue
            if scanned_chars >= SV_SQL_TEXT_BUDGET:
                capped = True
                break
            scanned_chars += len(text)
            chunks += 1
            path = str(row["path"] or "")
            start_line = int(row["start_line"] or 1)
            lang = str(row["lang"] or "")
            for item in analysis.sql_table_names(text, start_line, lang=lang):
                rec = fact(item["name"])
                # Повтор того же места не добавляется: один и тот же литерал
                # попадает в несколько окон чанка при перехлёсте.
                if any(e["path"] == path and e["line"] == item["line"]
                       for e in rec["text"]):
                    continue
                rec["text"].append({"path": path, "line": item["line"],
                                    "sql": item["sql"]})
                text_names.add(item["name"].lower())
            for site in analysis.dynamic_sql_sites(text, start_line, lang=lang):
                dynamic.append({"path": path, **site})
        detail = {
            "from_edges": sum(1 for f in facts.values() if f["edges"]),
            "names_in_code": len(facts),
            "edge_mentions": edges_used,
            "from_text_only": len([
                n for n, f in facts.items() if f["text"] and not f["edges"]
            ]),
            "edges_used": edges_used > 0,
            "chunks_scanned": chunks,
            "chunks_skipped_large": skipped_large,
            "text_chars_scanned": scanned_chars,
            "text_scan_capped": capped,
            "text_method": method,
            "dynamic_sites": len(dynamic),
            "dynamic": dynamic[:100],
        }
        return facts, detail

    def _code_table_names(self, rev: str) -> tuple[set[str], dict]:
        """Совместимость: только множество имён (без доказательств).

        Оставлено как тонкая обёртка: у операции есть второй потребитель —
        проверка осмысленности сравнения, которой доказательства не нужны.
        """
        facts, detail = self._code_table_facts(rev)
        return {str(f["name"]) for f in facts.values()}, detail

    def usage_summary(self, since_session: bool = False,
                      agent: str | None = None,
                      agent_kind: str | None = None,
                      task: str | None = None,
                      scope: str = "",
                      session_id: str | None = None) -> dict:
        """Сводка использования (операция 18: статистика эффекта от внедрения).

        Три режима, заданных владельцем:
          * без параметров — общая по всем агентам;
          * `agent="AutoClaw"` — только этот агент;
          * `agent_kind="autoclaw"` — все агенты AutoClaw вместе.

        Плюс область (`scope`), которой не хватало интегратору (B7):
          * `scope="session"` — только эта сессия процесса (или `session_id`);
          * `scope="agent"` — только агент этого процесса;
          * `scope="all"` (по умолчанию) — весь журнал.

        Поле `calls_in_session` заполняется в режиме сессии: именно им
        проверяется утверждение «журнал видит мои вызовы». Если запись в журнал
        срывалась, в ответе будет ненулевое `write_failures` с причиной —
        потеря не выдаётся за «почти не пользовались».

        ВАЖНО: чтение сводки НЕ зависит от флага telemetry. Раньше здесь
        стояла проверка `if self.telemetry is None`, и любой вызов с
        telemetry=False (например диагностика или проверка) получал ответ
        «телеметрия отключена» — то есть нельзя было ПРОЧИТАТЬ статистику,
        не записав новую сессию. Это разные действия, и смешивать их нельзя:
        проверка статистики не должна её менять.

        Поэтому сводка читается прямо из журнала через ControlStore.
        """
        # Сводка читается независимо от того, пишется ли текущая сессия.
        if self.telemetry is not None:
            return self.telemetry.summary(
                since_session=since_session, agent=agent,
                agent_kind=agent_kind, task=task,
                scope=scope, session_id=session_id,
            )
        # Телеметрия выключена: сводка всё равно читается из журнала —
        # проверка статистики не должна её менять.
        #
        # Раньше здесь создавался «читатель» без вызова _ensure_schema, и это
        # давало падение `no such column: task` на корпусе, где за последнюю
        # миграцию ни один вызов не писал телеметрию: схема журнала создаётся
        # и дополняется только в Telemetry.__init__, а сводка сразу
        # обращается к колонкам agent/agent_kind/task. Замер: на корпусе
        # z.batteryservice.ru usage через фасад с telemetry=False падал,
        # хотя с telemetry=True тот же вызов работал — то есть ответ
        # зависел от служебного флага, а не от данных.
        #
        # Поэтому схема и догоняющая миграция выполняются явно (только они,
        # без старта сессии): чтение статистики не должно добавлять запись
        # в тот журнал, который она же и показывает.
        from .telemetry import Telemetry

        reader = Telemetry.for_reading(self.control)
        return reader.summary(
            since_session=since_session, agent=agent,
            agent_kind=agent_kind, task=task,
            scope=scope, session_id=session_id,
        )

    # ---------------- сторож и реестр ----------------

    def op_freshness(self, force: bool = False, auto_reindex: bool = False,
                     reindex: bool = False) -> dict:
        """20. Свежесть индекса: совпадает ли контрольная сумма корпуса с кодом.

        Смысл операции — дать агенту явный ответ, можно ли доверять фактам
        прямо сейчас. При force=true проверка идёт минуя кэш: это нужно сразу
        после правки кода, чтобы убедиться, что реиндексация сработала.

        ПО УМОЛЧАНИЮ ТОЛЬКО ЧТЕНИЕ (freshness-read-only). Замер A/B
        MD.Viewer.Windows: `freshness --force` внутри вызова переиндексировал
        корпус за 7–12 с и менял ревизию (rev-0004→5→6), ломая R3 аудита
        (rev_before == rev_after). Теперь при расхождении операция отвечает
        stale + причиной + рекомендацией (ensure/reindex/--reindex) и НЕ
        трогает индекс. Пересборка — только явным `reindex=True` (CLI
        `freshness --reindex`) либо отдельной командой index/reindex: тогда в
        ответе reindex_seconds и rev_change (до/после), а в A/B-режиме событие
        пишется в measure.jsonl (`freshness_reindex`).
        """
        env = self.make_env("freshness")
        try:
            from . import watch as watch_mod

            do_reindex = bool(reindex or auto_reindex)
            rev_before = self.current_rev() or ""
            fresh = watch_mod.check(self.cfg, auto_reindex=do_reindex, force=force,
                                    lock_wait_sec=0.05)
            self._freshness = fresh.to_dict()
            result = fresh.to_dict()
            rev_after = self.current_rev() or ""
            result["read_only"] = not do_reindex
            result["rev_before"] = rev_before
            result["rev_after"] = rev_after
            result["rev_change"] = rev_before != rev_after
            if do_reindex:
                result["reindex_seconds"] = round(float(fresh.reindex_seconds), 2)
                result["explicit_reindex"] = True
                if fresh.reindexed:
                    try:
                        from . import measure as measure_mod

                        if measure_mod.enabled():
                            measure_mod.record(
                                op="freshness_reindex",
                                payload=util.dumps({
                                    "rev_before": rev_before,
                                    "rev_after": rev_after,
                                    "seconds": result["reindex_seconds"],
                                }),
                                ms=float(fresh.reindex_seconds) * 1000.0,
                                found=True, stale=False, rev=rev_after,
                                exit_code=0, phase=self.measure_phase,
                                query_id=self.measure_query,
                                args_text="freshness --reindex",
                            )
                    except Exception:  # noqa: BLE001 — журнал не ломает ответ
                        pass
            elif fresh.stale:
                result["stale_reason"] = fresh.note or "корпус изменился после индексации"
                result["recommendation"] = (
                    "запустите `ensure` / `reindex` (или `freshness --reindex`): "
                    "freshness только читает и сам индекс не меняет")
                env.extra["note"] = str(result["recommendation"])
            env.result = result
            # Свежесть подмешивается в сам ответ: операция обязана сообщать
            # состояние индекса так же, как и любая другая — чтобы наличие
            # поля freshness было единообразным во всех ответах.
            env.freshness = self._freshness
            env.found = True
        except Exception as exc:
            env.found = False
            env.error = f"{type(exc).__name__}: {exc}"
        return env.to_dict()

    def op_route(self, query: str, limit: int = 10, verify: bool = True) -> dict:
        """39. Маршрут: где лежат материалы и какой локальный индекс отвечает.

        Операция намеренно не читает содержимое файлов и не цитирует документы.
        Её ответ — кандидаты с причиной выбора и сведениями о локальном индексе.
        Провенанс `registry`, а не `index`: факты приходят из реестра разработок
        и карты метаданных, и выдавать их за факты индекса нельзя.
        """
        env = self.make_env("route", provenance="registry")
        from .route import route as build_route

        data = build_route(query, limit=limit, verify=verify)
        env.result = data
        env.found = bool(data.get("candidates"))
        env.freshness = self._freshness
        if not env.found:
            env.extra["suggest"] = ["sources", "map", "ensure"]
            env.extra["note"] = (
                "ни одного совпадения по имени/пути: карта может быть не построена, "
                "а вопрос — требовать поиска по содержимому (`search`)"
            )
        return env.to_dict()

    def op_neighbors(self, query: str = "", name: str = "", limit: int = 20,
                     per_corpus: int = 5, stack: str | list[str] | None = None,
                     min_shared: int = 1, with_text: bool = True,
                     verify: bool = True,
                     kinds: list[str] | None = None,
                     answer: bool = False) -> dict:
        """40. Соседние контуры: готовая реализация того же стека.

        Зачем операция. `search` отвечает только по текущему корпусу, `route`
        говорит «где лежит», не читая содержимого. Поэтому функция, уже
        работающая в соседнем проекте на том же стеке, писалась заново: агент
        не мог узнать о её существовании. Здесь поиск идёт по индексам
        СОСЕДНИХ корпусов, отобранных по ФАКТИЧЕСКОМУ стеку.

        Границы, которые нельзя размывать:
          * чужой корпус только читается (`readonly`), не переиндексируется и
            не меняется; отставший индекс помечается `stale` с причиной,
            восстановление — отдельное действие `ensure <корень>`;
          * у каждого хита СВОЯ `index_rev` — ревизия корпуса-источника;
            `index_rev` конверта относится только к текущему корпусу;
          * вектор применяется лишь там, где модель соседа совпадает с текущей:
            на чужой геометрии ранжирование было бы ложным, хотя выглядело бы
            работающим.
        """
        env = self.make_env("neighbors")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        from . import neighbors as neighbors_mod

        text = str(query or "").strip()
        vector = None
        if text and self.embedder.available():
            try:
                vector = self.embedder.embed_one(text)
            except Exception:  # noqa: BLE001 — без вектора остаётся лексика
                vector = None
        data = neighbors_mod.find(
            self.cfg, rev, query=text, name=str(name or ""), limit=limit,
            per_corpus=per_corpus, stack=stack, min_shared=min_shared,
            with_text=with_text, verify=verify, vector=vector,
            mine=neighbors_mod.lang_profile(self.graph, rev),
            kinds=kinds,
        )
        limits = data.pop("limits", [])
        env.limits.extend(limits)
        env.result = data
        env.found = bool(data.get("hits"))
        if not env.found:
            env.extra["suggest"] = ["search", "symbol", "route"]
            env.extra["note"] = (
                "готовой реализации в соседях не найдено: в skipped названо, "
                "кого не спросили и почему; стек можно задать явно (`stack`)"
            )
        if answer:
            items = [
                {"path": h.get("file") or h.get("path"), "line": h.get("start_line"),
                 "name": f"{h.get('corpus')}: {((h.get('symbol') or {}).get('fqn')) or h.get('source_kind')}"}
                for h in data.get("hits") or []
            ]
            self._answer_mode(env, "Готовые реализации в соседних корпусах того же стека", items)
        return env.to_dict()

    def op_catalog(self) -> dict:
        """21. Реестр разработок: что индексировано, когда, с какими суммами.

        Ответ на вопрос «разделены ли разработки»: у каждой записи свой корень,
        своя ревизия, своя контрольная сумма. Физически разработки разделены
        каталогами `.ragraf`, реестр лишь даёт сводную картину.
        """
        from .catalog import Catalog, CatalogError, Entry

        env = self.make_env("catalog")
        try:
            catalog = Catalog()
            catalog.load()
        except CatalogError as exc:
            env.found = False
            env.error = f"CatalogError: {exc}"
            return env.to_dict()
        cached = self._catalog_cache_read(catalog.path)
        if cached is not None:
            env.result = cached
            env.freshness = self._freshness
            env.found = bool(cached.get("entries"))
            return env.to_dict()
        summary = catalog.summary()
        # По каждой разработке дополнительно сверяется состояние её корпуса.
        #
        # Замер 23.10.2026: прежняя редакция звала `watch_hashes` (полная сверка
        # контрольной суммы) по КАЖДОЙ из 36 записей, включая корпус AutoClaw на
        # 54 235 файлов, — ответ стоил 242 255 мс. Здесь та же мысль, но по
        # порядку цены: сначала отпечаток входа (путь+размер+mtime), и только
        # если он разошёлся — полная сверка. Совпал — состояние названо
        # `hash_matches=True` с пометкой `verified_by="fingerprint"`, потому что
        # содержимое доказано отпечатком, а не хешем.
        def _verify(row: dict) -> dict:
            """Состояние одного корпуса: отпечаток, при расхождении — хеш."""
            out: dict = {"hash_matches": None}
            entry = Entry.from_dict(row)
            if not entry.root or not entry.config:
                return out
            # Сверять нечего: ревизии нет, значит индекс не строился. Прежняя
            # редакция в этом случае считала полную сумму корпуса — для записи
            # AutoClaw (54 235 файлов) это стоило минуты на каждый вызов.
            if not entry.rev_id:
                out["verified_by"] = "not_indexed"
                return out
            try:
                from pathlib import Path as _Path

                from . import corpus as _corpus
                from . import watch as _watch
                from .config import load as _load

                cfg_path = _Path(entry.config)
                if not cfg_path.exists():
                    return {"check_error": "конфиг не найден"}
                peer = _load(cfg_path)
                saved = _watch.read_fingerprint(peer)
                fingerprint_now, files_now, _bytes = _corpus.stat_fingerprint(peer)
                out["files_now"] = files_now
                if saved and saved.get("fingerprint") and \
                        fingerprint_now == saved.get("fingerprint") and entry.corpus_hash:
                    out["hash_matches"] = True
                    out["verified_by"] = "fingerprint"
                else:
                    # Отпечаток разошёлся — содержимое уже не то, что
                    # проиндексировано. Полная сверка хешей здесь отвечала бы на
                    # тот же вопрос за чтение всех файлов корпуса; она остаётся
                    # в `drift` и `check`, где нужен ещё и перечень изменённых
                    # файлов. Здесь достаточно констатации.
                    out["hash_matches"] = bool(entry.corpus_hash) and False
                    out["verified_by"] = "fingerprint_changed"
                if entry.config_hash:
                    out["config_matches"] = bool(peer.config_hash == entry.config_hash)
            except Exception as exc:  # noqa: BLE001
                out["check_error"] = f"{type(exc).__name__}: {exc}"
            return out

        # Обход корпусов независим, поэтому идёт параллельно: обход дерева —
        # ввод-вывод, и 36 последовательных обходов складывались в минуты.
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=8) as pool:
            verdicts = list(pool.map(_verify, summary["entries"]))
        for row, verdict in zip(summary["entries"], verdicts, strict=False):
            row.update(verdict)
        env.result = summary
        self._catalog_cache_write(catalog.path, summary)
        # Реестр тоже сообщает состояние своего индекса в том же поле — контракт
        # ответа единый для всех операций.
        env.freshness = self._freshness
        env.found = bool(summary["entries"])
        if not env.found:
            env.extra["suggest"] = ["index"]
            env.extra["note"] = "реестр пуст: ни одна разработка не зарегистрирована"
        return env.to_dict()

    # ---------------- кэш ответа catalog (шаг 0.4) ----------------

    def _catalog_cache_path(self) -> object:
        from pathlib import Path as _Path

        return _Path(self.cfg.index_dir) / "catalog_snapshot.json"

    def _catalog_cache_read(self, catalog_path) -> dict | None:
        """Кэш ответа `catalog`, годный только для того же файла реестра.

        Реестр правится тремя путями (CLI, сторож, ensure) — все они идут через
        `Catalog.record_run`/`save`, а `save` обновляет `updated_at` и время
        правки файла. Поэтому признак годности здесь двойной: TTL и неизменность
        файла реестра. Правка реестра любым путём кэш обесценивает.
        """
        try:
            from pathlib import Path as _Path

            from . import util as _util

            data = _util.read_json(self._catalog_cache_path(), default=None)
            if not isinstance(data, dict):
                return None
            if (time.time() - float(data.get("ts") or 0)) > CATALOG_CACHE_TTL_SEC:
                return None
            try:
                mtime = int(_Path(catalog_path).stat().st_mtime_ns)
            except OSError:
                return None
            if int(data.get("catalog_mtime_ns") or 0) != mtime:
                return None
            entries = data.get("entries")
            if not isinstance(entries, dict) or not isinstance(entries.get("entries"), list):
                return None
            out = dict(entries)
            for row in out["entries"]:
                row["cache"] = "catalog"
            return out
        except Exception:  # noqa: BLE001 — кэш не имеет права ломать ответ
            return None

    def _catalog_cache_write(self, catalog_path, summary: dict) -> None:
        """Сохранить ответ для повторных вызовов. Ошибка записи не критична."""
        try:
            from pathlib import Path as _Path

            from . import util as _util

            mtime = int(_Path(catalog_path).stat().st_mtime_ns)
            _util.write_json(self._catalog_cache_path(), {
                "ts": time.time(),
                "catalog_mtime_ns": mtime,
                "entries": summary,
            })
        except Exception:  # noqa: BLE001
            pass

    def _run_guard(self) -> None:
        """Сверить контрольные суммы и при необходимости переиндексировать.

        Ошибка сторожа НЕ ломает работу: если проверка или реиндексация не
        удалась, ответ помечается «индекс устарел» с причиной, и агент сам
        решает, доверять ли фактам. Молчаливая выдача старых фактов запрещена
        (ФТ-28, I3): именно она порождает выводы о коде, которого уже нет.
        """
        try:
            from . import watch as watch_mod

            fresh = watch_mod.check(self.cfg, auto_reindex=self.reindex_on_read,
                                    lock_wait_sec=0.05)
            self.category = fresh.category
            self._freshness = fresh.to_dict()
            self._fresh_checked_at = time.time()
            if fresh.reindexed:
                # Индекс перестроен — соединение переоткрывается, иначе фасад
                # продолжит читать прежние файлы базы и отдаст старые факты.
                try:
                    self.graph.close()
                except Exception:
                    pass
                self.graph = store.connect(self.cfg.graph_db, readonly=True)
                self._rev_cache = None
                self._drift_cache = None
        except Exception as exc:
            self._freshness = {
                "checked": False,
                "stale": True,
                "warning": f"проверка свежести не выполнена: {type(exc).__name__}",
            }

    # ---------------- конверт ----------------

    def rev_info(self) -> dict:
        """Информация об активной ревизии — с проверкой, не сменилась ли она.

        ПОЧЕМУ С ПРОВЕРКОЙ. `rev.json` читался один раз и кэшировался навсегда;
        сбрасывался кэш только тогда, когда ПОЛНАЯ проверка свежести сообщала
        `reindexed=True`. Быстрый путь по отпечатку входа возвращался раньше и
        кэш не трогал — поэтому долгоживущий процесс (MCP-сервер) после
        переиндексации ДРУГИМ процессом продолжал отвечать прошлым состоянием.
        Замер 14.10.2026: фасад видел `rev-0120`, когда на диске уже был
        `rev-0121`; если данные старой ревизии успевали удалиться ротацией,
        ответы становились пустыми (`rev: null`, `counts: 0`), а
        `index_status` при этом объявлял `healthy: true` — то есть «зелёная
        проверка, которая ничего не осмотрела».

        Цена проверки — один `stat` файла на вызов; перечитывание происходит
        только при смене времени правки или размера.
        """
        path = self.cfg.rev_file
        try:
            stat = os.stat(path)
            stamp: tuple[int, int] | None = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            stamp = None
        if self._rev_cache is None:
            self._rev_cache = util.read_json(path, default=None) or {}
            self._rev_stat = stamp
            # Паспорт проверяется и на ПЕРВОМ чтении. Измерено на инвариантах
            # 29.11.2026: после переиндексации сброшенный кэш отдавал указатель
            # `rev-0001` при запечатанной `rev-0004`, а следующий вызов — ещё и
            # прежний `_rev_guard`. Пробы читали удалённую ревизию и объявляли
            # живую связь нарушенной — то есть ложное нарушение откатывало
            # здоровую мутацию.
            self._rev_guard = self._guard_rev_pointer(self._rev_cache)
            return self._rev_guard
        if stamp != self._rev_stat:
            # Ревизия сменилась в другом процессе: переоткрываем соединения,
            # иначе фасад продолжит читать прежние файлы хранилищ.
            self._reopen_stores()
            self._rev_cache = util.read_json(path, default=None) or {}
            self._rev_stat = stamp
            self._rev_guard = self._guard_rev_pointer(self._rev_cache)
        if getattr(self, "_rev_guard", None) is None:
            self._rev_guard = self._guard_rev_pointer(self._rev_cache)
        return self._rev_guard

    def _guard_rev_pointer(self, data: dict) -> dict:
        """Паспорт ревизии сверяется с ЗАПЕЧАТАННОЙ ревизией хранилища.

        Измерено 31.10.2026: `.ragraf/index/rev.json` называл `rev-1083`, которую
        ротация уже удалила (в `control.rev_history` у неё `state=rotated`), тогда
        как активной была `rev-1087`. Фасад верил указателю, отвечал «ревизия без
        данных: файлов 0, узлов 0, чанков 0», и проверки чекера
        (`edge kinds and heuristic share are disclosed`, `edition layer …`)
        осматривали НОЛЬ рёбер, объявляя находкой пустоту. Причина класса уже
        описана в этом файле (14.10.2026): указатель — ускорение, а не источник
        правды. Активную ревизию выбирает хранилище (`store.active_revision`),
        и здесь этот выбор проверяется, а расхождение называется.
        """
        try:
            from . import store as store_mod

            active, _skipped = store_mod.active_revision(self.graph)
        except Exception:  # noqa: BLE001 — непрочитанное хранилище не меняет ответ
            return data
        return rev_pointer_guard(data, active)

    def _reopen_stores(self) -> None:
        """Переоткрыть хранилища после смены ревизии другим процессом."""
        try:
            self.graph.close()
        except Exception:
            pass
        self.graph = store.connect(self.cfg.graph_db, readonly=True)
        try:
            self.lexvec.close()
            self.lexvec = LexVecStore(self.cfg)
        except Exception:
            pass
        # Кэши, привязанные к ревизии, больше не верны.
        self._drift_cache = None
        self._graph_cache = None
        self._fresh_checked_at = 0.0

    def current_rev(self) -> str | None:
        rev = self.rev_info().get("rev_id")
        return str(rev) if rev else None

    def capability(self) -> str:
        info = self.rev_info()
        cap = info.get("capability")
        return str(cap) if cap else "degraded"

    def capability_joern_used(self) -> bool:
        """Использовался ли граф свойств кода при индексации этой ревизии.

        Нужно, чтобы объяснить отказ операции, не называя режим наугад: у
        неполного режима (`partial`) и у полного отказа (`degraded`) причины
        разные, и текст сообщения обязан их различать.
        """
        return bool(self.rev_info().get("joern_used"))

    def drift_summary(self, fresh: bool = False) -> dict:
        """Сводка расхождений по активной ревизии.

        `fresh=True` обходит кэш экземпляра. Журнал `drift_entry` живёт в
        `control.sqlite` и пополняется ПОСЛЕ индексации, а фасад в сервере живёт
        минутами: закэшированная сводка назвала бы прошлое текущим. Поэтому
        путь снимка статуса (12.12.2026) читает её заново — замер: 0,2 мс.
        """
        if self._drift_cache is not None and not fresh:
            return self._drift_cache
        rev = self.current_rev()
        if not rev:
            self._drift_cache = {"files": 0, "symbols": 0, "entries": 0}
            return self._drift_cache
        rows = self.control.conn.execute(
            """SELECT path, kind, symbols_added, symbols_removed, symbols_changed
               FROM drift_entry WHERE index_rev = ? ORDER BY id DESC""",
            (rev,),
        ).fetchall()
        # Берётся ПОСЛЕДНЯЯ запись каждого пути: путь, вернувшийся к
        # проиндексированному состоянию (`restored`), из сводки выпадает —
        # снятое предупреждение не должно считаться расхождением.
        latest: dict[str, object] = {}
        for r in rows:
            latest.setdefault(str(r["path"]), r)
        rows = [r for r in latest.values() if str(r["kind"]) != "restored"]
        paths = {str(r["path"]) for r in rows}
        symbols = 0
        for r in rows:
            for col in ("symbols_added", "symbols_removed", "symbols_changed"):
                val = r[col]
                if val:
                    try:
                        symbols += len(util.loads(val))
                    except Exception:
                        pass
        self._drift_cache = {"files": len(paths), "symbols": symbols, "entries": len(rows)}
        return self._drift_cache

    def stale_paths(self) -> dict[str, dict]:
        rev = self.current_rev()
        if not rev:
            return {}
        rows = self.control.conn.execute(
            """SELECT path, kind, ts, id FROM drift_entry
               WHERE index_rev = ? ORDER BY id DESC""",
            (rev,),
        ).fetchall()
        out: dict[str, dict] = {}
        for r in rows:
            p = str(r["path"])
            if p in out:
                continue
            if r["kind"] == "restored":
                # Последняя запись по пути — «файл вернулся». Предупреждения нет,
                # но и место в словаре занято: ниже по id лежит уже закрытая история.
                out[p] = {"path": p, "reason": "restored", "since": r["ts"],
                          "entry_id": int(r["id"]), "resolved": True}
                continue
            out[p] = {"path": p, "reason": f"{r['kind']} после {rev}", "since": r["ts"],
                      "entry_id": int(r["id"]), "suggest": "live_read"}
        return {k: v for k, v in out.items() if not v.get("resolved")}

    def _read_progress(self) -> dict:
        """Прогресс текущего (или последнего) прогона — из `progress.json`.

        Файл пишет индексатор (`Indexer._progress`), а читает его каждый, кто
        спрашивает состояние: `status`, `index_status`, `locks`, панель.
        Поле `live` говорит, идёт ли прогон СЕЙЧАС: цифры без этого признака
        можно принять за текущие, хотя они от прошлого прогона.
        """
        from . import proc_lifecycle

        path = self.cfg.index_dir / "progress.json"
        try:
            data = util.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 — нет файла — нет прогресса
            return {}
        if not isinstance(data, dict) or not data:
            return {}
        pid = int(data.get("pid") or 0)
        data["live"] = bool(pid and not data.get("finished")
                            and proc_lifecycle._alive(pid))
        return data

    def _glossary(self):
        """Глоссарий терминов, прочитанный один раз на фасад.

        Файл неизменяем во время работы, а разбор YAML на каждом запросе — это
        десятки миллисекунд на хит, которые ничего не дают.
        """
        cached = getattr(self, "_glossary_cache", None)
        if cached is not None:
            return cached
        from . import glossary as glossary_mod

        book = glossary_mod.load()
        self._glossary_cache = book
        return book

    def corpus_vocabulary(self, rev: str) -> tuple[set[str], set[str]]:
        """Слова имён корпуса и языки ревизии — один раз на ревизию.

        Словарь имён — ограничитель расширения (`glossary.expand(vocab=…)`):
        без него «лицензия» → `license` тянула бы термин, которого в этом коде
        нет. Языки нужны, чтобы не применять раздел CSS к корпусу на C#.

        Цена: один проход по `node.name` без учёта заглушек. На 8 тыс. узлов —
        единицы миллисекунд; кэш привязан к ревизии, чтобы после переиндексации
        словарь не остался прошлым.
        """
        cached = getattr(self, "_vocab_cache", None)
        if cached is not None and cached.get("rev") == rev:
            return cached["vocab"], cached["langs"]
        from . import glossary as glossary_mod

        names: list[str] = []
        try:
            rows = self.graph.execute(
                "SELECT name FROM node WHERE rev_id = ?"
                " AND kind NOT IN ('file','external') AND name IS NOT NULL", (rev,))
            names = [str(r["name"]) for r in rows]
        except Exception:  # noqa: BLE001 — без словаря расширение просто не сузится
            names = []
        vocab = glossary_mod.corpus_vocabulary(names)
        langs: set[str] = set()
        try:
            langs = {str(r["lang"]) for r in self.graph.execute(
                "SELECT DISTINCT lang FROM file WHERE rev_id = ?", (rev,))
                if r["lang"]}
        except Exception:  # noqa: BLE001
            langs = set()
        self._vocab_cache = {"rev": rev, "vocab": vocab, "langs": langs}
        return vocab, langs

    def canon_notes(self) -> dict:
        """Карта копий на текущую ревизию (W3): считается один раз на фасад.

        Кэш привязан к ревизии: после переиндексации карта пересчитывается,
        иначе выдача пометила бы копией файл, которого уже нет.
        """
        rev = self.current_rev() or ""
        if not rev:
            return {}
        cached = self._canon_cache
        if cached is not None and cached.get("rev") == rev:
            return cached.get("notes") or {}
        try:
            from . import canon as canon_mod

            notes = canon_mod.from_graph(self.graph, rev, getattr(self.cfg, "canon", []) or [])
        except Exception:  # noqa: BLE001 — пометка копий не имеет права ронять ответ
            notes = {}
        self._canon_cache = {"rev": rev, "notes": notes}
        return notes

    def make_env(self, op: str, provenance: str = "index") -> Envelope:
        state = self.edition_state()
        info = self.rev_info() or {}
        rev = str(info.get("rev_id") or "") or None
        try:
            from . import inlets as inlets_mod

            composite = inlets_mod.composite_rev(info.get("inlets") or {}, fallback=rev or "")
        except Exception:  # noqa: BLE001 — составная ревизия не имеет права ронять конверт
            composite = ""
        return Envelope(
            op=op,
            index_rev=rev,
            index_rev_composite=composite,
            capability=self.capability(),
            drift=self.drift_summary(),
            provenance=provenance,
            freshness=self._freshness,
            edition=state.effective,
            features=list(state.features),
            edition_notes=list(state.notes),
        )

    def attach_stale(self, env: Envelope, paths: list[str]) -> Envelope:
        """Пометка stale для затронутых путей (ФТ-28). Никогда не молчаливая (I3)."""
        stale = self.stale_paths()
        for p in paths:
            hit = stale.get(util.to_posix(p))
            if hit and hit not in env.stale_warnings:
                env.stale_warnings.append(hit)
        return env

    # ---------------- операции ----------------

    def _inlet_state(self, rev: str) -> dict:
        """Входы активной ревизии: файлы и суммы по таблице `file`.

        Суммы считаются тем же правилом, что `corpus_hash` и суммы скана
        (`inlets.inlet_hashes`), поэтому `all.hash` совпадает с суммой
        ревизии, а расхождение с `freshness.inlet_hashes` — реальное
        расхождение входов, а не разница формул. Ошибка чтения не роняет статус:
        блок получает `error` с причиной.
        """
        try:
            from . import inlets as inlets_mod

            rows = self.graph.execute(
                "SELECT path, sha256 FROM file WHERE rev_id = ?", (rev,)
            ).fetchall()
            pairs = [(str(r["path"]), str(r["sha256"])) for r in rows]
            hashes = inlets_mod.inlet_hashes(pairs)
            counts = {name: 0 for name in inlets_mod.INLETS}
            for path, _digest in pairs:
                counts[inlets_mod.inlet_of(path)] = (
                    counts.get(inlets_mod.inlet_of(path), 0) + 1)
            # Две ревизии входа (code-docs-split, срез 5): у каждого входа своя
            # последняя ревизия — `rev.json.inlets` (карта пишется при
            # запечатывании). Нет карты (ревизия до разделения) — оба входа
            # названы самой ревизией.
            inlet_revs = (self.rev_info() or {}).get("inlets") or {}
            out = {name: {"files": counts.get(name, 0), "hash": hashes.get(name, ""),
                          "rev": str(inlet_revs.get(name) or rev or "")}
                   for name in inlets_mod.INLETS}
            out["all"] = {"files": len(pairs), "hash": hashes.get("all", ""),
                          "rev": str(rev or "")}
            return out
        except Exception as exc:  # noqa: BLE001 — блок не имеет права ронять статус
            return {"error": f"{type(exc).__name__}: {exc}"}

    def op_index_status(self) -> dict:
        """13. Состояние ревизии, покрытие, деградация, размер журнала.

        Быстрый путь (шаг 0.3 плана). Полный расчёт стоит измеренные 4 630 мс:
        `graph_compute_state` поднимает torch (2 401 мс на импорт) и считает
        PageRank по графу, `_quality` читает сэмпл векторов. Между тем состав
        ответа меняется ТОЛЬКО при индексации, поэтому он записывается снимком
        рядом с ревизией, а снимок признаётся годным лишь при совпадении
        ревизии и времени правки обоих хранилищ. Не совпало — считается заново,
        и снимок перезаписывается: устаревший статус не отдаётся никогда.
        """
        env = self.make_env("index_status")
        rev = self.current_rev()
        if not rev:
            env.found = False
            env.error = "индекс не создан: выполните ragraf index"
            return env.to_dict()
        cached = self._status_snapshot_read(rev)
        if cached is not None:
            # Изменчивая часть `control.sqlite` считается живьём: иначе запись
            # телеметрии (она идёт на каждый вызов) обесценивала бы снимок
            # всегда — замер 11.12.2026: 3 660 мс на втором вызове.
            cached = self._status_live_refresh(cached)
            cached["freshness"] = self._freshness
            # Прогресс живёт ВНЕ снимка: он меняется каждую секунду, а снимок —
            # только по индексации. Читается всегда и только здесь.
            progress = self._read_progress()
            if progress:
                cached.setdefault("result", {})["progress"] = progress
            return cached
        cov = self._coverage(rev)
        row = self.graph.execute(
            "SELECT rev_id, parent_rev, created_at, state, capability, joern_used,"
            " file_count, node_count, edge_count, corpus_hash, config_hash, extractor_versions"
            " FROM rev WHERE rev_id = ?",
            (rev,),
        ).fetchone()
        stages = [
            {"stage": r["stage"], "seconds": r["seconds"], "items": r["items"], "note": r["note"]}
            for r in self.graph.execute(
                "SELECT stage, seconds, items, note FROM stage_timing WHERE rev_id = ?"
                " ORDER BY rowid",
                (rev,),
            ).fetchall()
        ]
        lex_counts = self.lexvec.counts(rev)
        # Векторы ревизии считаются в `lexvec.counts` под ключом `vec_chunk`
        # (пересечение её chunk_id с содержимым vec0, см. docstring метода).
        # Прежде здесь читался ключ `vectors`, которого counts не возвращает
        # НИКОГДА: статус объявлял «вектор НЕДОСТУПЕН» при 22 406 живых векторах
        # в собственной ревизии и 31 154 в CONBAT rev-0013 (замер 30.11.2026),
        # а проверка качества на том же состоянии печатала ok с тем же числом —
        # отчёт расходился сам с собой. Это и был блокер замера «векторный чанк».
        vectors_in_rev = int(lex_counts.get("vec_chunk") or 0)
        # capability-degraded-reason: режим CPG и причина его отключения из
        # паспорта ревизии (rev.json). Пустая причина — CPG собиралась или
        # ревизия до этой версии; тогда различать нечего.
        cpg_src = (self.rev_info() or {}).get("cpg") or {}
        cpg_view = {
            "mode": str(cpg_src.get("mode") or ""),
            "used": bool(cpg_src.get("used")),
            "calls_added": int(cpg_src.get("calls_added") or 0),
            "carried_from": cpg_src.get("carried_from"),
            "downgraded": bool(cpg_src.get("downgraded")),
            "disabled_reason": str(cpg_src.get("disabled_reason") or ""),
            "initiator": str(cpg_src.get("initiator") or ""),
            "downgrade_reason": str(cpg_src.get("downgrade_reason") or ""),
        }
        env.result = {
            "rev": dict(row) if row else None,
            "coverage": cov,
            "stages": stages,
            "lexvec": lex_counts,
            "cpg": cpg_view,
            # Три разных факта, которые раньше сливались в один. `vector_library`
            # — расширение/модель на месте; `vectors_indexed` — векторы реально
            # лежат в ревизии; `vector_available` оставлено ради совместимости и
            # теперь означает ровно «поиск по смыслу возможен на этой ревизии».
            "vector_library": self.lexvec.vec_ok,
            "vectors_indexed": vectors_in_rev,
            "vector_available": bool(self.lexvec.vec_ok and vectors_in_rev > 0),
            "vector_note": (
                ""
                if self.lexvec.vec_ok and vectors_in_rev > 0
                else ("библиотека и модель на месте, но векторов в ревизии нет: "
                      "поиск идёт по лексике"
                      if self.lexvec.vec_ok
                      else "векторный поиск недоступен: нет библиотеки или модели")
            ),
            "embedding_model": self.embedder.model_name,
            "drift": self.drift_summary(),
            "project": self.cfg.project,
            "root": util.to_posix(self.cfg.root),
            # Графовый вычислитель: где считаются алгоритмы и почему. Настройка
            # `graph_gpu` без этого поля была бы значением без наблюдаемого
            # эффекта — а так видно, сработала карта, сработал порог или помешал
            # отсутствующий torch.
            "graph_compute": self.graph_compute_state(),
            # U7: показатели качества индекса. Зачем: три дефекта на полигоне
            # (нулевые оценки векторов, чанк в 11 331 токен, потеря docblock)
            # выглядели как «пустой результат», а не как ошибка, и обнаруживались
            # только случайно. Здесь они видны сразу.
            "quality": self._quality(rev),
            # Доказательность графа: виды рёбер, доля эвристики и её бюджет.
            # Без этого поля агент видит «derived: 55 034» и не знает, что именно
            # выведено — а 75,2 % рёбер проекта это вывод по имени.
            "edge_kinds": self._edge_kinds(rev),
            # Хранилище: объём, свободные страницы и хвосты ротации.
            # Без этого блока 8-гигабайтный файл при трёх ревизиях данных
            # выглядел как норма.
            "storage": self._storage(rev),
            # Разбор: сколько файлов не разобралось и почему. Замер 03.12.2026:
            # `ensure` отрапортовал успех при 710 неразобранных файлах из 958,
            # а причина лежала в `file.parse_note` и наружу не шла.
            "parse": self._parse_health(rev, cov),
            # Входы корпуса: файлы и суммы «код»/«документы» активной ревизии —
            # свежесть каждого входа видна отдельно (code-docs-split).
            "inlets": self._inlet_state(rev),
            "index_rev_composite": env.index_rev_composite,
            # Паспорт сборки эмбеддера и вердикт последней пробы дрейфа
            # (embedding-drift-probe): vector_state = ok|degraded|stale|unknown.
            "embedding": self._embedding_state(),
        }
        env.extra["counts"] = {
            "files": int(row["file_count"]) if row else 0,
            "nodes": int(row["node_count"]) if row else 0,
            "edges": int(row["edge_count"]) if row else 0,
        }
        # Часть файлов разобрана неполно (partial): это предупреждение, а не
        # «зелёный статус» — раньше виделись только полностью проваленные.
        _parse_block = env.result.get("parse") or {}
        if _parse_block.get("partial_warning"):
            env.limits.append(str(_parse_block["partial_warning"]))
        # revision-counters-single-source: один источник счётчиков — таблицы
        # graph.sqlite; coverage, edge_kinds и rev_history обязаны с ними
        # совпадать. Расхождение — не молчаливая цифра, а предупреждение.
        try:
            from .indexer import revision_counter_check

            _cc = revision_counter_check(self.graph, self.control.conn, rev)
        except Exception as exc:  # noqa: BLE001 — сверка не ломает статус
            _cc = {"ok": False,
                   "problems": [f"сверка не выполнена: {type(exc).__name__}: {exc}"]}
        env.result["counter_check"] = _cc
        if not _cc.get("ok"):
            _cc_msg = ("счётчики ревизии расходятся: "
                       + "; ".join(str(p) for p in (_cc.get("problems") or [])[:3]))
            env.limits.append(_cc_msg)
            _q = env.result.get("quality")
            if isinstance(_q, dict):
                _probs = list(_q.get("problems") or [])
                _probs.append(_cc_msg)
                _q["problems"] = _probs
                _q["healthy"] = False
        # «Зелёная проверка, которая ничего не осмотрела» — это провал, а не
        # здоровье. Ситуация наблюдалась 14.10.2026: ревизия сменена другим
        # процессом, данные старой удалены ротацией, и `index_status` отвечал
        # `rev: null`, `ft_chunk: 0`, `counts: 0` — и одновременно
        # `quality.healthy: true`. Теперь пустая ревизия называется сломанной.
        counts = env.extra["counts"]
        empty_rev = (
            (row is None)
            or (counts["files"] == 0 and counts["nodes"] == 0)
            or int((lex_counts or {}).get("ft_chunk") or 0) == 0
        )
        if empty_rev:
            quality = env.result.get("quality") or {}
            problems = list(quality.get("problems") or [])
            problems.append(
                "ревизия без данных: файлов "
                f"{counts['files']}, узлов {counts['nodes']}, чанков "
                f"{int((lex_counts or {}).get('ft_chunk') or 0)} — проверьте "
                "активную ревизию и переиндексацию (`check`); возможно, процесс "
                "держит ревизию, данные которой удалены ротацией"
            )
            quality["problems"] = problems
            quality["healthy"] = False
            env.result["quality"] = quality
            env.limits.append(problems[-1])
        payload = env.to_dict()
        self._status_snapshot_write(rev, payload)
        # В снимок прогресс не попадает (он живой), а в ответ — попадает;
        # агент, спросивший status во время переиндексации, видит стадию,
        # файлы, процент и оценку остатка.
        progress = self._read_progress()
        if progress:
            payload.setdefault("result", {})["progress"] = progress
        return payload

    # ---------------- снимок index_status (шаг 0.3) ----------------

    def _status_storages_stamp(self) -> dict:
        """Тяжёлый отпечаток: `graph` + `lexvec` и их `-wal`. По нему снимок годен.

        Почему в отпечатке ДВА хранилища, а не три. До 12.12.2026 здесь были все
        три, включая `control.sqlite`, и это было найдено дефектом 31.10.2026:
        ответ называл размер control **6 541 312** байт при фактических
        **6 586 368** — старый снимок отдавался за свежий. Но цена оказалась
        обратной: телеметрия пишет в `control.sqlite` на КАЖДЫЙ вызов (журнал
        `usage_call`), поэтому отпечаток менялся всегда и снимок не признавался
        годным НИ РАЗУ — замер 11.12.2026: второй `index_status` стоил
        3 660 мс вместо 4,6 мс без телеметрии.

        Решение: обесценивать снимок может только то, что меняет САМ ИНДЕКС,
        то есть `graph` и `lexvec` (вместе с их `-wal`: SQLite пишет сначала в
        журнал, и правка, ещё не перенесённая в основной файл, не меняет ни
        mtime, ни размер). Изменчивые части `control.sqlite` (размер файла,
        журнал качества, сводка расхождений) считаются живьём в
        `_status_live_refresh` — дешёвые `stat` + `COUNT`. Так размер control в
        ответе не может отстать ВООБЩЕ, а не «на одну правку». Сравниваются
        mtime И размер, по каждому файлу отдельно: `-wal` может вырасти, не
        тронув основной.
        """
        from pathlib import Path as _Path

        stamp: dict = {}
        for path in (self.cfg.graph_db, self.cfg.lexvec_db):
            base = _Path(path)
            for suffix in ("", "-wal"):
                item = _Path(str(base) + suffix)
                try:
                    info = item.stat()
                    stamp[f"{base.name}{suffix}"] = [int(info.st_mtime_ns), int(info.st_size)]
                except OSError:
                    stamp[f"{base.name}{suffix}"] = 0
        return stamp

    def _status_snapshot_read(self, rev: str) -> dict | None:
        """Снимок статуса, если он относится к ТЕКУЩЕЙ ревизии и хранилищам.

        Возвращает None при любом сомнении: снимок — ускорение, а не источник
        правды. Молчаливая выдача снимка от прежней ревизии была бы тем самым
        «зелёным отчётом, который ничего не осмотрел».
        """
        try:
            from pathlib import Path as _Path

            from . import util as _util

            path = _Path(self.cfg.index_dir) / "index_status_snapshot.json"
            data = _util.read_json(path, default=None)
            if not isinstance(data, dict):
                return None
            if int(data.get("status_version") or 0) != STATUS_SNAPSHOT_VERSION:
                # Снимок другой версии формата: в нём нет полей, которые ответ
                # обязан называть (например `edge_kinds`). Выдать его значило бы
                # отчитаться старым форматом за текущее состояние.
                return None
            if str(data.get("rev") or "") != str(rev or ""):
                return None
            if data.get("storages") != self._status_storages_stamp():
                return None
            payload = data.get("payload")
            if not isinstance(payload, dict):
                return None
            payload = dict(payload)
            payload["source"] = "snapshot"
            payload["snapshot_at"] = data.get("written_at")
            return payload
        except Exception:  # noqa: BLE001 — снимок не имеет права ломать статус
            return None

    def _status_snapshot_write(self, rev: str, payload: dict) -> None:
        """Записать снимок статуса. Ошибка записи не ломает ответ."""
        try:
            from pathlib import Path as _Path

            from . import util as _util

            clean = dict(payload)
            clean.pop("freshness", None)
            path = _Path(self.cfg.index_dir) / "index_status_snapshot.json"
            _util.write_json(path, {
                "status_version": STATUS_SNAPSHOT_VERSION,
                "rev": rev,
                "storages": self._status_storages_stamp(),
                "written_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "payload": clean,
            })
        except Exception:  # noqa: BLE001
            pass

    def _status_live_refresh(self, payload: dict) -> dict:
        """Обновить в снимке всё, что живёт в `control.sqlite` — живьём.

        Снимок отвечает за то, что меняется ТОЛЬКО по индексации (ревизия,
        покрытие, стадии, лексика/векторы, качество, виды рёбер). Всё, что
        меняется независимо от неё, здесь пересчитывается при каждом ответе:
          * `drift` — журнал `drift_entry` пополняется после индексации;
          * `quality.journal` — журнал `quality_run`;
          * `storage.stores.control` и итоговый объём — файл растёт от
            телеметрии на каждом вызове.
        Цена — два `stat` и два коротких запроса к control (замер: доли
        миллисекунды), против 3 660 мс полного пересчёта.

        Границы: ревизия не подменяется (её проверил `_status_snapshot_read`),
        `graph`/`lexvec` уже сверены по `mtime`/размеру, а при любой ошибке
        живого чтения остаётся значение снимка — но с названной причиной в
        соответствующем блоке, а не с молчанием.
        """
        from pathlib import Path as _Path

        out = dict(payload)
        result = dict(out.get("result") or {})
        result["drift"] = self.drift_summary(fresh=True)
        quality = dict(result.get("quality") or {})
        self._quality_journal_apply(quality, self._quality_journal())
        result["quality"] = quality

        storage = dict(result.get("storage") or {})
        stores = dict(storage.get("stores") or {})
        entry = dict(stores.get("control") or {"path": "control.sqlite"})
        control_bytes = 0
        try:
            control_path = _Path(self.cfg.control_db)
            if control_path.is_file():
                control_bytes = int(control_path.stat().st_size)
        except OSError:
            control_bytes = 0
        entry["bytes"] = control_bytes
        entry["mb"] = round(control_bytes / 1_048_576, 1)
        stores["control"] = entry
        storage["stores"] = stores
        # Итог — из ТЕХ ЖЕ слагаемых, что в полном расчёте (`_storage`), иначе
        # две пути давали бы разные суммы при одинаковом составе.
        graph_bytes = int((stores.get("graph") or {}).get("bytes") or 0)
        lex_bytes = int((stores.get("lexvec") or {}).get("bytes") or 0)
        cpg_bytes = int((storage.get("cpg") or {}).get("bytes") or 0)
        tmp_mb = int((storage.get("tmp") or {}).get("ragraf_tmp_mb") or 0)
        storage["ragraf_total_mb"] = round(
            (graph_bytes + lex_bytes + control_bytes + cpg_bytes
             + tmp_mb * 1_048_576) / 1_048_576, 1)
        result["storage"] = storage
        result["embedding"] = self._embedding_state()
        out["result"] = result
        # Что именно обновлено — часть контракта ответа, а не отладка: читатель
        # должен видеть, что перед ним снимок с живой частью, а не полный расчёт.
        out["live"] = ["drift", "quality.journal", "storage.stores.control",
                       "embedding"]
        return out

    # ---------------- хранилище: объём и хвосты ротации (этап 9) ----------------

    def _storage(self, rev: str) -> dict:
        """Размеры хранилищ, состояние страниц и хвосты ротации.

        Замер, ради которого блок появился (30.10.2026): `lexvec.sqlite` занимал 8,12 ГБ, из них
        3 835 216 строк `document_chunk` принадлежали 265 ревизиям, которых в истории уже нет.
        Ротация чистила граф и лексику, но не документный слой, и ответ об этом молчал: в
        `index_status` не было ни объёма, ни числа осиротевших строк.
        """
        from pathlib import Path as _Path

        sizes: dict[str, dict] = {}
        total = 0
        for label, path_value in (("graph", self.cfg.graph_db), ("lexvec", self.cfg.lexvec_db)):
            path = _Path(path_value)
            if not path.is_file():
                sizes[label] = {"path": str(path), "bytes": 0, "missing": True}
                continue
            size = path.stat().st_size
            total += size
            entry = {"path": path.name, "bytes": size,
                     "mb": round(size / 1_048_576, 1)}
            try:
                import sqlite3 as _sqlite3

                conn = _sqlite3.connect(f"file:{path}?mode=ro", uri=True)
                try:
                    page = int(conn.execute("PRAGMA page_size").fetchone()[0])
                    pages = int(conn.execute("PRAGMA page_count").fetchone()[0])
                    free = int(conn.execute("PRAGMA freelist_count").fetchone()[0])
                    entry["pages"] = pages
                    entry["free_pages"] = free
                    entry["free_mb"] = round(free * page / 1_048_576, 1)
                    entry["free_share"] = round(free / pages, 4) if pages else 0.0
                finally:
                    conn.close()
            except Exception as error:  # noqa: BLE001 — размер не имеет права ломать ответ
                entry["pages_error"] = str(error)[:120]
            sizes[label] = entry

        # Хвосты ротации: данные есть, записи в истории нет.
        history = [str(r["rev_id"]) for r in self.graph.execute(
            "SELECT rev_id FROM rev ORDER BY rev_id").fetchall()]
        document_rows: dict[str, int] = {}
        orphans: dict[str, int] = {}
        try:
            from pathlib import Path as _Path2

            lex_path = _Path2(self.cfg.lexvec_db)
            if lex_path.is_file():
                import sqlite3 as _sqlite3

                conn = _sqlite3.connect(f"file:{lex_path}?mode=ro", uri=True)
                try:
                    for table in ("document_chunk", "document_node"):
                        try:
                            count = int(conn.execute(
                                f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                        except _sqlite3.Error:
                            continue
                        document_rows[table] = count
                    try:
                        rows = conn.execute(
                            "SELECT rev_id, COUNT(*) AS n FROM document_chunk"
                            " GROUP BY rev_id").fetchall()
                    except _sqlite3.Error:
                        rows = []
                    known = set(history)
                    orphans = {str(row[0]): int(row[1]) for row in rows
                               if str(row[0]) not in known}
                finally:
                    conn.close()
        except Exception:  # noqa: BLE001
            document_rows, orphans = {}, {}

        budget_gb = 6
        try:
            budget_gb = int(float(self._settings_value("storage_warn_gb", 6)))
        except Exception:  # noqa: BLE001
            budget_gb = 6
        total_gb = round(total / 1_073_741_824, 2)
        note = ""
        if total_gb > budget_gb:
            note = (f"хранилище занимает {total_gb} ГБ при пороге {budget_gb} ГБ; "
                    f"освобождается только `VACUUM` после ротации — см. "
                    f"`tools/measure_storage_compaction.py --plan`")
        if orphans:
            note = (f"{sum(orphans.values())} строк документного слоя принадлежат ревизиям, "
                    f"которых нет в истории ({len(orphans)} ревизий): ротация их не удаляла; "
                    f"освободить — `tools/measure_storage_compaction.py --plan`"
                    + (f"; {note}" if note else ""))
        # --- объём, которого в ответе не было ---
        # Замер 30.10.2026: `.ragraf` занимал 26 829 МБ, из них `cpg/` 17 831 МБ —
        # вдвое больше обоих хранилищ индекса вместе. Ответ называл 8,6 ГБ, то есть
        # на вопрос «сколько занимает RAGRAF» отвечал меньше половины правды.
        # Поэтому рядом с размерами баз идут каталог `cpg` и временные каталоги,
        # а в `stores` добавлено третье хранилище — `control.sqlite` (история,
        # журналы, настройки доступа): оно не входит в `total_gb`, потому что
        # бюджет `storage_warn_gb` задан для индекса, и подмена смысла сделала бы
        # предупреждение ложным.
        control_entry: dict = {"path": "control.sqlite", "bytes": 0, "mb": 0.0}
        try:
            from pathlib import Path as _Path3

            control_path = _Path3(self.cfg.control_db)
            if control_path.is_file():
                control_entry["bytes"] = control_path.stat().st_size
                control_entry["mb"] = round(int(control_entry["bytes"]) / 1_048_576, 1)
        except Exception:  # noqa: BLE001 — размер не имеет права ломать ответ
            pass
        sizes["control"] = control_entry

        cpg: dict = {}
        tmp: dict = {}
        try:
            from pathlib import Path as _Path4

            from . import storage as storage_mod

            arts = storage_mod.cpg_artifacts(self.cfg)
            known = set(history)
            artifact_revs = set(arts["bins"]) | set(arts["workspaces"]) | set(arts["exports"])
            retained = sorted(artifact_revs & known)
            cpg = {
                "bytes": int(arts["total_bytes"]),
                "mb": round(int(arts["total_bytes"]) / 1_048_576, 1),
                "bins": len(arts["bins"]),
                "workspaces": len(arts["workspaces"]),
                "exports": len(arts["exports"]),
                "empty_workspaces": len(arts["empty_workspaces"]),
                "temp_mb": round(sum(int(v["bytes"]) for v in arts["temp"]) / 1_048_576, 1),
                "revisions_with_artifacts": len(artifact_revs),
                "retained_revisions": retained,
                "orphan_artifacts": len(artifact_revs - known),
            }
            tmp = {
                "cpg_tmp_mb": round(int(arts["tmp_bytes"]) / 1_048_576, 1),
                "cpg_tmp_files": int(arts["tmp_files"]),
                "ragraf_tmp_mb": round(
                    storage_mod.path_bytes(_Path4(self.cfg.ragraf_dir) / "tmp") / 1_048_576, 1),
                "limit_mb": int(self._settings_value("storage_tmp_max_mb", 512) or 512),
            }
        except Exception as error:  # noqa: BLE001 — объём не имеет права ломать статус
            cpg = {"error": f"{type(error).__name__}: {str(error)[:120]}"}

        ragraf_total_mb = round(
            (int(sizes["graph"]["bytes"]) + int(sizes["lexvec"]["bytes"])
             + int(control_entry["bytes"]) + int(cpg.get("bytes") or 0)
             + int(tmp.get("ragraf_tmp_mb") or 0) * 1_048_576) / 1_048_576, 1)
        if cpg.get("orphan_artifacts"):
            tail_note = (f"каталог cpg занимает {cpg['mb']} МБ, из них артефакты "
                         f"{cpg['orphan_artifacts']} ревизий вне истории — убирает "
                         f"`ragraf compact --apply`")
            note = f"{tail_note}; {note}" if note else tail_note
        elif cpg.get("mb"):
            cpg_note = f"каталог cpg занимает {cpg['mb']} МБ (в total_gb не входит)"
            note = f"{cpg_note}; {note}" if note else cpg_note
        return {
            "total_gb": total_gb,
            "budget_gb": budget_gb,
            "over_budget": total_gb > budget_gb,
            "stores": sizes,
            "revisions_in_history": len(history),
            "revisions_with_data": len([r for r in history]),
            "revisions_retained": self._revisions_retained(len(history)),
            "document_rows": document_rows,
            "orphan_revisions": len(orphans),
            "orphan_document_rows": sum(orphans.values()),
            "cpg": cpg,
            "tmp": tmp,
            "ragraf_total_mb": ragraf_total_mb,
            "note": note,
        }

    def _revisions_retained(self, in_stores: int) -> int:
        """Сколько ревизий политика обязуется хранить (для читателя чисел).

        Отдельный метод, потому что читателей настройки в фасаде уже три, и
        четвёртый способ прочитать тот же файл разошёлся бы с ними молча.
        """
        try:
            return min(int(self._settings_value("retain_revs", 3) or 3), int(in_stores))
        except Exception:  # noqa: BLE001
            return min(3, int(in_stores))

    def op_compact(self, apply: bool = False, vacuum: bool | None = None,
                   retain: int | None = None) -> dict:
        """Политика хранения: сколько занимает `.ragraf` и что можно убрать.

        По умолчанию — только план: операция, меняющая диск, обязана сначала
        назвать числа, а решение остаётся за вызывающим. `apply=True` удаляет
        хвост ротации, артефакты CPG вне хранения и временные файлы, затем
        выполняет `VACUUM` там, где это оправдано.

        Замер, ради которого операция появилась (30.10.2026): `.ragraf` занимал
        26 829 МБ при 8 808 МБ данных индекса; в `cpg/` лежали артефакты 473
        ревизий, которых в хранилищах уже нет, а в лексике — 7 729 196 строк
        документного слоя от 265 ревизий вне истории. Чистка хвоста и `VACUUM`
        на копии вернули 7,1 ГБ при целой активной ревизии (945 / 5 740 / 77 240).

        Границы: история ревизий (`control.sqlite`) не меняется никогда; активная
        ревизия защищена проверкой; артефакты с неопознанными именами не
        удаляются; удаление, задевшее живую ревизию, откатывает ответ ошибкой
        `StoragePolicyError`, а не «дочищается».
        """
        from . import storage as storage_mod

        env = self.make_env("compact", provenance="config")
        try:
            if apply:
                data = storage_mod.apply(self.cfg, vacuum=vacuum, retain=retain)
            else:
                data = storage_mod.plan(self.cfg, retain=retain)
        except storage_mod.StoragePolicyError as error:
            env.found = False
            env.error = str(error)
            env.extra["suggest"] = ["index_status", "compact"]
            return env.to_dict()
        except Exception as error:  # noqa: BLE001 — причина отказа важнее типа
            env.found = False
            env.error = f"{type(error).__name__}: {error}"
            env.extra["suggest"] = ["index_status", "compact"]
            return env.to_dict()
        env.result = data
        env.found = True
        if apply:
            env.extra["next"] = ("очистка выполнена: числа до/после в result; "
                                 "история ревизий не изменилась")
        else:
            env.extra["next"] = ("план ничего не менял: выполнение — "
                                 "`ragraf compact --apply --yes` после бэкапа")
        return env.to_dict()

    # ---------------- доказательность графа (этап 8) ----------------

    def _settings_value(self, key: str, default: object) -> object:
        """Одно значение глобальной настройки; на ошибке — умолчание.

        Отдельный метод, потому что читателей настройки в фасаде теперь два
        (`_edge_kinds` и `op_impact`), и второй способ чтения того же файла
        разошёлся бы с первым молча.
        """
        from . import settings as settings_mod

        values = settings_mod.SettingsStore().load()
        return values.get(key, default)

    def _edge_kinds(self, rev: str) -> dict:
        """Виды рёбер: сколько, какая доля, сколько эвристики, есть ли превышение бюджета.

        Зачем отдельный метод. До 30.10.2026 ответ называл только происхождение
        (`edges_stated` / `edges_derived`), а вид ребра — нет. Между тем 75,2 % рёбер
        (57 406 из 76 329, замер на rev-0808) — это `calls_heuristic`, то есть ВЫВОД по
        имени, а не подтверждённый вызов. Агент, читая `derived: 55 034`, не мог понять,
        что именно выведено, и считал вывод фактом.

        Числа берутся из графа одним запросом: считаются по РЕВИЗИИ, а не по снимку
        метаданных, поэтому ротация и смена ревизии видны сразу.
        """
        rows = self.graph.execute(
            "SELECT kind, provenance, COUNT(*) AS n FROM edge WHERE rev_id = ?"
            " GROUP BY kind, provenance", (rev,)).fetchall()
        kinds: dict[str, dict] = {}
        total = 0
        for row in rows:
            slot = kinds.setdefault(str(row["kind"]), {"count": 0, "stated": 0, "derived": 0})
            count = int(row["n"])
            slot["count"] += count
            slot[str(row["provenance"])] = slot.get(str(row["provenance"]), 0) + count
            total += count
        listed = [
            {"kind": kind, "count": data["count"],
             "share": round(data["count"] / total, 4) if total else 0.0,
             "stated": data.get("stated", 0), "derived": data.get("derived", 0)}
            for kind, data in sorted(kinds.items(), key=lambda kv: (-kv[1]["count"], kv[0]))
        ]
        heuristic = [item for item in listed if item["kind"].endswith("_heuristic")]
        heuristic_count = sum(item["count"] for item in heuristic)
        share = round(heuristic_count / total, 4) if total else 0.0

        from . import settings as settings_mod

        try:
            budget = int(settings_mod.SettingsStore().load()
                         .get("heuristic_edge_budget_percent", 80))
        except Exception:  # noqa: BLE001 — бюджет не имеет права ломать статус
            budget = 80
        exceeded = bool(total) and share * 100.0 > budget
        note = ""
        if exceeded:
            note = (f"эвристических связей {share * 100:.1f} % при бюджете {budget} %: "
                    f"{heuristic_count} из {total} рёбер — это ВЫВОД по имени, а не "
                    f"подтверждённый факт; для ответа-доказательства использовать "
                    f"`impact --mode hard` либо назвать долю рядом с числом")
        return {
            "kinds": listed,
            "total": total,
            "heuristic_kinds": [item["kind"] for item in heuristic],
            "heuristic_count": heuristic_count,
            "heuristic_share": share,
            "stated": sum(item.get("stated", 0) for item in listed),
            "derived": sum(item.get("derived", 0) for item in listed),
            "budget_percent": budget,
            "budget_exceeded": exceeded,
            "note": note,
            # Этап 8: чем подтверждены рёбра — по ВИДАМ ДОКАЗАТЕЛЬСТВА, а не
            # только по происхождению. `derived: 55 034` не говорило агенту,
            # что именно выведено, поэтому вывод читался как факт.
            "evidence": self._edge_evidence_counts(rev),
        }

    def _edge_evidence_counts(self, rev: str) -> dict:
        """Сколько рёбер каждого вида доказательства и какая доля выведена.

        Считается ОДНИМ групповым запросом по ревизии, с разбором по способу
        привязки цели: иначе пришлось бы читать 78 тысяч строк и разбирать их в
        Python ради шести чисел. Группировка идёт по полям, которых достаточно
        классификатору (`kind`, `provenance`, `confidence`, `props`), поэтому
        число совпадает с тем, что показывает `measure_edge_evidence.py`.

        Старые рёбра (без записанного вида) восстанавливаются по полям самих
        рёбер — это и есть обещанная обратная совместимость: переиндексация не
        требуется, чтобы ответ перестал выдавать вывод за факт.
        """
        # Колонка есть не всегда: у хранилищ до этапа 8 её нет, и подстановка
        # пустого значения — то, что делает ответ совместимым, а не падающим.
        ev_col = ("COALESCE(evidence_kind, '')"
                  if self._edge_evidence_column() else "''")
        try:
            rows = self.graph.execute(
                f"""SELECT kind, provenance, {ev_col} AS ek,
                          json_extract(props, '$.source') AS src,
                          json_extract(props, '$.resolved_by') AS how,
                          CASE WHEN confidence IS NULL THEN 1.0
                               WHEN confidence < 0.5 THEN 0.4 ELSE 1.0 END AS band,
                          CASE WHEN COALESCE(evidence_path, '') <> ''
                                    AND COALESCE(evidence_line, 0) > 0
                               THEN 1 ELSE 0 END AS has_coord,
                          COUNT(*) AS n
                     FROM edge WHERE rev_id = ?
                     GROUP BY 1, 2, 3, 4, 5, 6, 7""",
                (rev,),
            ).fetchall()
        except Exception:  # noqa: BLE001 — статус не имеет права падать из-за этого
            return {}
        counts: dict[str, int] = {}
        call_counts: dict[str, int] = {}
        for row in rows:
            count = int(row["n"])
            recorded = str(row["ek"] or "").strip()
            kind = str(row["kind"])
            if recorded:
                kind_ev = recorded
            else:
                # Координата участвует в решении: у ребра без проверяемой
                # строки видом будет `unknown`, а не «подтверждено».
                kind_ev = evidence_mod.classify(
                    kind, row["provenance"],
                    {"source": row["src"], "resolved_by": row["how"]},
                    row["band"],
                    "evidence" if int(row["has_coord"]) else "",
                    1 if int(row["has_coord"]) else 0,
                )
            counts[kind_ev] = counts.get(kind_ev, 0) + count
            if evidence_mod.is_call_kind(kind):
                call_counts[kind_ev] = call_counts.get(kind_ev, 0) + count
        total = sum(counts.values())
        call_total = sum(call_counts.values())
        listed = [
            {"evidence_kind": kind_ev, "label": evidence_mod.label(kind_ev),
             "count": count, "share": round(count / total, 4) if total else 0.0}
            for kind_ev, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]
        call_listed = [
            {"evidence_kind": kind_ev, "label": evidence_mod.label(kind_ev),
             "count": count, "share": round(count / call_total, 4) if call_total else 0.0}
            for kind_ev, count in sorted(call_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]
        derived = sum(count for kind_ev, count in call_counts.items()
                      if evidence_mod.is_derived(kind_ev))
        # Внешние вызовы считаются отдельно от выводов: у них другая природа
        # (цели в корпусе нет), и складывать их с «выведено по имени» значит
        # врать в обе стороны — занижать точность графа проекта и прятать долю
        # внешних зависимостей.
        external_calls = int(call_counts.get("external_call", 0))
        return {
            "kinds": listed,
            "call_kinds": call_listed,
            "total": total,
            "call_edges": call_total,
            "cpg_confirmed": call_counts.get("cpg_call", 0),
            "derived_call_edges": derived,
            "external_call_edges": external_calls,
            "derived_share": round(derived / call_total, 4) if call_total else 0.0,
            "note": ("рёбра вызова: подтверждено CPG "
                     f"{call_counts.get('cpg_call', 0)}, выведено {derived} из "
                     f"{call_total} — вывод не является доказательством; "
                     f"внешних вызовов (цель вне корпуса) {external_calls}"),
        }

    def _quality(self, rev: str, samples: int = 64) -> dict:
        """Показатели качества индекса — ФОРМА ответа `index_status`.

        Здесь не считается ни одно число. Все показатели приходят из
        `quality.measures` — одного расчёта на весь продукт. Прежде этот метод
        считал сам: свои запросы к таблице размеров чанков, свои к узлам графа и
        своё число предела размера чанка в двух местах, — а набор проверок
        качества считал то же самое вторым способом. Числа совпадали ПО
        СОВПАДЕНИЮ, а не по устройству: правка предела в одном месте оставляла
        второе врать молча.

        Метод остался потому, что форма ответа — контракт: её читают панель
        (`admin_server.collect_quality`) и снимок статуса
        (`index_status_snapshot.json`). Ключи прежние, значения — из общего
        расчёта.

        Что считается (в `quality._measure_*`):
          * vectors: нормы векторов (p50/max) и признак нормированности. Если
            нормы далеки от единицы — модель не нормирует векторы, и формула
            перевода расстояния в оценку обязана это учитывать;
          * chunks: размеры чанков, число превысивших предел и число файлов
            без символов — признаки размытой выдачи;
          * signatures: сколько функций разобрано, сколько сигнатур обрезано и
            сколько имеет нетипизированные параметры; плюс docblock'и — без них
            контракт параметров недостижим.
        """
        from . import quality as quality_mod

        try:
            measured = quality_mod.measures(
                quality_mod.Sources.from_facade(self), rev=rev, samples=samples)
        except Exception as exc:  # noqa: BLE001 — причина называется, а не глотается
            measured = {
                "chunks": {"error": type(exc).__name__},
                "signatures": {"error": type(exc).__name__},
                "vectors": {"available": False, "error": type(exc).__name__},
            }

        # Состояние журнала прогонов читается ОТДЕЛЬНЫМ вызовом и с собственной
        # границей: сбой журнала не имеет права уносить блок качества индекса,
        # а распухший журнал — не дефект индекса, поэтому он не попадает ни в
        # `problems`, ни в `healthy: false`.
        journal = self._quality_journal()

        out: dict = {}
        vectors = dict(measured.get("vectors") or {})
        vectors.setdefault("available", False)
        vectors.setdefault("note", "")
        if not vectors.get("error"):
            vectors.pop("error", None)
        out["vectors"] = vectors

        chunks = dict(measured.get("chunks") or {})
        if chunks.get("error"):
            # Ошибка чтения — не «нули»: ответ остаётся с причиной, а не с
            # правдоподобными числами.
            chunks = {"error": chunks["error"]}
        else:
            chunks.pop("error", None)
        out["chunks"] = chunks

        signatures = dict(measured.get("signatures") or {})
        if signatures.get("error"):
            signatures = {"error": signatures["error"]}
        else:
            signatures.pop("error", None)
        out["signatures"] = signatures

        # Сводка проблем: клиент должен видеть состояние одним взглядом.
        problems: list[str] = []
        v, c, s = out["vectors"], out["chunks"], out["signatures"]
        # Ненормированные векторы — НЕ проблема: перевод расстояния в оценку в
        # lexvec уже учитывает нормы (q_norm, c_norm). Первая версия этой
        # проверки помечала такие векторы как неисправность и показывала
        # «здоровье: нет» на обоих рабочих корпусах, где оценки поиска
        # при этом верные (замер: разброс 0.0576, максимум 0.6627).
        # Такое предупреждение хуже отсутствия: администратор начинает искать
        # несуществующую поломку.
        if not v.get("available"):
            problems.append("векторный поиск недоступен: расширение vec0 не загружено")
        if (c.get("over_budget") or 0) > 0:
            problems.append(f"чанков сверх лимита: {c['over_budget']}")
        if (s.get("truncated") or 0) > 0:
            problems.append(f"обрезанных сигнатур: {s['truncated']}")
        if c.get("error"):
            problems.append(f"размеры чанков не прочитаны: {c['error']}")
        if v.get("error"):
            problems.append(f"нормы векторов не прочитаны: {v['error']}")
        if s.get("error"):
            problems.append(f"сигнатуры не прочитаны: {s['error']}")
        out["journal"] = journal
        out["problems"] = problems
        out["healthy"] = not problems
        # Ненормированность сообщается отдельным полем как СПРАВКА: это не
        # дефект, но полезно знать, что формула обязана учитывать нормы.
        if v.get("available") and v.get("normalized") is False:
            out["notes"] = [
                "векторы не нормированы (норма p50 "
                f"{v.get('norm_p50')}): оценка близости считается через нормы "
                "запроса и чанка, что и делает lexvec"
            ]
        # Предел журнала показывается СПРАВКОЙ, а не находкой: распухший журнал
        # прогонов — состояние журнала, а не дефект индекса. Молчать о нём тоже
        # нельзя: прежде о пределе не знал ни один ответ, и прореживание звали
        # уже после того, как журнал разросся.
        self._quality_journal_apply(out, journal)
        return out

    def _quality_journal(self) -> dict:
        """Состояние журнала прогонов качества — единственным способом.

        Журнал `quality_run` живёт в `control.sqlite`, то есть меняется
        независимо от индекса. Читать его двумя копиями кода (полный расчёт и
        живая часть снимка) значило бы однажды разойтись молча, поэтому
        копия одна — здесь.
        """
        from . import quality as quality_mod

        try:
            return quality_mod.journal_stats(
                quality_mod.Sources.from_facade(self))
        except Exception as exc:  # noqa: BLE001 — причина называется
            return {
                "runs": 0,
                "soft_limit": int(quality_mod.QUALITY_RUN_SOFT_LIMIT),
                "keep_default": int(quality_mod.prune_keep_default()),
                "over_limit": False,
                "excess": 0,
                "error": type(exc).__name__,
                "note": "журнал прогонов не прочитан",
            }

    def _quality_journal_apply(self, out: dict, journal: dict) -> None:
        """Вписать журнал в блок качества ОДИНАКОВО на обоих путях.

        Полный расчёт и живая часть снимка обязаны давать тот же вывод на том
        же состоянии: расходиться можно только в сторону «пошёл дорогим
        путём», иначе дешёвый путь выдаёт прошлое за текущее.
        """
        out["journal"] = journal
        if journal.get("over_limit"):
            out.setdefault("notes", []).append(
                "журнал прогонов выше предела: "
                + str(journal.get("runs")) + " при " + str(journal.get("soft_limit"))
                + " — quality_prune оставит " + str(journal.get("keep_default"))
                + " (это состояние журнала, а не дефект индекса)")
        if journal.get("error"):
            out.setdefault("notes", []).append(
                "журнал прогонов не прочитан: " + str(journal.get("error")))

    def op_symbol(self, name: str, path: str | None = None, limit: int = 20,
                  answer: bool = False, full: bool = False) -> dict:
        """2. Символ: вид, файл, строки, сигнатура.

        symbol-exact-first-multi-hit (24.12.2026): точное совпадение идёт
        первым (полное имя → имя типа → имя символа → файл с тем же именем),
        остальные совпадения при большом числе — одной строкой
        `name — kind — path:line`; в ответе сказано, что совпадение неточное
        и сколько всего попаданий. `full=True` (CLI `--full`) возвращает
        полные записи всех попаданий, как раньше.
        """
        env = self.make_env("symbol")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        exact_raw, match_kind = self._symbol_exact_rows(rev, name, path, limit)
        exact_rows = self._symbol_items(exact_raw)
        # Остальные совпадения по вхождению — нужны, когда попаданий много:
        # точный элемент первым, остальные свёрнутым списком.
        like_rows: list[dict] = []
        like_count = 0
        if exact_rows:
            exact_ids = {str(r.get("node_id") or "") for r in exact_rows}
            like_count = self._symbol_like_count(rev, name)
            # LIKE-совпадения, уже вошедшие в точные, не дублируются; файл
            # с тем же основанием (Cli → Cli.cs) — «ближайшее точное», поэтому
            # остальные совпадения всё равно показываются.
            total = max(like_count, len(exact_rows))
            if match_kind == "exact_file" or total > SYMBOL_COMPACT_THRESHOLD:
                room = max(0, int(limit) + len(exact_rows))
                like_rows = [r for r in self._symbol_like_items(
                    rev, name, room + len(exact_ids))
                    if str(r.get("node_id") or "") not in exact_ids]
        else:
            like_rows = self._symbol_rows(rev, name, path, limit)
            if like_rows:
                match_kind = "class_method" if "::" in name else "substring"
            else:
                match_kind = "none"
            total = len(like_rows)
            if like_rows:
                total = max(total, self._symbol_like_count(rev, name))
        rows: list = []
        if exact_rows:
            rows = list(exact_rows)
            if match_kind == "exact_file" or max(like_count, len(rows)) > SYMBOL_COMPACT_THRESHOLD:
                rows.extend(like_rows[:max(0, int(limit) - len(rows))])
            total = max(total, len(rows))
        elif like_rows:
            rows = list(like_rows)
            total = max(total, len(rows))
        if not rows:
            env.found = False
            env.extra["suggest"] = ["search", "live_read"]
            env.result = []
            if answer:
                self._answer_mode(env, f"Символ «{name}» не найден", [])
            return env.to_dict()
        # W3: копии в `symbol` идут после канона. Замер 30.11.2026: из 43 строк
        # 4 адреса были из `_ab`, 10 — из `probe-all`, при 45 копиях одного
        # `Form1.cs`. Состав ответа не меняется: копия видна, но ниже и с полем
        # `copy_of`.
        notes = self.canon_notes()
        if notes:
            from . import canon as canon_mod

            copies = canon_mod.apply_penalty(rows, notes)
            if copies:
                # Сортировка УСТОЙЧИВАЯ и только по признаку копии: исходный
                # порядок (объявление раньше ссылки) сохраняется, иначе правка
                # переставила бы смысл ответа ради формы. Точные совпадения
                # (стоящие первыми) при этом остаются впереди: копией точный
                # элемент не считается.
                rows[:] = sorted(rows, key=lambda r: 1 if r.get("copy_of") else 0)
                env.extra["copies_in_answer"] = copies
                env.limits.append(
                    f"копий в выдаче: {copies} из {len(rows)} — помечены полем "
                    f"`copy_of` (канон выше копии)")
        # Контракт параметров из docblock'а (U2). Без этого вызывать функцию,
        # принимающую массив, приходится наугад: сигнатура "array $data" не
        # сообщает состав ключей, а docblock с psalm-описанием
        # `array{action:string, ...}` лежит в индексе рядом.
        # Дефект №8 (TypeError на z_agr_acl_audit) был именно из-за этого.
        self._attach_docblocks(rev, rows)
        # Пустые пути отбрасываются: после правки B5 у узлов kind='external'
        # пути нет вовсе (`indexer._build_facts`), а пустая строка в
        # `stale_paths` дала бы пометку «устарело» без файла.
        self.attach_stale(env, [r["path"] for r in rows if r.get("path")])
        exact_n = len(exact_rows)
        inexact = match_kind in ("exact_file", "substring")
        compact = (not full) and (len(rows) > SYMBOL_COMPACT_THRESHOLD or
                                  (match_kind == "exact_file" and len(rows) > exact_n))
        if compact:
            shown_full = (exact_rows[:SYMBOL_COMPACT_FULL_MAX] if exact_rows
                          else rows[:1])
            full_ids = {id(r) for r in shown_full}
            compact_items: list = list(shown_full)
            for r in rows:
                if id(r) in full_ids:
                    continue
                path_s = str(r.get("path") or "")
                where = f"{path_s}:{r.get('start_line')}" if path_s else "(внешний)"
                compact_items.append(
                    f"{r.get('name')} — {r.get('kind')} — {where}")
            more = max(0, int(total) - len(rows))
            if more:
                compact_items.append(f"ещё {more}")
            env.result = compact_items
            env.extra["match"] = {
                "kind": match_kind, "inexact": inexact, "total": int(total),
                "full": len(shown_full), "more": more,
            }
            if inexact:
                if match_kind == "exact_file":
                    _first = str(shown_full[0].get("name") or "") if shown_full else ""
                    env.extra["note"] = (
                        f"совпадение неточное: точного символа «{name}» нет; "
                        f"первый — файл {_first}")
                else:
                    env.extra["note"] = (
                        f"совпадение неточное: точного символа «{name}» нет")
            env.limits.append(
                f"совпадений {total}; --full — полные записи, --limit — сколько")
        else:
            env.result = rows
            _more = max(0, int(total) - len(rows))
            env.extra["match"] = {
                "kind": match_kind, "inexact": inexact, "total": int(max(total, len(rows))),
                "full": len(rows), "more": _more,
            }
            if _more:
                env.limits.append(
                    f"показаны {len(rows)} из {int(total)}; ещё {_more} — "
                    "увеличьте --limit или включите --full")
            if inexact and match_kind != "none":
                env.extra["note"] = (
                    f"совпадение неточное: точного символа с именем «{name}» нет")
        if answer:
            dict_rows = [r for r in rows if isinstance(r, dict)]
            items = [
                {"path": r.get("path"), "line": r.get("start_line"),
                 "name": f"{r.get('kind')} {r.get('name')}"}
                for r in dict_rows[:12]
            ]
            self._answer_mode(env, f"Символ «{name}»", items)
        return env.to_dict()

    def _symbol_items(self, rows) -> list[dict]:
        """Строки узлов → элементы ответа `symbol` (props разобран, параметры)."""
        out = []
        for r in rows:
            item = dict(r)
            try:
                item["props"] = util.loads(item["props"]) if item["props"] else {}
            except Exception:
                item["props"] = {}
            # U3: машинный список параметров поднимается из props на верхний уровень
            # ответа: агенту нужны типы и порядок аргументов, а не вложенность.
            params = (item["props"] or {}).get("signature_params")
            if params is not None:
                item["signature_params"] = params
                item["signature_truncated"] = bool(
                    (item["props"] or {}).get("signature_truncated")
                )
            elif item.get("kind") in ("function", "method"):
                # Функция без параметров и без признака обрезки — это норма,
                # но об этом надо сказать явно, чтобы отсутствие поля не читалось
                # как «индекс не смог разобрать».
                item["signature_params"] = []
                item["signature_truncated"] = False
            out.append(item)
        return out

    def _symbol_exact_rows(self, rev: str, name: str, path: str | None = None,
                           limit: int = 20) -> tuple[list, str]:
        """Точное совпадение символа: (сырые строки, вид совпадения).

        Порядок ярусов: полное имя (fqn) → имя типа → имя символа без файла →
        файл с тем же именем-основанием (`Cli` → `Cli.cs`, ближайшее точное).
        """
        order = ("ORDER BY CASE WHEN kind = 'external' OR path IS NULL OR path = ''"
                 " THEN 1 ELSE 0 END, COALESCE(path, ''), start_line")
        head = ("SELECT node_id, kind, name, fqn, path, start_line, end_line, signature, props"
                " FROM node WHERE rev_id = ? AND ")
        rows = self.graph.execute(
            head + "fqn = ? " + order + " LIMIT ?", (rev, name, limit)).fetchall()
        if rows:
            return rows, "exact_fqn"
        marks = ",".join("?" for _ in SYMBOL_TYPE_KINDS)
        rows = self.graph.execute(
            head + f"name = ? AND kind IN ({marks}) " + order + " LIMIT ?",
            (rev, name, *SYMBOL_TYPE_KINDS, limit)).fetchall()
        if rows:
            return rows, "exact_type"
        rows = self.graph.execute(
            head + "name = ? AND kind <> 'file' " + order + " LIMIT ?",
            (rev, name, limit)).fetchall()
        if rows:
            return rows, "exact_name"
        # Файл с тем же именем-основанием: «Cli» → Cli.cs. Это не символ, а
        # ближайшее точное; ответ называет совпадение неточным.
        low = str(name or "").lower()
        if low:
            file_rows = self.graph.execute(
                head + "kind = 'file' " + order, (rev,)).fetchall()
            hits = []
            for r in file_rows:
                base = str(r["name"] or "")
                stem = base.rsplit(".", 1)[0] if "." in base else base
                if base.lower() == low or stem.lower() == low:
                    hits.append(r)
                    if len(hits) >= limit:
                        break
            if hits:
                return hits, "exact_file"
        return [], "none"

    def _symbol_like_items(self, rev: str, name: str, limit: int) -> list[dict]:
        """Совпадения по вхождению имени в fqn (сырые строки → элементы)."""
        rows = self.graph.execute(
            """SELECT node_id, kind, name, fqn, path, start_line, end_line, signature, props
               FROM node WHERE rev_id = ? AND fqn LIKE ?
               ORDER BY CASE WHEN kind = 'external' OR path IS NULL OR path = ''
               THEN 1 ELSE 0 END, LENGTH(COALESCE(fqn, '')) LIMIT ?""",
            (rev, f"%{name}%", limit)).fetchall()
        return self._symbol_items(rows)

    def _symbol_like_count(self, rev: str, name: str) -> int:
        """Сколько узлов совпадает с именем по вхождению в fqn или по имени."""
        try:
            row = self.graph.execute(
                "SELECT COUNT(*) AS c FROM node WHERE rev_id = ? AND (fqn LIKE ? OR name = ?)",
                (rev, f"%{name}%", name)).fetchone()
            return int(row["c"] or 0) if row else 0
        except Exception:  # noqa: BLE001 — счётчик только для «ещё M»
            return 0

    def _attach_docblocks(self, rev: str, rows: list[dict]) -> None:
        """Добавить к символам их docblock и разобранный контракт параметров.

        Docblock в индексе привязан к узлу ФАЙЛА (owner kind = file), поэтому
        раньше он не был достижим по имени функции. Здесь привязка делается по
        позиции: берётся последний docblock в том же файле, который заканчивается
        не позже начала символа (тот же приём, что уже применяется к комментариям).

        Разбор `array{...}` покрывает psalm-формат @param — основной способ
        описания массивов в этом проекте. Если описания нет, добавляется поле
        `params_hint` с прямым указанием, что состав массива в индексе отсутствует:
        молчаливая неполнота недопустима.
        """

        for row in rows:
            path = str(row.get("path") or "")
            start = int(row.get("start_line") or 0)
            if not path or start <= 0:
                continue
            try:
                blocks = self.graph.execute(
                    """SELECT raw, start_line, end_line FROM text_chunk
                        WHERE rev_id = ? AND path = ? AND text_kind = 'docblock'
                          AND end_line < ?
                        ORDER BY end_line DESC LIMIT 1""",
                    (rev, path, start),
                ).fetchall()
            except Exception:
                continue
            if not blocks:
                continue
            raw = str(blocks[0]["raw"])
            row["doc"] = raw.strip()[:1200]
            shape = _parse_array_shapes(raw)
            if shape:
                row["array_shape"] = shape
            else:
                row["params_hint"] = (
                    "состав параметров-массивов в индексе не описан: проверьте docblock "
                    "или тело функции перед вызовом"
                )

    def op_references(self, fqn: str, limit: int = 100,
                      min_confidence: float | None = None) -> dict:
        """3. Все места использования символа.

        Список видов связи включает не только вызовы: ключ перевода
        (`uses_key`), пакетная переменная Perl (`reads_var`), обращение к
        таблице (`queries`) и маршрут (`routes`) — это тоже ИСПОЛЬЗОВАНИЯ, и
        без них вопрос «где ещё это встречается» не получал ответа для
        узлов, у которых нет вызовов (P1-3).

        ЭТАП 10: вид доказательства называется у КАЖДОЙ связи. До правки ответ
        отдавал `provenance` и `confidence`, а `provenance=stated` читается как
        «доказано», хотя это могла быть привязка по имени. `stated` и вид
        доказательства — разные вещи, и вторая без первой не отвечает на вопрос
        «это факт или вывод».

        ПОРОГ. Здесь порог по умолчанию НЕ применяется: `references` отвечает
        на вопрос «где ещё встречается имя», и отсечь вывод значило бы скрыть
        место, о котором спрашивают. Поэтому показано всё, а количество и вид
        выведенных связей названы сводкой; `min_confidence`, если задан,
        отсекает слабые связи и говорит, сколько отсечено.
        """
        env = self.make_env("references")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        node_ids = [r["node_id"] for r in self._symbol_rows(rev, fqn, None, 5)]
        if not node_ids:
            env.found = False
            env.result = []
            env.extra["suggest"] = ["symbol", "search"]
            return env.to_dict()
        marks = ",".join("?" for _ in node_ids)
        ev_col = ("COALESCE(evidence_kind, '') AS evidence_kind"
                  if self._edge_evidence_column() else "'' AS evidence_kind")
        rows = self.graph.execute(
            f"""SELECT src, kind, provenance, evidence_path, evidence_line, confidence, dst,
                       {ev_col}, props
                FROM edge WHERE rev_id = ? AND dst IN ({marks})
                  AND kind IN ('calls','calls_heuristic','instantiates','extends','implements',
                               'references','overrides','uses_key','reads_var','queries','routes')
                ORDER BY evidence_path, evidence_line LIMIT ?""",
            (rev, *node_ids, limit),
        ).fetchall()
        # Порог применяется ТОЛЬКО когда его задали явно. Иначе фильтр по
        # умолчанию (0,5) выбрасывал бы `calls_heuristic` (достоверность 0,4), и
        # ответ «где ещё встречается имя» прятал бы места, о которых спрашивают, —
        # ровно то, что докстрока обещает не делать. Дефект был живой: на
        # `python:print` (10 260 рёбер) ответ отдавал ПУСТОЙ список, и это
        # выглядело как «связей нет». Поймано вызовом после прогона проверок.
        explicit_floor = min_confidence is not None
        threshold = edge_floor(min_confidence)
        out = []
        skipped = 0
        for r in rows:
            kind_ev = str(r["evidence_kind"] or "").strip() or evidence_mod.classify(
                r["kind"], r["provenance"], r["props"], r["confidence"],
                r["evidence_path"], r["evidence_line"],
            )
            if explicit_floor and not _edge_passes_floor(
                    r["provenance"], r["confidence"], threshold):
                # Отсечено только по ЯВНО заданному порогу: значение по
                # умолчанию здесь не фильтрует (см. докстроку).
                skipped += 1
                continue
            owner = self.graph.execute(
                "SELECT node_id, kind, name, fqn, path, start_line, end_line FROM node"
                " WHERE rev_id = ? AND node_id = ?",
                (rev, r["src"]),
            ).fetchone()
            out.append(
                {
                    "from": dict(owner) if owner else {"node_id": r["src"]},
                    "kind": r["kind"],
                    "provenance": r["provenance"],
                    "evidence": f"{r['evidence_path']}:{r['evidence_line']}",
                    "confidence": r["confidence"],
                    # Вид доказательства — в каждой строке, а не сводкой на всю
                    # выдачу: иначе одна подтверждённая связь «окрашивает»
                    # соседние выведенные.
                    "evidence_kind": kind_ev,
                    "evidence_label": evidence_mod.label(kind_ev),
                    "evidence_how": evidence_mod.how_of(r["props"]),
                }
            )
        if not out:
            env.found = False
            env.extra["suggest"] = ["search", "live_read"]
        env.result = out
        # Сводка по видам — рядом с результатом, а не вместо него: контракт
        # ответа (`result` — список связей) не меняется, поэтому старые клиенты
        # продолжают работать, а новое поле читают те, кому оно нужно.
        summary = evidence_mod.summarize(out)
        env.extra["evidence"] = summary
        if threshold != MIN_EDGE_CONFIDENCE:
            env.limits.append(floor_note(threshold, skipped))
        elif not summary["total"]:
            env.limits.append(
                "связей не найдено: это ответ на вопрос «где ещё встречается имя», "
                "а не «связей нет» — порог достоверности здесь по умолчанию не "
                "применяется"
            )
        if summary["derived"]:
            env.limits.append(
                f"вид доказательства связей: подтверждено CPG {summary['confirmed']}, "
                f"выведено {summary['derived']} из {summary['total']} "
                f"({summary['derived_share'] * 100:.1f} %) — выведенная связь не "
                f"является доказательством"
            )
        self.attach_stale(env, [str(r["evidence_path"]) for r in rows if r["evidence_path"]])
        return env.to_dict()

    def op_callers(self, fqn: str, depth: int = 1, hard_only: bool = False,
                   limit: int = 200, answer: bool = False,
                   min_confidence: float | None = None,
                   full: bool = False) -> dict:
        """4. Кто вызывает.

        `min_confidence` — порог достоверности связей на этот вызов (этап 10).
        Не задан — действует значение по умолчанию, и ответ его называет.
        """
        full = budget_mod.want_full(full)
        return self._graph_walk(fqn, depth, hard_only, "callers", limit,
                                answer=answer, min_confidence=min_confidence)

    def op_callees(self, fqn: str, depth: int = 1, hard_only: bool = False,
                   limit: int = 200, min_confidence: float | None = None) -> dict:
        """5. Кого вызывает (порог достоверности — параметром, этап 10)."""
        return self._graph_walk(fqn, depth, hard_only, "callees", limit,
                                min_confidence=min_confidence)

    def op_impact(self, target: str, mode: str = "full", depth: int = 3, limit: int = 500,
                  answer: bool = False, min_confidence: float | None = None) -> dict:
        """6. Что затронет изменение. Разделение доказанных и эвристических связей (ФТ-18)."""
        env = self.make_env("impact")
        if not _require_choice(env, "impact", "mode", mode):
            return env.to_dict()
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)

        # Цель может быть таблицей БД, файлом или символом.
        table_target = None
        if target.startswith("table:") or target.lower() in self._table_names(rev):
            table_target = target.split(":", 1)[-1].lower()

        if table_target:
            out = self._impact_table(env, rev, table_target, mode)
            out["coverage"] = {
                "known": False,
                "reason": "цель — таблица БД: граф связей схемы, не граф кода",
            }
            return out

        rows = self._symbol_rows(rev, target, None, 5)
        if not rows:
            env.found = False
            env.error = f"символ не найден: {target}"
            env.extra["suggest"] = ["symbol", "search", "live_read"]
            if answer:
                self._answer_mode(env, f"Символ «{target}» не найден", [])
            self._attach_coverage(env, rev)
            return env.to_dict()

        # Цель-заглушка: узел в индексе есть, но он вне корпуса. Пустой срез и
        # пустое влияние — следствие этого, а не «связей нет»; это называется.
        if all(not str(r["path"] or "").strip() for r in rows):
            env.extra["target_external"] = [str(r["fqn"]) for r in rows]
            env.limits.append(
                "цель вне корпуса (внешняя ссылка): узла в индексе нет, "
                "результат пуст по определению, а не «связей нет»")
        roots = [r["node_id"] for r in rows]
        # Режим `all`: порог 0, но каждая связь несёт provenance/confidence.
        # Этап 10: явный `min_confidence` сильнее значения по умолчанию, но
        # НЕ сильнее режима `all` — иначе `--mode all --min-confidence 0.9`
        # противоречил бы сам себе.
        threshold = (0.0 if mode == "all"
                     else edge_floor(min_confidence))
        affected = self._bfs(rev, roots, depth, reverse=True, limit=limit,
                             threshold=threshold)

        hard: list[dict] = []
        soft: list[dict] = []
        files: dict[str, dict] = {}
        for item in affected:
            if item["provenance"] == "stated":
                hard.append(item)
            else:
                soft.append(item)
            p = item.get("path")
            if p:
                slot = files.setdefault(p, {"path": p, "stated": 0, "derived": 0})
                slot[item["provenance"]] += 1

        # Вид связи, по которому объект попал в ответ: факт или вывод по имени.
        kinds: dict[str, int] = {}
        for item in affected:
            kinds[str(item.get("edge_kind") or "unknown")] = \
                kinds.get(str(item.get("edge_kind") or "unknown"), 0) + 1
        heuristic_hits = sum(count for kind, count in kinds.items() if kind.endswith("_heuristic"))
        affected_total = len(affected)
        share = round(heuristic_hits / affected_total, 4) if affected_total else 0.0
        try:
            budget = int(self._settings_value("heuristic_edge_budget_percent", 80))
        except Exception:  # noqa: BLE001 — бюджет не имеет права ломать ответ
            budget = 80
        hidden = int((getattr(self, "_bfs_stats", {}) or {}).get("skipped_low_confidence", 0))
        if hidden:
            env.limits.append(floor_note(threshold, hidden)
                              + "; режим `--mode all` покажет отсечённые связи "
                                "с пометкой происхождения")
        if affected_total and share * 100.0 > budget:
            env.limits.append(
                f"связи в ответе на {share * 100:.1f} % эвристические при бюджете {budget} % "
                f"({heuristic_hits} из {affected_total}): это вывод по имени, а не "
                f"подтверждённый факт; для ответа-доказательства — `--mode hard`")

        env.result = {
            "target": rows[0]["fqn"],
            "mode": mode,
            "affected_files": sorted(files.values(), key=lambda x: (-x["stated"], x["path"])),
            "stated": hard,
            "derived": soft,
            "affected_count": {"stated": len(hard), "derived": len(soft)},
            # Этап 8: чем именно затронуто и какая доля этого — вывод.
            "edge_kinds": [{"kind": kind, "count": count}
                           for kind, count in sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))],
            "heuristic_share": share,
            "heuristic_budget_percent": budget,
            # Этап 8: сколько связей осталось за порогом достоверности. Число, а не
            # молчание: иначе `affected_count: 0` читается как «связей нет».
            "confidence_threshold": threshold,
            "hidden_by_confidence": int((getattr(self, "_bfs_stats", {}) or {})
                                        .get("skipped_low_confidence", 0)),
            # Этап 8: чем подтверждено каждое затронутое звено. Отдельно от
            # `edge_kinds` (вид ребра) — здесь именно ДОКАЗАТЕЛЬСТВО.
            "evidence": evidence_mod.summarize(affected),
        }
        if mode == "hard":
            env.result["derived"] = []
        self.attach_stale(env, [f["path"] for f in env.result["affected_files"]])
        if answer:
            items = [
                {"path": f.get("path"), "line": 1,
                 "name": f"затронуто: доказанных {f.get('stated', 0)}, "
                         f"выводов {f.get('derived', 0)}"}
                for f in env.result["affected_files"]
            ]
            self._answer_mode(
                env, f"Правка `{rows[0]['fqn']}` затронет файлов: "
                     f"{len(items)} (доказанных связей {len(hard)}, выводов {len(soft)})",
                items,
                notes=["связи `derived` — вывод по имени/порядку, а не факт"],
            )
        self._attach_coverage(env, rev)
        return env.to_dict()

    def op_slice(self, fqn: str, direction: str = "back", limit: int = 200,
                 min_confidence: float | None = None) -> dict:
        """7. Структурный срез: узлы+рёбра+строки, БЕЗ тел функций (ФТ-19)."""
        env = self.make_env("slice")
        if not _require_choice(env, "slice", "direction", direction):
            return env.to_dict()
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        rows = self._symbol_rows(rev, fqn, None, 3)
        if not rows:
            env.found = False
            env.error = f"символ не найден: {fqn}"
            return env.to_dict()
        # Цель-заглушка: узел в индексе есть, но он вне корпуса. Пустой срез и
        # пустое влияние — следствие этого, а не «связей нет»; это называется.
        if all(not str(r["path"] or "").strip() for r in rows):
            env.extra["target_external"] = [str(r["fqn"]) for r in rows]
            env.limits.append(
                "цель вне корпуса (внешняя ссылка): узла в индексе нет, "
                "результат пуст по определению, а не «связей нет»")
        if self.capability() != "full":
            # Сообщение называет ФАКТИЧЕСКИЙ режим, а не «degraded» по умолчанию.
            # Прежде текст был зашит, и ревизия в режиме `partial` (свойства кода
            # не построены, но подтверждённые вызовы в графе есть) получала
            # сообщение «режим degraded» — отчёт расходился со своими данными.
            # Порядок причин: сначала признак использования CPG, потом режим.
            cap = self.capability()
            env.found = False
            env.error = (
                f"срез недоступен: ревизия в режиме {cap}: полные свойства кода "
                "(PDG/DDG) не построены"
            )
            env.extra["capability"] = cap
            env.extra["capability_reason"] = (
                "Joern не использован при индексации"
                if not self.capability_joern_used()
                else f"экспорт графа свойств кода не удался (режим {cap})"
            )
            env.extra["next_action"] = util.next_action(
                "slice", self._config_hint(), kind="degraded",
                detail=f"режим {cap}")
            return env.to_dict()

        roots = [r["node_id"] for r in rows]
        reverse = direction == "back"
        # Порог передаётся в обход, иначе параметр `min_confidence` у `slice`
        # ничего не менял бы — а параметр, который не действует, хуже
        # отсутствующего: он выглядит как настройка.
        threshold = edge_floor(min_confidence)
        steps = self._bfs(rev, roots, 4, reverse=reverse, limit=limit,
                          threshold=threshold)
        env.limits.append(floor_note(
            threshold, int((getattr(self, "_bfs_stats", {}) or {}).get(
                "skipped_low_confidence", 0) or 0)))
        env.result = {
            "target": rows[0]["fqn"],
            "direction": direction,
            "nodes": steps,
            "node_count": len(steps),
            # Этап 8: срез — это тоже связи, и у каждой есть вид доказательства.
            "evidence": evidence_mod.summarize(steps),
            "note": "тела символов не включены: используйте операцию code",
        }
        self.attach_stale(env, [s["path"] for s in steps if s.get("path")])
        return env.to_dict()

    #: Виды рёбер, которые `edge_evidence` показывает по умолчанию. Структурные
    #: (`contains`, `defines`, `uses_var`) исключены: доказательство вызова к ним
    #: не применимо, и они бы вытеснили вызовы по лимиту. `--kind all` снимает
    #: ограничение.
    EDGE_EVIDENCE_KINDS = (
        "calls", "calls_heuristic", "calls_builtin", "instantiates", "overrides",
        "implements", "extends", "queries",
    )

    def op_edge_evidence(self, fqn: str, kind: str | None = None,
                         limit: int = 200) -> dict:
        """Рёбра функции с доказательствами: вид, способ привязки, координата.

        Зачем отдельная операция. `callers` и `callees` отвечают «кто/кого», но
        доказательство в них — одно поле среди многих, а вопрос «почему индекс
        считает, что эта связь есть» требует источника. Здесь у каждого ребра
        назван вид доказательства (`cpg_call` / `signature_match` /
        `name_inference`), способ привязки цели (`evidence_how`: fullname,
        name_file, own_class, name_only, fqn-name…) и координата вызова
        (`path:line`), СВЕРЕННАЯ с файлом ревизии: поле `evidence_ok` говорит,
        существует ли названная строка. Без сверки «координата есть» и
        «координата верна» — разные утверждения.

        Направление отдаётся ОБОИМ: `out` — кого вызывает функция, `in` — кто
        вызывает её. Иначе на один вопрос нужны два вызова, и второй забывают.

        `kind` ограничивает виды рёбер; значение `all` показывает и структурные.
        """
        env = self.make_env("edge_evidence")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        rows = self._symbol_rows(rev, fqn, None, 3)
        if not rows:
            env.found = False
            env.error = f"символ не найден: {fqn}"
            env.extra["suggest"] = ["symbol", "search"]
            return env.to_dict()
        node_id = str(rows[0]["node_id"])

        wanted = str(kind or "").strip()
        if wanted == "all":
            kind_clause = ""
            kind_params: tuple = ()
        else:
            allowed = (wanted,) if wanted else self.EDGE_EVIDENCE_KINDS
            marks = ",".join("?" for _ in allowed)
            kind_clause = f"AND e.kind IN ({marks})"
            kind_params = tuple(allowed)

        file_lines: dict[str, int] = {}
        for fr in self.graph.execute(
                "SELECT path, lines FROM file WHERE rev_id = ?", (rev,)):
            file_lines[str(fr["path"])] = int(fr["lines"] or 0)

        ev_col = ("COALESCE(e.evidence_kind, '') AS evidence_kind"
                  if self._edge_evidence_column() else "'' AS evidence_kind")
        sql = f"""SELECT e.edge_uid, e.src, e.dst, e.kind, e.provenance,
                         e.evidence_path, e.evidence_line, e.confidence, e.props,
                         {ev_col},
                         n.fqn AS other_fqn, n.path AS other_path,
                         n.start_line AS other_line, n.kind AS other_kind
                    FROM edge e
                    LEFT JOIN node n ON n.rev_id = e.rev_id
                         AND n.node_id = CASE WHEN e.src = ? THEN e.dst ELSE e.src END
                   WHERE e.rev_id = ? AND (e.src = ? OR e.dst = ?)
                     {kind_clause}
                   ORDER BY e.kind, e.evidence_path, e.evidence_line
                   LIMIT ?"""
        params = (node_id, rev, node_id, node_id, *kind_params, int(limit))
        try:
            found = self.graph.execute(sql, params).fetchall()
        except Exception as exc:  # noqa: BLE001 — ответ обязан назвать причину
            env.error = f"чтение рёбер не выполнено: {type(exc).__name__}: {exc}"
            return env.to_dict()

        out_items: list[dict] = []
        in_items: list[dict] = []
        for r in found:
            direction = "out" if str(r["src"]) == node_id else "in"
            ev_path = str(r["evidence_path"] or "")
            ev_line = int(r["evidence_line"] or 0)
            kind_ev = str(r["evidence_kind"] or "").strip() or evidence_mod.classify(
                r["kind"], r["provenance"], r["props"], r["confidence"],
                ev_path, ev_line,
            )
            limit_lines = file_lines.get(ev_path)
            item = {
                "direction": direction,
                "edge_kind": r["kind"],
                "evidence_kind": kind_ev,
                "evidence_label": evidence_mod.label(kind_ev),
                "evidence_how": evidence_mod.how_of(r["props"]),
                "provenance": r["provenance"],
                "confidence": r["confidence"],
                "path": ev_path,
                "line": ev_line,
                # Сверка координаты с файлом ревизии: путь есть в ревизии и
                # строка не выходит за конец файла.
                "evidence_ok": bool(ev_path) and ev_line > 0
                                and limit_lines is not None
                                and (limit_lines == 0 or ev_line <= limit_lines),
                "other": str(r["other_fqn"] or (r["dst"] if direction == "out" else r["src"])),
                "other_kind": str(r["other_kind"] or "external"),
                # Цели-заглушки бывают двух сортов: узел `external` в ревизии есть
                # (это честная внешняя ссылка) и узла нет вовсе. Второй сорт —
                # ребро «в никуда»: замер 30.10.2026 нашёл таких 249 из 79 132
                # (0,3 %). Молчать об этом нельзя, иначе связь читается как факт.
                "other_missing": r["other_kind"] is None,
                "other_path": r["other_path"],
                "other_line": r["other_line"],
            }
            (out_items if direction == "out" else in_items).append(item)

        all_items = out_items + in_items
        summary = evidence_mod.summarize(all_items)
        env.result = {
            "target": rows[0]["fqn"],
            "path": rows[0]["path"],
            "start_line": rows[0]["start_line"],
            "out": out_items,
            "in": in_items,
            "count": {"out": len(out_items), "in": len(in_items), "edges": len(all_items)},
            "evidence": summary,
            "kind_filter": wanted or "default",
            "kinds_allowed": list(self.EDGE_EVIDENCE_KINDS) if not wanted else (
                "all" if wanted == "all" else [wanted]),
            "note": (
                "вид доказательства назван у каждого ребра; `cpg_call` — "
                "единственный вид, который является подтверждением, "
                "`signature_match` и `name_inference` — вывод; "
                "`external_call` — цель вне корпуса (не связь с кодом проекта)"
            ),
        }
        env.found = bool(all_items)
        if not all_items:
            env.extra["suggest"] = ["callers", "callees", "search"]
            env.limits.append(
                "рёбер выбранных видов нет: возможно, они структурные "
                "(`--kind all` покажет все) или связь не попала в индекс"
            )
        missing = [it for it in all_items if it.get("other_missing")]
        if missing:
            env.limits.append(
                f"у {len(missing)} рёбер цель — заглушка, которой нет среди узлов "
                f"ревизии: связь ведёт в никуда и доказательством не считается"
            )
        broken = [it for it in all_items if not it["evidence_ok"]]
        if broken:
            env.limits.append(
                f"у {len(broken)} рёбер координата не сверена с файлом ревизии "
                f"(файла нет или строка за концом): такие связи нельзя "
                f"проверить глазами, и они не считаются подтверждёнными"
            )
        if summary["derived"]:
            env.limits.append(
                f"выведено {summary['derived']} из {summary['total']} рёбер "
                f"({summary['derived_share'] * 100:.1f} %): это вывод по имени, "
                f"а не подтверждение"
            )
        self.attach_stale(env, [it["path"] for it in all_items if it["path"]])
        return env.to_dict()


    def op_code(self, fqn: str | None = None, path: str | None = None,
                style: str = "compact", limit: int = 5,
                entry_ids: str | None = None, start: int | None = None,
                end: int | None = None, source: str = "auto",
                include_containers: bool = False, full: bool = False) -> dict:
        """8. Тела символов — только по явному запросу.

        Изменения по итогам замеров rev-0030 (каждое закрывает измеренный дефект):

        * `entry_ids` — адрес второго шага. Хит поиска отдаёт `chunk_id` и
          `node_id`, но раньше их НЕЛЬЗЯ было использовать: вызов с одним
          из них отвечал «нужен параметр fqn или path», и агент шёл искать
          файл заново. Теперь идентификатор хита разрешается в спаны.

        * `start`/`end` — окно внутри найденных спанов. Раньше эти параметры
          принимались, но игнорировались: `code --path X --start 151 --end 190`
          отвечал тем же, что без диапазона.

        * Двойной счёт. Замер: `code --path src/ragraf/facade.py` отдавал
          Σtext = 180 507 при файле в 100 354 символа (×1,80): класс-контейнер
          `Facade 243-2264` шёл целиком И все его 51 метод отдельно. Теперь
          спаны, вложенные в другой спан, не выдаются — вместо них идёт
          счётчик `nested_dropped`. Флаг `include_containers=True` возвращает
          прежнее поведение тому, кому нужен файл целиком одним спаном.

        * Молчаливый обрез. Лимит применялся к запросу (`LIMIT ?`), и о том,
          что спанов больше, ответ молчал. Теперь в нём `truncated` и
          `spans_total`.

        * Источник текста. По умолчанию текст берётся ИЗ ИНДЕКСА (таблица
          чанков), а не с диска: тогда чтение не зависит от того, менялся ли
          файл после индексации. Если текста в индексе нет, берётся диск, и это
          видно в поле `text_source` каждого спана: `index` либо `disk`.

        * Окно — ФИЛЬТР ОТБОРА, а не только нарезка. Замер 28.10.2026:
          `--start 2500 --end 2510` отдавал первые `limit` спанов файла и
          применял окно к ним: found=True при пустом тексте. Теперь спаны
          отбираются по пересечению с окном, `spans_with_text` называет,
          сколько из них реально дали текст, а found=True без единого символа
          текста невозможен: ответ отказывает и называет границы числами.
        """
        full = budget_mod.want_full(full)
        env = self.make_env("code", provenance="live")
        if not _require_choice(env, "code", "style", style):
            return env.to_dict()
        if not _require_choice(env, "code", "source", source):
            return env.to_dict()
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        spans: list[tuple[str, int, int, str | None]] = []
        unresolved: list[str] = []
        skipped: list[str] = []
        via_node = 0
        via_chunk = 0

        if entry_ids:
            import re as _re

            raws = [x for x in _re.split(r"[,\s]+", str(entry_ids)) if x]
            spans, unresolved, via_node, via_chunk = self._resolve_entry_ids(rev, raws)
        elif fqn:
            for r in self._symbol_rows(rev, fqn, None, limit):
                span = _span_or_none(r["path"], r["start_line"],
                                     r["end_line"], r["fqn"])
                if span is None:
                    # Внешняя ссылка: имени нет в корпусе, тела нет. Это не
                    # ошибка запроса, но и не молчаливый пропуск.
                    skipped.append(str(r["fqn"]))
                    continue
                spans.append(span)
            if skipped:
                env.extra["without_body"] = skipped
                env.limits.append(
                    f"внешних ссылок без тела: {len(skipped)} "
                    f"({', '.join(skipped[:3])}{'…' if len(skipped) > 3 else ''}) — "
                    "узел вне корпуса, кода в индексе нет")
        elif path:
            rows = self.graph.execute(
                """SELECT path, start_line, end_line, fqn FROM node
                   WHERE rev_id = ? AND path = ? AND kind IN ('function','method','class')
                   ORDER BY start_line, end_line""",
                (rev, util.to_posix(path)),
            ).fetchall()
            all_spans = []
            for r in rows:
                span = _span_or_none(r["path"], r["start_line"],
                                     r["end_line"], r["fqn"])
                if span is None:
                    skipped.append(str(r["fqn"]))
                    continue
                all_spans.append(span)
            all_spans, refused = _window_overlap(env, all_spans, start, end)
            if refused:
                return env.to_dict()
            spans = _drop_nested(all_spans) if not include_containers else all_spans
            dropped_nested = len(all_spans) - len(spans)
            env.extra["spans_total"] = len(all_spans)
            env.extra["nested_dropped"] = dropped_nested
            if include_containers:
                env.limits.append(
                    "include_containers=true: вложенные спаны выданы, но контейнер "
                    "сокращён до своей шапки (строки до первого дочернего спана), "
                    "чтобы один и тот же код не приехал дважды"
                )
            elif dropped_nested:
                env.limits.append(
                    f"вложенные спаны не выданы: {dropped_nested} из {len(all_spans)} "
                    "(класс-контейнер и его методы давали текст дважды); "
                    "запросить их можно через include_containers=true"
                )
            if len(spans) > limit:
                env.extra["truncated"] = True
                env.extra["spans_returned"] = limit
                env.limits.append(
                    f"спанов в файле больше лимита: показано {limit} из {len(spans)}; "
                    "увеличьте limit или задайте окно start/end"
                )
                spans = spans[:limit]
            # Нумерация после отсечения: индексы нужны для адресации повторного
            # вызова, и они должны соответствовать тому, что реально выдано.
            env.extra["spans"] = [
                {"index": i, "path": p, "start_line": s, "end_line": e, "fqn": f}
                for i, (p, s, e, f) in enumerate(spans)
            ]
        else:
            env.found = False
            env.error = "нужен параметр fqn, path или entry_ids"
            return env.to_dict()

        # Окно для ветвей fqn/entry_ids: тот же отбор одной функцией.
        spans, refused = _window_overlap(env, spans, start, end)
        if refused:
            return env.to_dict()
        if not spans and skipped:
            env.found = False
            env.error = ("тело недоступно: символ есть только как внешняя ссылка "
                         f"({', '.join(skipped[:3])}) — узла в корпусе нет")
            env.extra["without_body"] = skipped
            env.extra["suggest"] = ["symbol", "search"]
            return env.to_dict()
        if entry_ids and not spans:
            env.found = False
            env.error = "идентификаторы не разрешились в спаны"
            env.extra["unresolved"] = unresolved
            env.extra["suggest"] = ["search", "symbol"]
            return env.to_dict()
        if entry_ids:
            env.extra["resolved"] = {
                "by_node_id": via_node,
                "by_chunk_id": via_chunk,
                "unresolved": unresolved,
            }

        # Текст спанов. Берём из индекса; там, где его нет, — с диска.
        # Вложенность: спан, внутри которого есть ДРУГИЕ выданные спаны, отдаётся
        # только своей «шапкой» — строками до первого дочернего спана. Иначе
        # класс-контейнер повторил бы все свои методы, и один и тот же код приехал
        # бы дважды (замер: Σtext 180 507 при файле 100 354).
        from_index: dict[int, tuple[int, str]] = {}
        if source != "disk":
            for i, (rel, span_start, span_end, _name) in enumerate(spans):
                children = [
                    s for j, (_p2, s, _e2, _f2) in enumerate(spans)
                    if j != i and s > span_start and spans[j][0] == rel
                ]
                cut = min(children) - 1 if children else span_end
                if cut > span_end:
                    cut = span_end
                got = self.lexvec.text_for_span(rev, rel, span_start, cut)
                if got is not None:
                    from_index[i] = got

        out = []
        stale = self.stale_paths()
        for idx, (rel, span_start, span_end, name) in enumerate(spans):
            lo = span_start if start is None else max(span_start, int(start))
            hi = span_end if end is None else min(span_end, int(end))
            if hi < lo:
                out.append({
                    "path": rel,
                    "symbol": name,
                    "start_line": span_start,
                    "end_line": span_end,
                    "error": "запрошенное окно вне спана",
                })
                continue
            text = None
            text_source = "disk"
            covered = 0
            got = from_index.get(idx)
            if got is not None:
                chunk_start, chunk_text = got
                lines = chunk_text.splitlines()
                off_lo = lo - chunk_start
                off_hi = hi - chunk_start + 1
                if 0 <= off_lo < len(lines):
                    seg = lines[off_lo:max(off_hi, off_lo + 1)]
                    if seg:
                        text = "\n".join(seg)
                        text_source = "index"
            if text is None:
                abs_path = self.cfg.root / rel
                if not abs_path.exists():
                    out.append({"path": rel, "error": "файл отсутствует в рабочем дереве"})
                    continue
                lines = util.decode_text(abs_path.read_bytes(), rel).splitlines()
                seg = lines[max(0, lo - 1) : hi]
                text = "\n".join(seg)
                covered = len(seg)
            else:
                covered = len(text.splitlines())
            wanted = max(0, hi - lo + 1)
            if style == "signatures":
                text = text.splitlines()[0] if text else ""
                covered = min(covered, 1)
            changed = rel in stale
            item = {
                "index": idx,
                "path": rel,
                "symbol": name,
                "start_line": span_start,
                "end_line": span_end,
                "window": {"start": lo, "end": hi},
                "changed_since_index": changed,
                "text_source": text_source,
                "text": text,
            }
            # Пробелы в индексе — не ошибка, но и не то же самое, что полный текст:
            # модульный код между символами чанком не является (замер rev-0029: чанки
            # покрывают 65 311 из 86 177 строк). Помечаем явно, чтобы агент знал,
            # что видит не весь файл, а только его индексированные куски.
            if covered < wanted:
                item["gaps"] = {
                    "lines_in_index": covered,
                    "lines_requested": wanted,
                    "note": "в индексе нет чанков для части строк (модульный код между символами)",
                }
                env.extra.setdefault("gaps", 0)
                env.extra["gaps"] = int(env.extra["gaps"]) + 1
            out.append(item)
        env.result = out
        # found отвечает «цель найдена», но клиент читает его как «тело есть».
        # Поэтому пустой текст в каждом спане — это отказ с причиной, а не
        # найденный результат: расхождение измерено 28.10.2026.
        with_text = [o for o in out if str(o.get("text") or "").strip()]
        env.extra["spans_with_text"] = len(with_text)
        if not with_text:
            env.found = False
            env.extra["spans_total"] = len(spans)
            if out:
                env.error = (
                    f"ни одного символа текста: из {len(out)} спанов ни один не дал "
                    "содержимое (окно вне спанов либо файла нет в рабочем дереве)")
            else:
                env.error = "спанов не найдено: нечего выдавать"
        # Провенанс — по фактическому источнику текста, а не по способу вызова.
        # Раньше `code` безусловно объявлял `live`, даже когда читал файл,
        # а не индекс; теперь значение соответствует тому, откуда взято
        # содержимое: index (из индекса), live (всё с диска), mixed (и то и другое).
        real = [o for o in out if o.get("text_source")]
        if not real:
            # Нет выданного содержимого — нет и источника: `live` означало бы
            # «данные получены чтением файла», а их не выдали (замер 28.10.2026).
            env.provenance = "index" if with_text else "none"
        elif all(o["text_source"] == "index" for o in real) and not any(
            o.get("changed_since_index") for o in real
        ):
            env.provenance = "index"
        elif all(o["text_source"] == "disk" for o in real):
            env.provenance = "live"
        else:
            env.provenance = "mixed"
        if any(o.get("text_source") == "disk" for o in real):
            env.limits.append(
                "часть текста взята с диска: в индексе нет сохранённого текста этих чанков"
            )
        self.attach_stale(env, [str(o["path"]) for o in out if o.get("path")])
        return env.to_dict()

    def op_repo_map(self, scope: str | None = None, budget_tokens: int = 2000,
                    detail: str = "normal") -> dict:
        """9. Карта репозитория: модули → файлы → ключевые символы, в бюджете токенов."""
        env = self.make_env("repo_map")
        if not _require_choice(env, "repo_map", "detail", detail):
            return env.to_dict()
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        rows = self.graph.execute(
            """SELECT path, COUNT(*) AS symbols FROM node
               WHERE rev_id = ? AND kind IN ('class','function','method')
               GROUP BY path ORDER BY symbols DESC""",
            (rev,),
        ).fetchall()

        # Ранжирование. Архитектура требует центральности в графе; число
        # символов — запасной вариант, когда графовый расчёт недоступен.
        # Разница не косметическая: центральный файл мог иметь мало символов,
        # но от него зависит остальной код, и именно его нужно показать первым.
        central = self._centrality(rev)
        scores: dict[str, float] = central.get("scores") or {}
        if scores:
            rows = sorted(
                rows, key=lambda r: (-scores.get(str(r["path"]), 0.0), str(r["path"]))
            )
            ranking = "centrality"
        else:
            ranking = "symbols"
            if central.get("error"):
                env.limits.append(
                    "центральность в графе не посчитана, ранг по числу символов: "
                    + str(central["error"])
                )
        files: list[dict] = []
        budget_chars = max(400, int(budget_tokens * 3.2))
        used = 0
        # Замер rev-0030: `chars_used` считался по СИНТЕТИЧЕСКОЙ строке
        # «путь (N симв.): имена[строки]», которой в ответе нет — в JSON уходит
        # структурный список `top`. При бюджете 2000 токенов заявлено 6 304
        # символа (якобы 98% бюджета), а фактический результат — 30 772 символа,
        # в 4,9 раза больше заявленного, и самый тяжёлый ответ корпуса
        # (24 655 симв./вызов). Агент, доверившись заявленному числу, считал
        # ответ уложившимся в бюджет, хотя он был вдвое больше запрошенного.
        #
        # Теперь считаем фактическую полезную нагрузку: сумму сериализованной
        # записи файла. Заявленное число обязано быть не меньше фактического,
        # иначе это не бюджет, а метка.
        compact = str(detail).lower() == "compact"
        for r in rows:
            p = str(r["path"])
            if scope and not p.startswith(util.to_posix(scope)):
                continue
            if compact:
                # Компактный режим (fact-count-vs-span-ratio): только файлы
                # с числом символов — без top/центральности, каждый факт со
                # ссылкой path:line, меньше шума в выдаче.
                entry = {"path": p, "line": 1, "symbols": int(r["symbols"])}
            else:
                top = self.graph.execute(
                    """SELECT name, kind, start_line, fqn FROM node
                       WHERE rev_id = ? AND path = ? AND kind IN ('class','function','method')
                       ORDER BY kind, start_line LIMIT ?""",
                    (rev, p, 4 if detail == "normal" else 8),
                ).fetchall()
                entry = {
                    "path": p,
                    "line": 1,   # файл начинается со строки 1: ссылка всегда локализуема
                    "symbols": int(r["symbols"]),
                    # Путь повторяется у каждого символа: без него факт
                    # «символ» не проверить по коду (есть start_line, нет path),
                    # и доля фактов со ссылкой у repo_map была 16.9 % (замер A/B
                    # MD.Viewer.Windows: 11 span из 65). Теперь каждый символ —
                    # адресуемая ссылка `path:start_line`.
                    "top": [{**dict(t), "path": p} for t in top],
                }
            weight = _payload_weight_list(files + [entry])
            if files and weight > budget_chars:
                break
            used = weight
            files.append(entry)
        env.result = {
            "scope": scope or "весь корпус",
            "files": files,
            "files_included": len(files),
            "files_total": len(rows),
            "chars_used": used,
            "budget_chars": budget_chars,
            "budget_tokens": budget_tokens,
            "budget_note": (
                "chars_used — фактический объём полезной нагрузки (тот же формат, "
                "в котором уходит список файлов); объём ответа больше на его оболочку"
            ),
            # Чем ранжировали и почему — часть контракта: «порядок файлов» без
            # указания способа нельзя ни повторить, ни опровергнуть.
            "ranking": ranking,
            "ranking_note": (
                "по центральности в графе (PageRank на разрежённой матрице)"
                if ranking == "centrality"
                else "по числу символов: графовая центральность недоступна"
            ),
            "detail": str(detail),
            "compact": compact,
        }
        if scores and not compact:
            env.result["top_centrality"] = [
                # line=1: это ссылка на ФАЙЛ (ранжирование по центральности
                # файла), и без строки факт считался непроверяемым, хотя путь
                # у него есть. Строка 1 — начало файла, всегда существует.
                {"path": p, "line": 1, "score": round(v, 8)}
                for p, v in central["scores_ordered"][:10]
            ]
            env.result["graph_compute"] = central.get("status")
        env.extra["budget_ok"] = used <= budget_chars
        return env.to_dict()

    def _name_channel(self, rev: str, words: list[str],
                      ids: list[str] | None = None) -> tuple[list, dict]:
        """Кандидаты из ИМЁН символов: слова запроса против имён в графе.

        Замер 09.12.2026 (10 вопросов CONBAT): оба оставшихся промаха `search`
        лежали в СОСЕДНЕМ канале. На «пределы измерений» `symbol` отдавал
        `ComLimitPolicy.cs` первым, `search` не находил его в топ-10; на
        «транспозиция» `entity_card` отдавал `Transposition.cs` первым, а
        `search` ставил первым `ocr-review-30.json`. Причина одна: слияние шло
        внутри текстовых каналов (BM25 + вектор), а имена символов живут в
        графе и в общий список не попадали.

        Правила, без которых канал тянет шум (каждое измерено):
          * слово короче 4 букв не участвует и слово из `_NAME_STOP` — тоже;
          * слово, встретившееся больше чем в `_NAME_MAX_NODES` именах,
            отбрасывается С ПРИЧИНОЙ: оно не различает (`current`, `value`);
          * вес улики — от редкости слова (`_name_weight`);
          * от узла берётся не больше трёх объявлений (короткие имена вперёд):
            длинный список одного слова вытеснил бы точное совпадение.

        Возвращает (хиты, отчёт). Отчёт идёт в ответ: видно, какие слова
        участвовали, что отброшено и почему.
        """
        unique: list[str] = []
        for word in words:
            low = str(word or "").strip().lower()
            if len(low) < 5 or low in _NAME_STOP or low in unique:
                continue
            unique.append(low)
        report: dict = {"words": unique, "nodes": 0, "skipped": {}}
        exact_ids: list[str] = [str(i) for i in (ids or []) if str(i).strip()]
        if exact_ids:
            report["ids"] = exact_ids
        if not unique or not rev:
            return [], report
        notes: dict = {}
        try:
            notes = self.canon_notes()
        except Exception:  # noqa: BLE001 — без карты копий канал работает по сырым путям
            notes = {}

        def canon_of(path: str) -> str:
            note = notes.get(path)
            return note.canon if note is not None else path

        weights: dict[str, float] = {}
        # Слова идут ПО КАЧЕСТВУ УЛИКИ, а не в порядке появления. Ограничение
        # «два слова» измерено: канал, отдающий восемь имён с полным весом,
        # вытесняет точные лексические совпадения (средний ранг 3,6 → 4,8 при
        # том же числе попаданий).
        # Сортировка по КАЧЕСТВУ УЛИКИ — по редкости слова в корпусе (df), а
        # не по длине и не по числу совпавших имён файлов. Замер 09.12.2026:
        # `table` («таблица») и `transposition` давали по одному-двум именам, и
        # выбор между ними решался случайно; редкость различает их прямо —
        # слово, которое встречается в десяти файлах, слабее слова из трёх.
        ranked: list[tuple[int, int, int, str, str]] = []
        for word in unique:
            pattern = f"%{word}%"
            base = ("FROM node WHERE rev_id = ? AND kind NOT IN ('file','external')"
                    " AND path IS NOT NULL AND path <> '' AND lower(name) LIKE ?")
            try:
                rows = self.graph.execute(
                    "SELECT path " + base + " LIMIT 400", (rev, pattern)).fetchall()
            except Exception:  # noqa: BLE001 — канал необязателен
                report["skipped"][word] = "граф недоступен"
                continue
            if not rows:
                report["skipped"][word] = "в именах нет"
                continue
            # КОПИИ СВОРАЧИВАЮТСЯ К КАНОНУ, АРТЕФАКТЫ ПРОГОНА ВЫБРАСЫВАЮТСЯ.
            # Замер 09.12.2026: слово `transposition` встречалось в четырёх
            # именах файлов, и правило «единственный файл» его отвергало, хотя
            # ответ назывался им же. После свёртки копий и отбрасывания
            # артефактов остаются ДВА канонических файла: `Transposition.cs` и
            # `TranspositionTests.cs`, и выбор между ними решает совпадение
            # основы имени со словом.
            by_canon: dict[str, str] = {}
            for row in rows:
                posix = str(row["path"]).replace("\\", "/")
                target = canon_of(posix)
                if pathclass_mod.is_artifact(target):
                    continue
                by_canon.setdefault(target, posix)
            if not by_canon:
                report["skipped"][word] = "только копии и артефакты прогона"
                continue
            named = [p for p in by_canon if word in p.rsplit("/", 1)[-1].lower()]
            if not named:
                report["skipped"][word] = (
                    f"нет в имени файла ({len(by_canon)} канонических файлов в "
                    f"именах символов)")
                continue
            chosen = ""
            if len(named) == 1:
                chosen = named[0]
            else:
                exact = [p for p in named
                         if p.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower() == word]
                if len(exact) == 1:
                    chosen = exact[0]
            if not chosen:
                report["skipped"][word] = (
                    f"имя файла не единственное: {len(named)} канонических файлов")
                continue
            # Ключ: редкость (df) вверх, затем длина слова вниз, затем имя.
            ranked.append((0, len(by_canon), -len(word), word, chosen))

        # ТОЧНЫЕ ИДЕНТИФИКАТОРЫ СИЛЬНЕЕ ИМЁН ФАЙЛОВ. Словарь говорит прямо:
        # «версия прошивки» — это `VER_label`. Такое совпадение не требует
        # угадывания по имени файла и не зависит от редкости слова (замер A/B
        # 30.11.2026: запрос уходил в документацию).
        for ident in exact_ids:
            try:
                nodes = self.graph.execute(
                    "SELECT node_id, name, path FROM node WHERE rev_id = ? AND name = ?"
                    " AND kind NOT IN ('file','external')"
                    " ORDER BY CASE WHEN path IS NULL OR path = '' THEN 1 ELSE 0 END,"
                    " LENGTH(path), path LIMIT 12",
                    (rev, ident)).fetchall()
                # Канон раньше копии и артефакта: имя `VER_label` есть и в
                # живом дереве, и в распакованных сборках — брать надо живое.
                nodes = sorted(nodes, key=lambda r: (
                    1 if pathclass_mod.is_artifact(str(r["path"] or "")) else 0,
                    1 if str(r["path"] or "") in notes else 0,
                    len(str(r["path"] or "")), str(r["path"] or "")))[:2]
            except Exception:  # noqa: BLE001 — канал необязателен
                report["skipped"][ident] = "граф недоступен"
                continue
            if not nodes:
                report["skipped"][ident] = "такого имени в графе нет"
                continue
            report["ids_found"] = report.get("ids_found", []) + [ident]
            for row in nodes:
                node_id = str(row["node_id"] or "")
                if node_id:
                    weights[node_id] = max(weights.get(node_id, 0.0), 2.0)

        ranked.sort(key=lambda item: (item[0], item[1], item[2]))
        for place, (_tier, _df, _neg, word, chosen) in enumerate(ranked):
            if place >= _NAME_MAX_WORDS:
                report["skipped"][word] = "уже есть более точное слово"
                continue
            weight = 2.0 if place == 0 else 0.5
            take = 2 if place == 0 else 1
            try:
                nodes = self.graph.execute(
                    "SELECT node_id, name FROM node WHERE rev_id = ? AND path = ?"
                    " AND kind NOT IN ('file','external')"
                    " ORDER BY LENGTH(name), name LIMIT ?",
                    (rev, chosen, take)).fetchall()
            except Exception:  # noqa: BLE001
                report["skipped"][word] = "граф недоступен"
                continue
            for row in nodes:
                node_id = str(row["node_id"] or "")
                if node_id:
                    weights[node_id] = max(weights.get(node_id, 0.0), weight)
        report["nodes"] = len(weights)
        if not weights:
            return [], report
        return self.lexvec.hits_for_nodes(rev, weights), report

    def _vector_after_embed(self, rev: str, vector, env) -> Any:
        """embedding-backend-parity: можно ли применить вектор запроса к индексу.

        Не смешивать индекс и запросы с разными бэкендами без проверки: если в
        vec_meta ревизии записаны отпечатки бэкендов, а бэкенд запроса им не
        совпадает и паритет пары не подтверждён записью выше порога
        (`compute.parity_allows`), вектор не применяется — причина в limits,
        лексический канал работает как раньше. Ошибка проверки не роняет поиск.
        """
        if vector is None:
            return None
        try:
            from . import compute as compute_mod

            backends = self.lexvec.vec_backends(rev)
            known = [b for b in backends if b]
            query_fp = self.embedder.backend_fingerprint()
            records = compute_mod.parity_records(
                self.control.conn, self.embedder.model_name)
            allowed, note = compute_mod.parity_allows(query_fp, known, records)
        except Exception:  # noqa: BLE001 — проверка не имеет права ронять поиск
            return vector
        if not allowed:
            env.limits.append(note)
            return None
        if note:
            env.limits.append(note)
        return vector

    def op_search(self, query: str, limit: int = 20, kinds: list[str] | None = None,
                  with_text: bool = False, text_width: int = 160,
                  answer: bool = False, mode: str = "auto",
                  full: bool = False) -> dict:
        """1. Гибридный поиск: лексика + вектор (RRF), каждый хит с провенансом.

        `with_text=True` добавляет к каждому хиту поле `snippet` — начало сырого
        текста чанка ИЗ ИНДЕКСА. Замер rev-0030: без этого поля за текстом
        приходилось идти вторым вызовом (`code`/`live_read`), то есть 20 хитов
        стоили 20 чтений файлов. Текст берётся одним пакетным запросом к
        хранилищу чанков (lexvec.chunk_texts), а не циклом по хитам.

        Текста может не быть (прежняя ревизия, чужой корпус): тогда поле не
        появляется вовсе, а число таких хитов названо в `limits` — отсутствие
        текста видно, а не замаскировано пустой строкой.
        """
        full = budget_mod.want_full(full)
        env = self.make_env("search")
        if not _require_choice(env, "search", "kinds", kinds, many=True):
            return env.to_dict()
        # Режим объявлен закрытым перечнем: значения `docs`/`themes` включают
        # уровень «тема», `code` фильтрует материал, `auto` оставляет прежнее
        # поведение. Опечатка в режиме — отказ вызова, а не тихая подмена `auto`.
        if not _require_choice(env, "search", "mode", (mode or "auto")):
            return env.to_dict()
        mode = str(mode or "auto")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        # W4: словарь понятий корпуса. Русская формулировка («политика разряда»)
        # не содержит идентификатора (`DischargePolicy`), и лексический канал
        # ищет буквально — замер 30.11.2026: 2 из 3 эталонов промахнулись.
        # Словарь ДОБАВЛЯЕТ слова к запросу; исходный текст остаётся в силе,
        # поэтому без словаря поведение не меняется ни на байт.
        search_query = query
        try:
            from . import synonyms as synonyms_mod

            concepts = synonyms_mod.load(self.cfg.root)
            addition, hits = concepts.expand(query)
            if addition:
                search_query = f"{query} {addition}"
                env.extra["synonyms_applied"] = hits
                env.extra["synonyms_terms"] = addition.split()
            if concepts.error:
                env.limits.append(f"словарь понятий не прочитан: {concepts.error}")
        except Exception as exc:  # noqa: BLE001 — словарь не имеет права ронять поиск
            env.limits.append(f"словарь понятий недоступен: {type(exc).__name__}")
        # ТЕРМИНЫ: глоссарий + выученные пары (отдельный канал слияния).
        #
        # Замер 09.12.2026: русская формулировка не содержит ни одного слова
        # идентификатора, а вектор один вытягивает не всё. Глоссарий даёт
        # ОБЩИЕ термины («проверка» → check/validate), выученные пары — СВОИ
        # для корпуса («политика разряда» → discharge/policy). Оба источника
        # фильтруются словарём имён корпуса: слово, которого в коде нет, не
        # добавляется.
        terms_added: list[str] = []
        terms_hits: list[dict] = []
        glossary_words: list[str] = []
        auto_added: list[str] = []
        if _has_cyrillic(query):
            try:
                from . import glossary as glossary_mod
                from . import termlearn

                vocab, langs = self.corpus_vocabulary(rev)
                book = self._glossary()
                added, hits = book.expand(query, vocab, langs)
                if book.error:
                    env.limits.append(f"глоссарий не прочитан: {book.error}")
                learned_added: list[str] = []
                learned_hits: list[dict] = []
                stems = {glossary_mod.stem_ru(w) for w in glossary_mod.ru_words(query)}
                rows = self.lexvec.terms(rev, stems)
                if rows:
                    pairs = [termlearn.Pair(ru=str(r["ru"]), en=str(r["en"]),
                                            weight=int(r["weight"]))
                             for r in rows]
                    learned_added, learned_hits = termlearn.expand(pairs, query, vocab)
                # Автословарь из имён корпуса (term-map-query-expansion):
                # транслит и разбор camelCase/snake_case. Только ДОБАВЛЯЕТ слова
                # в словарь имён ревизии; кэш карты — рядом с vocab по rev.
                auto_added = []
                auto_hits: list[dict] = []
                try:
                    from . import synonyms as syn_mod

                    cache = getattr(self, "_vocab_cache", None)
                    auto_map = (cache.get("auto_map")
                                if isinstance(cache, dict) and cache.get("rev") == rev else None)
                    if auto_map is None:
                        auto_map = syn_mod.build_auto_map(vocab)
                        if isinstance(cache, dict):
                            cache["auto_map"] = auto_map
                    auto_added, auto_hits = syn_mod.auto_expand(
                        query, vocab, auto_map=auto_map)
                except Exception as exc:  # noqa: BLE001 — авто-словарь необязателен
                    env.limits.append(
                        f"авто-термины недоступны: {type(exc).__name__}")
                terms_added = list(dict.fromkeys([*added, *learned_added, *auto_added]))
                # Слова ГЛОССАРИЯ отдельно: именно они идут в текст векторного
                # запроса, а выученные пары — нет. Замер 09.12.2026:
                #   вектор от исходного запроса         — 7/10, ранг 3,0
                #   вектор от «запрос + глоссарий»       — 8/10, ранг 3,2
                #   вектор от «запрос + глоссарий + выученные» — 8/10, ранг 4,1
                # Выученные пары тянут лишние слова и размывают вектор.
                glossary_words = list(added)
                terms_hits = [*
                              [{**h, "source": "glossary"} for h in hits],
                              *learned_hits, *auto_hits]
                if terms_added:
                    env.extra["terms_applied"] = terms_hits
                    env.extra["terms_terms"] = terms_added
                if getattr(self.lexvec, "term_error", ""):
                    env.limits.append("выученные пары недоступны: "
                                      + self.lexvec.term_error)
            except Exception as exc:  # noqa: BLE001 — термины необязательны
                env.limits.append(f"расширение терминов не выполнено: {type(exc).__name__}")
        # ИМЯ ФАЙЛА В ЗАПРОСЕ (идея named-doc-boost): имя документа вырезается из
        # векторного запроса (не забивает смысл) и поднимает чанки названного
        # файла бустом — без фильтра; при ошибочном имени выдача не обнуляется.
        doc_named = None
        try:
            from . import docname as docname_mod

            doc_named = docname_mod.extract(query)
        except Exception:  # noqa: BLE001 — имя файла не имеет права ронять поиск
            doc_named = None
        vector = None
        if self.embedder.available():
            # ВЕКТОРНЫЙ ЗАПРОС ПЕРЕВОДИТСЯ СЛОВАРЁМ (замер 09.12.2026).
            #
            # Модель сопоставляет русскую фразу с английским ключом слабо
            # («политика разряда» ↔ «discharge policy» — 0,44), а со словами
            # из глоссария в том же запросе — заметно лучше. Это не второй
            # канал и не добавка к лексике (то, что ухудшало ранг): меняется
            # только текст, который уходит в модель.
            vector_query = query
            if doc_named and str(doc_named.get("without") or "").strip():
                vector_query = str(doc_named["without"])
                env.extra["named_doc_vector_without"] = doc_named.get("name") or ""
            vector_text = _vector_text(vector_query, glossary_words)
            # Длинный запрос не обрезается молча: модель видит только начало
            # (окно эмбеддера 4000 символов, см. embeddings.truncate_for_embedding).
            # Пометка в limits называет факт и длину, а не молчит.
            if len(vector_text) > 4000:
                env.limits.append(
                    f"векторный запрос {len(vector_text)} символов длиннее окна "
                    "эмбеддера 4000: модель видит только начало, хвост запроса "
                    "в вектор не входит")
            if glossary_words:
                env.extra["vector_query_expanded"] = True
            try:
                vector = self._vector_after_embed(
                    rev, self.embedder.embed_one(vector_text), env)
            except Exception:
                vector = None
        # Фильтр по виду чанка применяется ДО обрезки лимитом. Иначе
        # `--kind file` отбрасывал уже выбранную десятку (в неё попадали
        # образцы баз), и документы выглядели ненайденными. Замерено на
        # temp-корпусе: text.pdf был 40-м при limit=60 и нулём при limit=10.
        # Запас под дедупликацию по пути: у одного файла бывает несколько чанков
        # (символ, файловое окно, документ), и без запаса `limit` съедался бы
        # копиями одного и того же файла.
        if kinds:
            fetch = max(int(limit) * 20, 200)
        elif mode == "code":
            # Режим кода фильтрует материал ПОСЛЕ слияния: документы, говорящие
            # о том же (планы, отчёты, документы слоя), заполняли запас limit*3
            # и вытесняли код (замер 26.12.2026: вопрос о поверхности инструментов
            # при limit=10 отдал 2 кода вместо 3 — surface.py не дошёл до слияния).
            # Запас тот же, что у фильтра вида чанка: хватает на код.
            fetch = max(int(limit) * 20, 200)
        else:
            fetch = max(int(limit) * 3, 12)
        # ВЕС КАНАЛА ТЕРМИНОВ — ЗАМЕРЕННЫЙ ВЫБОР, А НЕ КОНСТАНТА.
        #
        # Замер 09.12.2026 (10 вопросов CONBAT, rev-0024):
        #   с векторами   — вес 0,0 → 7/10, средний ранг 3,4;
        #                    0,3 → 7/10, 4,3; 0,5 → 7/10, 4,6; 0,8 → 7/10, 4,9;
        #   без векторов — 0,0 → 6/10, средний ранг 5,3;
        #                    0,8 → 6/10, средний ранг 3,3.
        #
        # Смысл: векторный канал уже несёт перевод (смысловой ключ чанка — это
        # `discharge policy`, а не `DischargePolicy`), и словарь рядом с ним
        # ДУБЛИРУЕТ сигнал — дубль размывает точное совпадение. А когда вектора
        # нет (нет модели, нет библиотеки, чужая ревизия), словарь остаётся
        # единственным мостом — и тогда он поднимает ранг почти вдвое.
        terms_weight = (0.8 if vector is None else 0.0)
        override = getattr(self, "terms_weight", None)
        if override is not None:
            terms_weight = float(override)
        name_hits: list = []
        name_report: dict = {}
        # Точные идентификаторы из словаря («версия прошивки» → VER_label)
        # идут в канал имён отдельным входом: это имя, а не слово.
        id_hints: list[str] = []
        for term in terms_hits:
            for ident in (term.get("ids") or []):
                if ident not in id_hints:
                    id_hints.append(str(ident))
        try:
            name_hits, name_report = self._name_channel(
                rev, [*glossary_words, *auto_added, *_latin_words(query)], id_hints)
        except Exception as exc:  # noqa: BLE001 — канал имён не роняет поиск
            env.limits.append(f"канал имён не применён: {type(exc).__name__}")
        # ПОРОГ ДОКАЗАТЕЛЬСТВА (09.12.2026): доля слов вопроса в пассаже и
        # косинус как дополнительная улика. Умолчания — из настроек; атрибут
        # фасада переопределяет (замер и проверка не должны зависеть от файла).
        share, floor = 0.5, 0.0
        try:
            from . import settings as settings_mod

            values = settings_mod.SettingsStore().load()
            share = float(values.get("search_evidence_share", share) or 0.0)
            floor = float(values.get("search_evidence_floor", floor) or 0.0)
        except Exception:  # noqa: BLE001 — настройки не имеют права ронять поиск
            pass
        override = getattr(self, "evidence_share", None)
        if override is not None:
            share = float(override)
        hits = self.lexvec.search_hybrid(
            rev, search_query, vector, limit=fetch,
            extra_query=(" ".join(terms_added) if terms_weight > 0 else ""),
            extra_weight=terms_weight,
            name_hits=name_hits, question=query,
            evidence_share=share, evidence_floor=floor,
            evidence_terms=list(terms_added) + list(id_hints))
        if name_report.get("words"):
            env.extra["name_channel"] = name_report
        if terms_added and terms_weight <= 0:
            env.extra["terms_used"] = False
            env.limits.append(
                "термины не применены: векторный канал доступен и уже несёт перевод "
                f"(слов было {len(terms_added)}; вес можно задать явно)"
            )
        # Один путь — одно место в ответе: лучший (первый по порядку выдачи) хит
        # на файл. Повтор пути читается агентом как «нашлось больше», хотя
        # файл тот же; проверка — tests/test_usefulness_contract.py.
        _seen_paths: set[str] = set()
        _unique = []
        for _hit in hits:
            _path = str(_hit.path)
            if _path in _seen_paths:
                continue
            _seen_paths.add(_path)
            _unique.append(_hit)
        hits = _unique
        if kinds:
            wanted = set(kinds)
            hits = [h for h in hits if h.source_kind in wanted][:max(1, int(limit))]
        # Порог доказательства: что отсеклось и чем осталось — в том же ответе.
        stats = getattr(self.lexvec, "last_evidence", None)
        if stats:
            env.extra["evidence"] = dict(stats)
            if stats.get("dropped"):
                env.limits.append(
                    "порог доказательства: отсечено пассажей "
                    f"{stats['dropped']} из {stats['before']} (доля слов "
                    f"{stats['share']}, косинус {stats['floor']})")
            if share > 0 and not hits and stats.get("before"):
                # Пустота после порога — это факт «в корпусе нет доказательств»,
                # а не ошибка и не топ-5 мусора: found=false с причиной.
                env.found = False
                env.error = ("нет доказательств: ни один пассаж не подтверждает "
                             f"вопрос (доля слов вопроса ниже {stats['share']:.2f}, "
                             "идентификатора и имени файла в них нет)")
                env.extra["suggest"] = ["переформулировать запрос словами корпуса",
                                        "symbol или code, если известно имя"]
                return env.to_dict()
        out = []
        stale = self.stale_paths()
        mix: dict[str, int] = {}
        for h in hits:
            item = {
                "chunk_id": h.chunk_id,
                "path": h.path,
                "node_id": h.node_id,
                "start_line": h.start_line,
                "end_line": h.end_line,
                "source_kind": h.source_kind,
                "score": h.score,
                "why": h.why,
            }
            # Материал хиты называется там, где он известен. `source_kind` —
            # про ЧАНК (символ, файловое окно, документ), а материал — про сам
            # ФАЙЛ (код, документ, данные). Без этой разницы ответ из пяти
            # документов выглядел как ответ по коду: замер 01.11.2026 на этом
            # корпусе — 12 ответов из 24 не содержали ни одного файла кода, и
            # видно это было только открыв пути вручную.
            material = formats_mod.group_of_material(str(h.path))
            if material:
                item["material"] = material
                mix[material] = mix.get(material, 0) + 1
            # Роль документа отдаётся только там, где она есть. Поле не
            # добавляется пустым: агент должен видеть признак, а не догадываться,
            # что пустая строка означает «не документ».
            if getattr(h, "doc_role", ""):
                from .docrole import ROLE_TITLES

                item["doc_role"] = h.doc_role
                item["doc_role_title"] = ROLE_TITLES.get(h.doc_role, h.doc_role)
            if h.path in stale:
                item["stale"] = True
            out.append(item)
        # NAMED-DOC BOOST (идея named-doc-boost): имя документа в запросе
        # поднимает чанки названного файла и НЕ фильтрует выдачу — при ошибочном
        # имени буст никого не находит, и состав выдачи остаётся прежним.
        if doc_named and out:
            try:
                from . import docname as docname_mod

                raised = docname_mod.boost(out, str(doc_named.get("name") or ""))
                if raised:
                    env.extra["named_doc_boost"] = {
                        "name": doc_named.get("name") or "", "hits": raised}
            except Exception as exc:  # noqa: BLE001 — буст не роняет поиск
                env.limits.append(f"буст имени документа не применён: {type(exc).__name__}")
        if mode == "code":
            # Материал хитов уже посчитан выше; фильтр стоит ДО обрезки ответом,
            # иначе `limit` съедался бы документами, а код не попадал вовсе.
            kept = [item for item in out if item.get("material") == "code"]
            dropped = len(out) - len(kept)
            out = kept
            if dropped:
                env.limits.append(
                    f"режим code: скрыто хитов другого материала — {dropped}")
        if mode in ("docs", "themes"):
            self._apply_levels(env, rev, query, out, mode=mode, limit=int(limit))
        # W3: канон впереди копии. Замер 30.11.2026: на запрос `bslc` все 20
        # хитов были копиями прогонов стенда, канона в выдаче не было, и агент
        # платил 826 токенов впустую. Меняется только ПОРЯДОК и пометка:
        # состав ответа не расширяется.
        if out:
            notes = self.canon_notes()
            if notes:
                from . import canon as canon_mod

                copies = canon_mod.apply_penalty(out, notes)
                if copies:
                    out[:] = canon_mod.sort_canon_first(out)
                    env.extra["copies_in_answer"] = copies
                    canon_paths = sorted({str(o.get("copy_of") or "") for o in out
                                          if o.get("copy_of")})[:3]
                    env.limits.append(
                        f"копий в выдаче: {copies} из {len(out)} — копия не удалена, "
                        f"но опущена ниже своего канона: " + ", ".join(canon_paths))
        # ПРОВЕНАНС ХИТА НАЗЫВАЕТ ВХОД (code-docs-split, срез 2): половина корпуса
        # в его контрольной сумме — `inlets.inlet_of`, то же правило, что у сумм
        # входов. Это НЕ замена `material`: материал — группа формата (код /
        # документ / данные), вход — раздел хеша (json/yaml: material=data,
        # inlet=docs). Один проход по ФИНАЛЬНОЙ выдаче: после фильтров режима и
        # добавлений уровней, до снимка ответа. Хит-сущность без пути поля не
        # получает и в `inlet_mix` не входит.
        inlet_mix: dict[str, int] = {}
        if out:
            from . import inlets as inlets_mod

            for item in out:
                path = str(item.get("path") or "")
                if not path:
                    continue
                name = inlets_mod.inlet_of(path)
                item["inlet"] = name
                inlet_mix[name] = inlet_mix.get(name, 0) + 1
        if inlet_mix:
            env.extra["inlet_mix"] = dict(sorted(inlet_mix.items()))
        env.result = out
        env.found = bool(out)
        if with_text and out:
            texts = self.lexvec.chunk_texts(rev, [str(o["chunk_id"]) for o in out])
            missing = 0
            for item in out:
                raw = texts.get(str(item["chunk_id"]))
                if raw is None:
                    missing += 1
                    continue
                item["snippet"] = _snippet_head(raw, text_width)
            env.extra["text_from_index"] = True
            env.extra["snippet_width"] = int(text_width)
            if missing:
                env.limits.append(
                    f"сниппет недоступен для {missing} из {len(out)} хитов: "
                    "в индексе нет сохранённого текста этих чанков"
                )
        if not out:
            env.extra["suggest"] = ["repo_map", "symbol", "live_read"]
        env.extra["vector_used"] = bool(vector)
        env.extra["vector_available"] = self.lexvec.vec_ok
        # Поправка по роли документа — часть ответа, а не тайна ранжирования.
        # Замер 09.12.2026: без неё на вопрос «где в коде» выдача целиком
        # состояла из планов и отчётов (4 из 10 попаданий), с ней — 7 из 10.
        priors = getattr(self.lexvec, "last_role_prior", None)
        if priors:
            env.extra["doc_role_prior"] = priors
        # W4(a): когда семантика выключена, это НАЗЫВАЕТСЯ. Тишина здесь
        # означала, что агент считает выдачу смысловой, хотя она только
        # лексическая: замер 30.11.2026 — `vectors_indexed=0` при живой
        # библиотеке и модели, и в ответе об этом не было ни слова.
        if not vector:
            reason = "векторов в ревизии нет или модель недоступна"
            try:
                status = self.embedder.status()
                if not status.available and getattr(status, "reason", ""):
                    reason = str(status.reason)
            except Exception:  # noqa: BLE001 — причина необязательна
                pass
            env.limits.append(f"семантика выключена: {reason}; поиск идёт по лексике")
        # Состав ответа по материалу: агент видит, что выдача целиком из
        # документов, и может сразу сузить запрос, а не платить вторым вызовом.
        if mix:
            env.extra["material_mix"] = dict(sorted(mix.items()))
        # Если код в выдаче не появился, а кодовые совпадения есть, лучший из них
        # называется отдельным полем. Это НЕ изменение ранжирования (порядок
        # остаётся прежним) и НЕ дополнительный хит: замер 01.11.2026 показал,
        # что в 12 ответах из 24 не было ни одного файла кода при кодовых
        # совпадениях в корпусе, и агент платил за это вторым запросом.
        if out and not mix.get("code"):
            try:
                wider = self.lexvec.search_hybrid(rev, query, vector,
                                                  limit=max(int(limit) * 4, 40))
                for candidate in wider:
                    if formats_mod.group_of_material(str(candidate.path)) == "code":
                        env.extra["code_candidate"] = {
                            "path": candidate.path,
                            "start_line": candidate.start_line,
                            "end_line": candidate.end_line,
                            "score": candidate.score,
                            "note": "лучшее кодовое совпадение вне выдачи: в ней нет "
                                    "ни одного файла кода",
                        }
                        break
            except Exception:  # noqa: BLE001 — подсказка не имеет права ронять поиск
                pass
        if self._global_intent(query):
            # hierarchical-communities, срез 1 (20.12.2026): глобальный вопрос
            # («как устроен слой поиска») получает отчёты сообществ верхнего
            # уровня рядом с хитами; выдача и её порядок НЕ меняются.
            reports_global = self._global_community_reports(query)
            if reports_global.get("available"):
                env.extra["communities_global"] = reports_global
                env.limits.append(
                    "глобальный вопрос: приложены отчёты сообществ верхнего уровня "
                    f"(mode={reports_global.get('mode')}, level={reports_global.get('level')}, "
                    f"{len(reports_global.get('items') or [])} из {reports_global.get('communities')}); "
                    "подробнее — операция communities")
            else:
                env.extra["communities_global"] = reports_global
                env.limits.append(
                    "отчёты сообществ не приложены: "
                    + str(reports_global.get("reason") or "причина не названа"))
        self.attach_stale(env, [h.path for h in hits])
        if answer:
            self._answer_mode(env, f"Найдено по запросу «{query}»", out)
        return env.to_dict()

    # ------------------------------------------------------------------
    # Dual-level поиск (этап 4)
    # ------------------------------------------------------------------

    def _apply_levels(self, env, rev: str, query: str, out: list[dict], *,
                      mode: str, limit: int) -> None:
        """Добавить уровень «тема» к лексической выдаче и назвать деградацию.

        Порядок проверок — от причины к следствию: издание, настройка модели, слой.
        Каждая проверка называет СВОЮ причину, потому что действия читателя разные:
        лицензия, настройка `llm_*`, проход извлечения.

        Чего метод не делает: не меняет порядок и оценки лексических хитов. Он
        добавляет недостающие хиты с пометкой `match_kind=entity` и дописывает
        `matched_entities` тем, что уже были найдены лексикой. Иначе `search`
        перестал бы быть сравним с прежними замерами.
        """
        from . import docgraph_ops, duallevel
        from . import edition as edition_mod

        for item in out:
            item.setdefault("match_kind", "lexical" if "лексика" in str(item.get("why")) else "vector")
            item.setdefault("match_channels", ["лексика"] if "лексика" in str(item.get("why")) else ["вектор"])

        def degrade(code: str, reason: str) -> None:
            text = duallevel.describe_degraded(code, reason)
            env.extra["degraded"] = {"code": code, "reason": reason, "text": text}
            env.limits.append(text)

        # 1. Издание: уровень «тема» объявлен возможностью `doc-graph` (pro).
        denial = edition_mod.feature_denial("doc-graph")
        if denial:
            degrade(duallevel.DEGRADE_EDITION, denial)
            return

        # 2. Темы: читаются из слоя, модель для них не нужна. Поэтому режим `themes`
        # решается ДО проверки модели: иначе он упирался бы в настройку, которая ему
        # не требуется, и называл бы не тот ресурс (замер: `--mode themes` отвечал
        # «LLM не настроен» при живом слое).
        if mode == "themes":
            themes_conn = duallevel.open_layer(self.cfg)
            try:
                ready, reason = duallevel.layer_ready(themes_conn, rev)
                if not ready:
                    degrade(duallevel.DEGRADE_LAYER, reason)
                    return
                themes = duallevel.themes_of(themes_conn, rev, limit=limit)
                env.extra["themes"] = themes
                if not themes:
                    degrade("themes_not_built",
                            "слой тем не собран: темы и сводки появляются этапом 5 "
                            "плана «Агентские интеграции и документный граф»")
                return
            finally:
                if themes_conn is not None:
                    themes_conn.close()

        # 3. Настройка модели: без неё ключи запроса не извлечь.
        from . import llm as llm_mod
        from . import settings as settings_mod

        try:
            values = dict(settings_mod.SettingsStore().load())
        except Exception:  # noqa: BLE001 — настройки не имеют права ронять поиск
            values = dict(settings_mod.DEFAULTS)
        client = llm_mod.LLMClient(self.cfg, config=llm_mod.config_from_settings(values))
        state = client.status()
        if not state.get("configured"):
            degrade(duallevel.DEGRADE_NO_LLM,
                    str(state.get("reason") or state.get("code") or "LLM не настроен"))
            return

        # 3. Слой: уровень «тема» читает сущности и их упоминания.
        conn = duallevel.open_layer(self.cfg)
        try:
            ready, reason = duallevel.layer_ready(conn, rev)
            if not ready:
                degrade(duallevel.DEGRADE_LAYER, reason)
                return

            keys = duallevel.extract_keys(client, query)
            env.extra["levels"] = {
                "mode": mode,
                "high_level": keys.get("high_level") or [],
                "low_level": keys.get("low_level") or [],
                "keys_cached": bool(keys.get("cached")),
                "llm_calls": int(keys.get("calls") or 0),
                "entities": [],
                "entity_hits": 0,
            }
            if keys.get("code"):
                degrade(str(keys["code"]), str(keys.get("reason") or ""))
                return
            all_keys = list(keys.get("high_level") or []) + list(keys.get("low_level") or [])
            matched = duallevel.match_entities(conn, rev, all_keys, limit=max(10, limit))
            env.extra["levels"]["entities"] = matched
            if not matched:
                env.limits.append(
                    "уровень «тема»: сущностей по ключам не найдено — выдача только "
                    "лексическая (ключи названы в levels)")
                return

            chunks = duallevel.entity_chunks(
                conn, rev, [m["entity_id"] for m in matched],
                per_entity=docgraph_ops.MAX_CITATIONS)
            by_chunk: dict[str, list[dict]] = {}
            for chunk in chunks:
                by_chunk.setdefault(chunk["chunk_id"], []).append(chunk)

            by_name = {m["entity_id"]: m for m in matched}
            # Хиты лексики, у которых есть упоминание сущности, получают её молча:
            # это тот же факт, и второй раз он в выдачу не добавляется.
            positions = {str(item.get("chunk_id")): item for item in out}
            added = 0
            for chunk_id, items in by_chunk.items():
                present = positions.get(chunk_id)
                entity_marks = [{
                    "entity_id": chunk["entity_id"],
                    "name": by_name.get(chunk["entity_id"], {}).get("name", ""),
                    "matched_on": by_name.get(chunk["entity_id"], {}).get("matched_on", ""),
                    "matched_key": by_name.get(chunk["entity_id"], {}).get("matched_key", ""),
                    "locator": chunk["locator"],
                } for chunk in items]
                if present is not None:
                    present.setdefault("matched_entities", []).extend(entity_marks)
                    continue
                if added >= limit:
                    continue
                first = items[0]
                hit = {
                    "chunk_id": chunk_id,
                    "path": first["path"],
                    "node_id": None,
                    "start_line": first["start_line"],
                    "end_line": first["end_line"],
                    "source_kind": "doc",
                    "score": round(0.3 + 0.02 * len(entity_marks), 4),
                    "why": "совпало по: тема (" + ", ".join(
                        mark["name"] for mark in entity_marks if mark["name"]) + ")",
                    "match_kind": "entity",
                    "match_channels": ["тема"],
                    "matched_entities": entity_marks,
                    "locator": first["locator"],
                }
                out.append(hit)
                added += 1
            env.extra["levels"]["entity_hits"] = added
            if added:
                env.limits.append(
                    f"уровень «тема» добавил хитов: {added} (match_kind=entity); "
                    "порядок лексической выдачи не менялся")
        finally:
            if conn is not None:
                conn.close()

    def op_doc_search_levels(self, query: str, limit: int = 20,
                             mode: str = "both") -> dict:
        """Dual-level поиск: локальные факты и глобальный уровень одним ответом.

        Зачем отдельная операция, а не ещё один `mode` у `search`. У `search` уже
        есть свой контракт: плоский список хитов, режим «одним ответом», материал
        и роль документа, пометки устаревания. Двухуровневый ответ имеет ДРУГУЮ
        форму — два названных уровня и связи между ними, — и вторая форма внутри
        первого контракта сломала бы сравнение с прежними замерами: клиент,
        ждущий список, получил бы словарь. Поэтому `search` остаётся прежним, а
        уровни живут отдельной операцией, с тем же движком (`search_hybrid`) и с
        тем же источником адресов (`entity_mention`), что и `search --mode docs`.

        Что чем закрыто. Локальный уровень — обычный поиск: он не платный и
        работает под любым изданием. Глобальный читает документный граф, то есть
        возможность `doc-graph`: под изданием без неё режим `global` отказывает с
        причиной, а режим `both` выдаёт локальные факты и называет неполноту в
        `limits` (правило 2 документа изданий: базовый поиск бесплатен).

        Чего операция не делает: не пишет текст за агента и не выдумывает связь.
        Сущность без адреса упоминания в ответ не попадает, её число называется
        в `rejected_no_citation`. Пустой слой не выдаётся за «связей нет»: у
        пустоты есть свой код и своя причина.
        """
        env = self.make_env("doc_search_levels")
        if not _require_choice(env, "doc_search_levels", "mode", mode or "both"):
            return env.to_dict()
        mode = str(mode or "both")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        from . import docgraph_ops, duallevel
        from . import edition as edition_mod

        # Гейт спрашивается ДО работы: режим `global` целиком про граф, и
        # отказывать надо до поиска, а не после него.
        denial = ""
        if mode in (duallevel.LEVEL_GLOBAL, duallevel.LEVEL_BOTH):
            denial = edition_mod.feature_denial("doc-graph")
        if denial and mode == duallevel.LEVEL_GLOBAL:
            env.found = False
            env.error = f"EditionRefusal: {denial}"
            env.extra["refused"] = {
                "reason": denial,
                "operation": "doc_search_levels",
                "feature": "doc-graph",
                "requires_edition": self.edition_state().feature_edition("doc-graph"),
                "edition": self.edition_state().effective,
                "suggest": ("что работает без графа: mode=local; какое издание "
                            "действует: python tools/ragraf.py edition"),
            }
            self._record_edition_denied("doc_search_levels", denial)
            return env.to_dict()

        vector = None
        if self.embedder.available():
            try:
                vector = self._vector_after_embed(
                    rev, self.embedder.embed_one(query), env)
            except Exception:  # noqa: BLE001 — без вектора работает лексика
                vector = None
        hits = self.lexvec.search_hybrid(rev, query, vector,
                                         limit=max(1, int(limit)))
        stale = self.stale_paths()
        local: list[dict] = []
        for hit in hits:
            lexical = "лексика" in str(hit.why)
            item = {
                "chunk_id": hit.chunk_id,
                "path": hit.path,
                "node_id": hit.node_id,
                "start_line": hit.start_line,
                "end_line": hit.end_line,
                "source_kind": hit.source_kind,
                # Адрес локального факта — та же форма, что у остальных
                # операций: её принимает `code`, `doc_get`, `live_read`.
                "locator": docgraph_ops.locator(hit.path, hit.start_line,
                                                hit.end_line),
                "score": hit.score,
                "why": hit.why,
                "match_kind": "lexical" if lexical else "vector",
                "match_channels": ["лексика"] if lexical else ["вектор"],
                # Пустой список не значит «сущностей нет»: он значит, что
                # глобальный уровень не дал связи для этого факта (причина —
                # в `global`). Так поле честнее отсутствия поля.
                "via_entities": [],
            }
            if str(hit.path) in stale:
                item["stale"] = True
            local.append(item)

        result: dict[str, Any] = {"query": query, "mode": mode}
        if mode != duallevel.LEVEL_GLOBAL:
            result["local"] = {
                "level": duallevel.LEVEL_LOCAL,
                "found": bool(local),
                "count": len(local),
                "hits": local,
            }
        if mode == duallevel.LEVEL_LOCAL:
            env.result = result
            env.found = bool(local)
            if not local:
                env.limits.append(
                    "локальных фактов нет: запрос не совпал ни с одним чанком")
                env.extra["suggest"] = ["search", "doc_search", "repo_map"]
            self.attach_stale(env, [str(item["path"]) for item in local])
            return env.to_dict()

        block: dict[str, Any] = {
            "level": duallevel.LEVEL_GLOBAL,
            "found": False,
            "count": 0,
            "entities": [],
            "relations": [],
            "reason": "",
            "code": "",
            "links": {"hits": len(local), "hits_with_entities": 0,
                      "entities": 0, "relations": 0, "relations_linked": 0},
        }

        def incomplete(code: str, reason: str) -> None:
            """Назвать неполноту глобального уровня — полем и строкой в limits."""
            block["code"] = code
            block["reason"] = reason
            text = duallevel.describe_global_level(code, reason)
            env.extra["degraded"] = {"code": code, "reason": reason,
                                     "text": text,
                                     "level": duallevel.LEVEL_GLOBAL}
            env.limits.append(text)

        if denial:
            incomplete(duallevel.DEGRADE_EDITION, denial)
        elif not local:
            incomplete(duallevel.DEGRADE_NO_LOCAL,
                       f"запрос «{query}» не дал ни одного локального факта")
        else:
            conn = duallevel.open_layer(self.cfg)
            try:
                state = docgraph_ops.layer_state(conn, rev)
                if not state.get("built"):
                    incomplete(duallevel.DEGRADE_LAYER,
                               str(state.get("reason") or "слой пуст"))
                else:
                    facts = duallevel.facts_of_chunks(
                        conn, rev, [str(item["chunk_id"]) for item in local],
                        limit=duallevel.MAX_LEVEL_FACTS)
                    by_chunk: dict[str, list[dict]] = {}
                    for entity in facts["entities"]:
                        via = entity.get("via_chunk") or {}
                        chunk_id = str(via.get("chunk_id") or "")
                        if not chunk_id:
                            continue
                        by_chunk.setdefault(chunk_id, []).append({
                            "entity_id": entity["entity_id"],
                            "name": entity["name"],
                            "kind": entity["kind"],
                            "locator": str(via.get("locator") or ""),
                        })
                    for item in local:
                        item["via_entities"] = by_chunk.get(
                            str(item["chunk_id"])) or []
                    block.update({
                        "found": bool(facts["entities"] or facts["relations"]),
                        "count": len(facts["entities"]) + len(facts["relations"]),
                        "entities": facts["entities"],
                        "relations": facts["relations"],
                        "rejected_no_citation": int(
                            facts.get("rejected_no_citation") or 0),
                        "truncated": bool(facts.get("truncated")),
                        "links": {
                            "hits": len(local),
                            "hits_with_entities": sum(
                                1 for item in local if item.get("via_entities")),
                            "entities": len(facts["entities"]),
                            "relations": len(facts["relations"]),
                            "relations_linked": sum(
                                1 for rel in facts["relations"]
                                if rel.get("via_chunk")),
                        },
                    })
                    if facts.get("reason"):
                        env.limits.append(str(facts["reason"]))
                    if not block["found"]:
                        # Слой собран, но в этих чанках упоминаний нет. Это
                        # честное «связей нет», и оно НЕ то же самое, что
                        # несобранный слой: коды разные, действия разные.
                        block["code"] = "no_facts_in_chunks"
                        block["reason"] = (
                            "слой собран, но в чанках выдачи нет ни упоминаний "
                            "сущностей, ни связей: это «связей нет», а не "
                            "пустой слой")
                        env.limits.append(block["reason"])
            finally:
                if conn is not None:
                    conn.close()

        result["global"] = block
        if mode == duallevel.LEVEL_GLOBAL:
            env.found = bool(block["found"])
        else:
            # В режиме `both` локальный уровень самодостаточен: отсутствие
            # глобального не делает ответ пустым, но и молчать о нём нельзя.
            env.found = bool(result["local"]["found"] or block["found"])
        env.result = result
        self.attach_stale(env, [str(item["path"]) for item in local])
        if not env.found:
            env.extra["suggest"] = ["search", "doc_search", "doc_status"]
        return env.to_dict()

    def _answer_mode(self, env, title: str, items: list[dict],
                     notes: list[str] | None = None) -> None:
        """Заменить структурный результат готовым ответом (P2-2).

        Оболочка (`op`, `index_rev`, `capability`, `found`) остаётся: это
        контракт, по которому клиент понимает, на какую ревизию опирается ответ.
        Убирается СЛУЖЕБНОЕ из `result`: там остаются текст ответа и ссылки.
        """
        sources, total = _answer_sources(items)
        text = _answer_text(title, sources, total, notes=notes)
        env.extra["answer_mode"] = True
        env.extra["answer_chars"] = len(text)
        env.extra["answer_sources"] = sources
        env.result = {"answer": text, "sources": sources,
                      "sources_total": total}
        if len(text) > 2048 and env.limits:
            env.limits.append(
                f"ответ длиннее 2 КБ ({len(text)} символов): сузьте запрос или "
                f"уменьшите limit"
            )

    def op_grep(self, pattern: str, path: str | None = None, ignore_case: bool = False,
                all_hits: bool = True, limit: int = 0) -> dict:
        """Исчерпывающий перебор по тексту индекса (W6).

        ЗАЧЕМ ОТДЕЛЬНАЯ ОПЕРАЦИЯ. Замер 30.11.2026: нужны были ВСЕ вызовы
        `WRITE_COMMAND` по семи деревьям; `search` отдаёт топ выдачи и на этот
        вопрос не отвечает, поэтому снаружи был написан `survey.py`, а 42 адреса
        из его итога в индексе не нашлись вовсе. Разница между «лучшее
        совпадение» и «все совпадения» — не в удобстве, а в том, что обзор
        множества без второго инструмента не строится.

        ИСТОЧНИК — `chunk_text` + `chunk_map`: оба уже лежат в индексе, и
        номер строки берётся из `chunk_map.start_line`, а не угадывается. Если
        сохранённого текста нет (старая ревизия, чужой корпус) — честная
        причина и предлагается `search`/`live_read`, а не пустой ответ.

        ФОРМА ВЫВОДА — адреса `путь:строка:текст`: её можно сверить с `rg -n`
        множествами, а не глазами.
        """
        import re as _re

        env = self.make_env("grep")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        if not (pattern or "").strip():
            env.found = False
            env.error = "не задан шаблон: укажите --grep <регулярное выражение>"
            return env.to_dict()
        try:
            rx = _re.compile(pattern, _re.IGNORECASE if ignore_case else 0)
        except _re.error as exc:
            env.found = False
            env.error = f"шаблон не разобран: {exc}"
            return env.to_dict()
        # Чанки ревизии: файловые и символьные. Таблица — в лексическом
        # хранилище (там же, где текст), а не в графе.
        try:
            rows = self.lexvec.conn.execute(
                "SELECT chunk_id, path, source_kind, start_line FROM chunk_map"
                " WHERE rev_id = ? AND path IS NOT NULL ORDER BY path, start_line",
                (rev,),
            ).fetchall()
        except Exception as exc:  # noqa: BLE001 — отсутствие таблицы называется причиной
            env.found = False
            env.error = f"таблица чанков недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        wanted = str(path or "").strip()
        if wanted:
            rows = [r for r in rows if self._grep_path_match(str(r["path"]), wanted)]
        ids = [str(r["chunk_id"]) for r in rows]
        texts = self.lexvec.chunk_texts(rev, ids) if ids else {}
        if ids and not texts:
            env.found = False
            env.error = ("в индексе нет сохранённого текста чанков: перебор невозможен; "
                         "пересоберите индекс или используйте search/live_read")
            return env.to_dict()
        limit_n = 0 if all_hits else max(0, int(limit or 0))
        found: dict[tuple[str, int], dict] = {}
        from . import inlets as inlets_mod

        for row in rows:
            cid = str(row["chunk_id"])
            raw = texts.get(cid)
            if raw is None:
                continue
            path_s = util.to_posix(str(row["path"]))
            start = int(row["start_line"] or 0)
            lines = raw.splitlines()
            for index, line in enumerate(lines):
                # Строка 0 — служебный заголовок чанка («function foo (path:12)»),
                # а не текст файла: совпадение в нём дало бы адрес заголовка
                # вместо строки кода.
                if index == 0 or not line or not rx.search(line):
                    continue
                line_no = start + index - 1 if start else 0
                key = (path_s, int(line_no))
                if key in found:
                    # Тот же адрес из символьного и файлового чанка — одно
                    # совпадение: считать дважды значило бы «удвоить» перебор.
                    continue
                found[key] = {
                    "path": path_s,
                    "inlet": inlets_mod.inlet_of(path_s),
                    "line": int(line_no),
                    "text": line.rstrip()[:400],
                    "chunk_id": cid,
                    "source_kind": str(row["source_kind"] or ""),
                }
                if limit_n and len(found) >= limit_n:
                    break
            if limit_n and len(found) >= limit_n:
                break
        items = [found[key] for key in sorted(found)]
        env.result = items
        env.found = bool(items)
        env.extra["count"] = len(items)
        env.extra["chunks_scanned"] = len(rows)
        env.extra["source"] = "index:chunk_text"
        env.extra["pattern"] = pattern
        if not items:
            env.extra["suggest"] = ["search", "live_read"]
        if limit_n and len(items) >= limit_n:
            env.limits.append(
                f"обрезано на {len(items)} совпадениях (`--all-hits` — без предела)")
        self.attach_stale(env, [item["path"] for item in items[:200]])
        return env.to_dict()

    @staticmethod
    def _grep_path_match(path: str, wanted: str) -> bool:
        """Фильтр пути: префикс каталога или glob, если в шаблоне есть `*`."""
        need = util.to_posix(wanted).strip("/")
        have = util.to_posix(path)
        if "*" in need or "?" in need:
            return util.glob_match(have, need)
        return have == need or have.startswith(need + "/")

    def op_search_corpora(self, query: str, corpora: list[str] | None = None,
                          context: str = "", limit_per_corpus: int = 3,
                          workers: int = 8, budget_ms: int = 4000,
                          check_stale: bool = True,
                          factory: Any = None) -> dict:
        """1b. Поиск по НЕСКОЛЬКИМ корпусам с ответом по каждому (этап 2).

        Почему операция живёт в фасаде, а работа — в `fanout`. Фасад привязан к
        одному корпусу и одному потоку; fan-out обслуживает много корпусов
        сразу, в своих потоках — поэтому здесь только конверт, а правила
        обхода, RRF и бюджета — в `src/ragraf/fanout.py`.

        Главное свойство: ревизия не смешивается. У конверта своей ревизии НЕТ
        (`index_rev: null`), у каждого хита и у каждого блока корпуса — своя.
        Подставить сюда ревизию вызывающего было бы выдачей одного корпуса за
        другой — ровно то, что закрыто дефектом B1.
        """
        from . import fanout as fanout_mod

        env = self.make_env("search_corpora")
        env.index_rev = None
        env.capability = ""
        try:
            body = fanout_mod.search(
                query=query,
                names=list(corpora or []),
                context=context,
                caller_config=self.cfg.config_path,
                limit_per_corpus=limit_per_corpus,
                workers=workers,
                budget_ms=budget_ms,
                check_stale=check_stale,
                factory=factory,
            )
        except ValueError as exc:
            env.found = False
            env.error = str(exc)
            env.result = {"corpora": [], "merged": [], "not_consulted": [],
                          "budget": {"ms": int(budget_ms), "used_ms": 0,
                                     "exhausted": False}}
            env.limits.append(str(exc))
            return env.to_dict()
        env.found = bool(body.get("found"))
        env.result = body
        env.limits.extend(body.get("limits") or [])
        return env.to_dict()

    def op_corpora_map(self, context: str = "", check_stale: bool = False,
                       detail: bool = False) -> dict:
        """13a. Карта корпусов: состояние всех без открытия фасадов (этап 3).

        Цель — ≤ 50 мс на 100 корпусов, поэтому здесь только реестр и `stat`.
        Открытие фасада стоит 6–20 мс и +3 МБ, а карта нужна ДО выбора корпуса:
        открывать 100 фасадов, чтобы узнать список, — это 0,3–2 с и лишние
        сотни мегабайт ради строки таблицы.
        """
        from . import corporamap

        env = self.make_env("corpora_map")
        try:
            body = corporamap.build(
                check_stale=check_stale,
                detail=detail,
                context=context,
                caller_config=self.cfg.config_path,
            )
        except ValueError as exc:
            env.found = False
            env.error = str(exc)
            env.result = {"corpora": [], "count": 0, "elapsed_ms": 0}
            env.limits.append(str(exc))
            return env.to_dict()
        env.result = body
        env.found = bool(body.get("corpora"))
        env.limits.extend(body.get("limits") or [])
        return env.to_dict()

    def op_search_multi(self, queries: list[str], limit: int = 20,
                        scope: str | None = None, regex: bool = False,
                        answer: bool = False) -> dict:
        """1a. Поиск «одним ответом»: несколько запросов, копии, кодировки (P1-1).

        Зачем операция. Один и тот же текст живёт в проекте в десяти местах:
        «Allowed formats» — это восемь копий `php/Wizard/Files*.php`,
        `upload.php` и `templates/Files.html`. Агент искал их грепом по
        одному запросу за раз (2–4 обращения) и всё равно не знал, какой
        файл РАБОЧИЙ, а какой копия, — это выяснялось отдельным чтением JS.
        Здесь на это отвечает один вызов.

        Что делает:
          1. по каждому запросу — ЛИТЕРАЛЬНЫЙ поиск по тексту чанков
             (не по токенам: строка `'MCH', 'MOL'` токенами не ищется),
             с проверкой точным сравнением и с предварительным отбором по FTS;
          2. кодировка файла называется в каждом хите: часть файлов BWO в
             CP1251, и без этого поля нельзя понять, почему раньше русская
             строка не находилась (P1-1, `textdec.py`);
          3. хиты группируются по СЕМЕЙСТВАМ ФАЙЛОВ (`Files.php`…`Files7.php`),
             и у каждого файла названа роль: точка входа / активный (на него
             ссылаются из кода или из разметки) / копия, на которую никто не
             ссылается. Роль подкреплена ссылкой `path:line`;
          4. семейства с активным файлом идут раньше прочих.

        Параметр `regex=True` включает регулярное выражение: предварительный
        отбор берёт из него самую длинную буквенную часть, а точное совпадение
        проверяется регуляркой (за это отвечает `LiteralSearch`).
        """
        env = self.make_env("search_multi")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        if isinstance(queries, str):
            queries = [queries]
        clean = [str(q) for q in (queries or []) if str(q).strip()]
        if not clean:
            env.found = False
            env.error = "не передано ни одного запроса"
            env.extra["suggest"] = ["search"]
            return env.to_dict()

        started = time.perf_counter()
        # Сначала сам поиск, и только потом разбор структуры — ПО НАЙДЕННЫМ
        # файлам. Порядок важен: разбор ссылок и точек входа для всего корпуса
        # (на BWO это 142 тысячи рёбер и 141 тысяча записей реестра) занимал
        # больше пяти секунд, тогда как для ответа нужны лишь те файлы, где
        # совпадение нашлось.
        files_basic = analysis.files_index(self.graph, rev)

        per_query: list[dict] = []
        hit_paths: dict[str, int] = {}
        methods: dict[str, int] = {}
        from . import inlets as inlets_mod

        for q in clean:
            hits, method = self.lexvec.literal_hits(
                rev, q, limit=limit, path_prefix=scope, regex=regex
            )
            methods[method] = methods.get(method, 0) + 1
            items = []
            for h in hits:
                path = str(h["path"])
                info = files_basic.get(path)
                item = {
                    "path": path,
                    "inlet": inlets_mod.inlet_of(path),
                    "line": h["line"],
                    "chunk_id": h["chunk_id"],
                    "source_kind": h["source_kind"],
                    "lang": h["lang"] or (info.lang if info else ""),
                    # Кодировка — не украшение: по ней объясняется, почему файл
                    # в CP1251 раньше не находился по русской строке.
                    "encoding": info.encoding if info else "",
                    "text": h["text"],
                }
                items.append(item)
                hit_paths[path] = hit_paths.get(path, 0) + 1
            per_query.append({
                "query": q,
                "regex": bool(regex),
                "method": method,
                "hits": items,
                "hit_count": len(items),
                "files": len({i["path"] for i in items}),
            })

        kn = analysis.knowledge(self.graph, self.lexvec.conn, rev, with_entrypoints=False,
                                root=self.cfg.root, targets=set(hit_paths))
        # Точки входа — без прохода по разметке: для ответа о копиях хватает
        # роутов, суперглобальных переменных и CLI, а полный проход по тексту
        # корпуса стоил бы секунд (приёмка P1-1 — ответ за 2 с).
        entrypoints = analysis.detect_entrypoints(self.graph, self.lexvec.conn, rev,
                                                  kn.files, kn.refs, text_scan=False,
                                                  root=self.cfg.root,
                                                  targets=set(hit_paths))

        families, group_notes = self._group_hits(hit_paths, kn, entrypoints, rev,
                                                 all_files=files_basic)
        env.result = {
            "scope": scope or "весь корпус",
            "queries": per_query,
            "families": families,
            "summary": {
                "queries": len(clean),
                "hits": sum(q["hit_count"] for q in per_query),
                "files": len(hit_paths),
                "families": len(families),
                "methods": dict(sorted(methods.items())),
                "seconds": round(time.perf_counter() - started, 3),
            },
        }
        env.found = bool(hit_paths)
        if not env.found:
            env.extra["suggest"] = ["search", "repo_map", "symbol"]
            env.limits.append(
                "совпадений нет: проверьте написание строки либо ищите по смыслу через search"
            )
        env.extra["grouping"] = (
            "хиты сгруппированы по семействам файлов (одно имя с разными номерами); "
            "роль файла подтверждена ссылками кода или разметки"
        )
        for note in group_notes:
            env.limits.append(note)
        self.attach_stale(env, sorted(hit_paths)[:200])
        if answer:
            answer_items: list[dict] = []
            for q in per_query:
                for h in q.get("hits", []):
                    answer_items.append({"path": h.get("path"), "line": h.get("line"),
                                         "name": f"[{q.get('query')}]"})
            self._answer_mode(
                env, f"Литеральный поиск по {len(queries)} запросам: "
                     f"{sum(q['hit_count'] for q in per_query)} совпадений",
                answer_items,
            )
        return env.to_dict()

    def op_diff(self, since: str | None = None, limit: int = 50) -> dict:
        """P2-1. Что изменилось между ревизиями: файлы, символы, рёбра, регрессии.

        Зачем операция. Дрейф был только у слоя баз, а вопрос «после серии правок
        ничего не сломалось?» задавался глазами по диффу. Здесь на него отвечают
        факты ИНДЕКСА: что добавилось и исчезло, кто потерял вызывающих
        («эта функция больше нигде не вызывается») и какая таблица перестала
        заполняться.

        Границы доверия названы в ответе: сравниваются факты двух ревизий, и если
        одна из них собрана с `capability=degraded`, часть рёбер отсутствовала —
        тогда «исчезло» может означать «не было разобрано».
        """
        from . import code_diff

        env = self.make_env("diff")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        prev = (since or "").strip() or self._previous_rev(rev)
        if not prev:
            env.found = False
            env.error = ("предыдущая ревизия не найдена: сравнить не с чем. "
                         "Укажите `since` явно.")
            env.extra["suggest"] = ["index_status", "drift_report"]
            return env.to_dict()
        data = code_diff.code_diff(self.graph, prev, rev,
                                   limit=max(1, min(200, int(limit or 50))))
        env.result = data
        env.found = not data.get("same")
        if data.get("same"):
            env.extra["note"] = data.get("note")
        for rev_name in ("from", "to"):
            mode = (data.get("modes") or {}).get(rev_name) or {}
            if str(mode.get("capability") or "") not in ("", "full"):
                env.limits.append(
                    f"ревизия {mode.get('rev_id')} собрана в режиме "
                    f"{mode.get('capability')}: часть связей отсутствовала, и "
                    f"«исчезло» здесь не всегда означает «удалено из кода»"
                )
        env.extra["regressions"] = {
            "callers_lost": (data.get("callers_lost") or {}).get("count", 0),
            "writes_lost": (data.get("writes_lost") or {}).get("count", 0),
        }
        return env.to_dict()

    def op_note(self, text: str, task: str = "", tags: list[str] | None = None,
                path: str = "") -> dict:
        """P2-3. Записать заметку о решении: короткое знание между сессиями.

        Зачем. Найденное в одной сессии («в этой базе часть колонок генерируемые —
        писать нельзя») следующая сессия переоткрывает заново: знание хранится
        только в переписке. Заметка живёт в control-хранилище корпуса, то есть
        рядом с журналом и ревизиями, и не попадает в индекс кода.

        Заметка — не факт о коде: она не проверяется индексом. Поэтому в ответе
        чтения (`notes`) у каждой записи видны автор, время и задача, а поле
        `source` прямо говорит `note` — чтобы её нельзя было принять за ребро
        графа или строку файла.
        """
        from .notes import NotesStore

        env = self.make_env("note")
        text = (text or "").strip()
        if not text:
            env.found = False
            env.error = "текст заметки пуст: записывать нечего"
            return env.to_dict()
        store_obj = NotesStore(self.control)
        try:
            record = store_obj.add(text, task=task, tags=tags or [],
                                   path=path, agent=self.agent or "",
                                   rev_id=self.current_rev() or "")
        except Exception as exc:  # noqa: BLE001 — журнал заметок не должен ломать работу
            env.found = False
            env.error = f"заметку записать не удалось: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = record
        env.found = True
        env.extra["note_count"] = store_obj.count(task=task)
        return env.to_dict()

    def op_notes(self, task: str | None = None, query: str | None = None,
                 limit: int = 50) -> dict:
        """P2-3. Прочитать заметки: по задаче и/или по подстроке текста."""
        from .notes import NotesStore

        env = self.make_env("notes")
        store_obj = NotesStore(self.control)
        try:
            records = store_obj.list(task=task, query=query,
                                     limit=max(1, min(500, int(limit or 50))))
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"заметки прочитать не удалось: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = records
        env.found = bool(records)
        env.extra["source"] = "note"
        env.extra["note"] = (
            "заметки — знание АГЕНТА, а не факт индекса: они не проверены кодом, "
            "поэтому не заменяют `search`/`symbol`"
        )
        env.extra["total"] = store_obj.count(task=task)
        if not records:
            env.extra["suggest"] = ["note"]
        return env.to_dict()

    # ---------------- память фактов (возможность memory-facts, уровень pro) ----------------
    #
    # Почему отдельный слой, а не заметки. Заметка append-only: у неё нет версии,
    # срока жизни и запрета противоречий, поэтому две несовместимые записи
    # сосуществуют молча. Факт отличается ключом (один активный на
    # namespace+subject+predicate), версией с историей замещений и сроком жизни,
    # который СКРЫВАЕТ, но не удаляет. Механика — `facts.py`.
    #
    # Гейт один на все пять операций: `_feature_module` отличает «модуля нет в
    # этой сборке» от «нет его зависимости» и отвечает причиной, а не пустотой.

    def _facts_store(self, operation: str):
        """Модуль памяти фактов и отказ, если его нет в сборке.

        Общая точка для пяти операций: гейт издания и `FeatureUnavailable`
        обязаны быть одинаковыми, иначе одна операция ответит причиной, а другая
        пустым результатом на той же сборке.
        """
        return self._feature_module(operation, "facts", "memory-facts")

    def _facts_fact_store(self, facts_mod):
        """FactStore с областью сессии: активный task/сеанс гейта, иначе среда.

        Область по умолчанию никогда не «все»: без scope_id операция читает
        ровно одну область, привязанную к сессии (см. FACTS-SCOPE-ISOLATION.md).
        """
        return facts_mod.FactStore(
            self.control, session_scope=(self.task or None),
            actor=(self.agent or ""))

    def _facts_refusal(self, env, operation: str, code: str, reason: str,
                       detail: dict | None = None) -> dict:
        """Конверт отказа памяти фактов: код, причина, возможность и подсказка.

        `code` — машинный (`fact_exists`, `secret_in_text` и прочие): по тексту
        «нельзя» агент не отличает занятый ключ от секрета в значении.
        """
        env.found = False
        env.error = f"FactError: {code}: {reason}"
        env.extra["refused"] = {
            "reason": reason,
            "operation": operation,
            "feature": "memory-facts",
            "code": code,
            **(detail or {}),
        }
        return env.to_dict()

    def op_fact_store(self, subject: str = "", predicate: str = "", value: str = "",
                      namespace: str = "default", confidence: float = 1.0,
                      ttl_days: int | None = None, tags: str = "", path: str = "",
                      task: str = "", source_kind: str = "", source_ref: str = "",
                      stated_at: float = 0.0, author: str = "",
                      importance: int = 5, ttl_class: str = "",
                      reason: str = "", scope_id: str = "",
                      cross_scope: str = "") -> dict:
        """Записать факт: короткое знание с ключом, версией и сроком жизни.

        Зачем. Знание «в этой базе часть колонок генерируемые, писать нельзя»
        переоткрывается каждой сессией, а записанное дважды и по-разному — не
        различимо. Ключ `namespace+subject+predicate` занимается один раз:
        вторая запись получает отказ `fact_exists` с текущей версией, а замена
        делается отдельной операцией `fact_replace`.

        Границы: факт — знание АГЕНТА, а не факт индекса (`source: "fact"`), и в
        ответе видно, была ли сверка со значениями хранилища секретов
        (`secret_scan`): «сверки не было» — не то же, что «сверка чистая».

        Срок жизни: `ttl_class` — класс знания (identity 0, topic 90, stance
        180, tone 14, link 365, rule 0, суток; 0 — бессрочно); явный `ttl_days`
        (включая 0) переопределяет класс. В ответе `ttl_class`, `ttl_days`,
        `ttl_source` (`explicit`|`class`|`default`). Неизвестный класс — отказ
        `bad_ttl_class`. `fact_replace` без `ttl_days` срок не продлевает.

        Противоречие (`fact-supersession`): если достоверность >= 0.8, а у того
        же субъекта есть активный факт с БЛИЗКИМ предикатом и другим значением,
        без `reason` — отказ `reason_required`; с причиной факт пишется.
        """
        env = self.make_env("fact_store")
        facts_mod, refusal = self._facts_store("fact_store")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).store(
                subject=subject, predicate=predicate, value=value,
                namespace=namespace, confidence=confidence, ttl_days=ttl_days,
                ttl_class=ttl_class, reason=reason,
                tags=tags, path=path, rev_id=self.current_rev() or "",
                agent=self.agent or "", task=task,
                scope_id=scope_id, cross_scope=cross_scope,
                source_kind=source_kind, source_ref=source_ref,
                stated_at=stated_at, author=author, importance=importance,
            )
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_store", exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001 — память не должна ронять работу
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "fact"
        env.extra["note"] = (
            "факт — знание агента, а не факт индекса: он не проверен кодом и не "
            "заменяет `search`/`symbol`"
        )
        return env.to_dict()

    def op_fact_recall(self, query: str = "", namespace: str = "", tags: str = "",
                       include_expired: bool = False, limit: int = 50,
                       now: float | None = None, order_by: str = "updated",
                       min_confidence: float = 0.0,
                       as_of: str = "", include_pending: bool = False,
                       scope_id: str = "", cross_scope: str = "") -> dict:
        """Прочитать активные факты: свежие первыми, истёкшие скрыты.

        Истёкшие не удалены: они скрыты из обычного чтения и видны при
        `include_expired`. Ответ говорит, СКОЛЬКО скрыто (`expired_hidden`), —
        иначе «факт пропал» выглядело бы как «факт стёрт».

        Без новых параметров формат и порядок прежние. `order_by` —
        `updated` | `confidence` | `relevance` | `importance`; `min_confidence`
        — порог 0..1; `as_of` — что действовало на момент (временная модель).
        `relevance` ищет через FTS5 (слова и префиксы, без морфологии) и считает
        балл с весами `RECALL_WEIGHTS` (он в ответе полем `weights`).
        """
        env = self.make_env("fact_recall")
        facts_mod, refusal = self._facts_store("fact_recall")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).recall(
                query=query, namespace=namespace, tags=tags,
                include_expired=include_expired,
                include_pending=include_pending, limit=limit, now=now,
                order_by=order_by, min_confidence=min_confidence,
                as_of=(as_of or None), scope_id=scope_id,
                cross_scope=cross_scope,
            )
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_recall", exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data["facts"]
        env.found = bool(data["facts"])
        env.extra["source"] = "fact"
        env.extra["total"] = data["total"]
        env.extra["expired_hidden"] = data["expired_hidden"]
        env.extra["pending_hidden"] = data.get("pending_hidden", 0)
        env.extra["now"] = data["now"]
        for key in ("order_by", "min_confidence", "as_of", "weights"):
            if key in data:
                env.extra[key] = data[key]
        if not data["facts"]:
            env.extra["suggest"] = ["fact_store"]
        return env.to_dict()

    def op_fact_recall_many(self, scopes: str = "", query: str = "",
                            namespace: str = "", tags: str = "",
                            include_expired: bool = False,
                            include_pending: bool = False, limit: int = 50,
                            now: float | None = None,
                            order_by: str = "updated",
                            min_confidence: float = 0.0,
                            as_of: str = "", cross_scope: str = "") -> dict:
        """Прочитать несколько областей раздельными блоками без смешения.

        `scopes` — список областей через запятую. Без `cross_scope` чужая
        область — отказ `scope_violation`; с причиной доступ пишется в аудит.
        """
        env = self.make_env("fact_recall_many")
        facts_mod, refusal = self._facts_store("fact_recall_many")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).recall_many(
                scopes=scopes, query=query, namespace=namespace, tags=tags,
                include_expired=include_expired,
                include_pending=include_pending, limit=limit, now=now,
                order_by=order_by, min_confidence=min_confidence,
                as_of=(as_of or None), cross_scope=cross_scope,
            )
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_recall_many", exc.code,
                                       exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data["blocks"]
        env.found = any(block.get("facts") for block in data["blocks"])
        env.extra["source"] = "fact"
        env.extra["scopes"] = data["scopes"]
        env.extra["total"] = data["total"]
        env.extra["separate"] = True
        return env.to_dict()

    def op_fact_replace(self, fact_id: str = "", value: str = "", reason: str = "",
                        confidence: float | None = None,
                        ttl_days: int | None = None,
                        expected_version: int | None = None,
                        importance: int | None = None,
                        valid_to: str = "", scope_id: str = "",
                        cross_scope: str = "") -> dict:
        """Заменить значение факта, сохранив прежнюю версию в истории.

        `ttl_days` не передан — срок жизни НЕ пересчитывается: правка текста не
        должна молча продлевать жизнь факту, у которого срок истекает.

        `expected_version` — предусловие записи: если факт успел измениться после
        чтения, замена не применяется и отказ называет текущую версию. Это
        закрывает зазор «проверил — записал»: проверка и запись — один шаг.

        `valid_to` (ГГГГ-ММ-ДД или число эпохи) закрывает интервал нового
        значения; в истории прежней версии — `superseded_by`.
        """
        env = self.make_env("fact_replace")
        facts_mod, refusal = self._facts_store("fact_replace")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).replace(
                fact_id=fact_id, value=value, reason=reason,
                confidence=confidence, ttl_days=ttl_days,
                expected_version=expected_version, importance=importance,
                valid_to=(valid_to or None), scope_id=scope_id,
                cross_scope=cross_scope,
            )
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_replace", exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "fact"
        return env.to_dict()

    def op_fact_observe(self, fact_id: str = "", source_kind: str = "",
                        source_ref: str = "", stated_at: float = 0.0,
                        author: str = "", note: str = "",
                        expected_version: int | None = None,
                        scope_id: str = "", cross_scope: str = "") -> dict:
        """Отметить новое наблюдение факта: N += 1, версия += 1, значение то же.

        Идея memory-append-only-superseded-n: правило из одного прогона несёт
        N=1 и хранится как «одно наблюдение» — гипотеза, не закон. Наблюдение
        НЕ переписывает утверждение: прежняя версия уходит в историю со своим
        N (append-only), наблюдение пишется строкой в журнал `fact_observation`;
        `observations=N`, `strength` (`single_observation` при N=1, иначе
        `multiple_observations`) и `observation_note` приходят в recall,
        истории и экспорте. Срок жизни наблюдение не продлевает. `expected_version`
        — предусловие: факт изменился после чтения — отказ `version_conflict`.
        Смена значения наблюдением не делается — для неё `fact_replace`/`fact_supersede`.
        """
        env = self.make_env("fact_observe")
        facts_mod, refusal = self._facts_store("fact_observe")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).observe(
                fact_id=fact_id, source_kind=source_kind, source_ref=source_ref,
                stated_at=stated_at, author=author, agent=self.agent or "",
                note=note, expected_version=expected_version,
                scope_id=scope_id, cross_scope=cross_scope,
            )
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_observe", exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001 — память не должна ронять работу
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "fact"
        if data.get("strength") == "single_observation":
            env.limits.append("N=1: одно наблюдение — гипотеза, не закон")
        return env.to_dict()

    def op_fact_forget(self, fact_id: str = "", reason: str = "",
                       expected_version: int | None = None,
                       scope_id: str = "", cross_scope: str = "") -> dict:
        """Мягко удалить факт: надгробие, история и причина в журнале заметок.

        Строка `fact` остаётся с `is_deleted = 1`: полная история — единственный
        способ потом объяснить, почему факт менялся. Причина уходит записью в
        журнал заметок (`task="fact_forget"`); неудача этой записи названа полем
        `note_error` и НЕ отменяет забвение.
        """
        env = self.make_env("fact_forget")
        facts_mod, refusal = self._facts_store("fact_forget")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).forget(
                fact_id=fact_id, reason=reason, expected_version=expected_version,
                scope_id=scope_id, cross_scope=cross_scope)
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_forget", exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "fact"
        return env.to_dict()

    def op_fact_approve(self, fact_id: str = "", scope_id: str = "",
                        cross_scope: str = "") -> dict:
        """Подтвердить кандидата: review_state → active, решение в истории."""
        env = self.make_env("fact_approve")
        facts_mod, refusal = self._facts_store("fact_approve")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).approve(
                fact_id=fact_id, scope_id=scope_id, cross_scope=cross_scope)
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_approve", exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "fact"
        return env.to_dict()

    def op_fact_reject(self, fact_id: str = "", reason: str = "",
                       scope_id: str = "", cross_scope: str = "") -> dict:
        """Отклонить запись с причиной: review_state → rejected, причина в истории."""
        env = self.make_env("fact_reject")
        facts_mod, refusal = self._facts_store("fact_reject")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).reject(
                fact_id=fact_id, reason=reason,
                scope_id=scope_id, cross_scope=cross_scope)
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_reject", exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "fact"
        return env.to_dict()

    def op_fact_consolidate(self, candidates: str = "", dry_run: bool = True,
                            max_outputs: int = 3,
                            confirm_derived_depth: bool = False,
                            scope_id: str = "", cross_scope: str = "") -> dict:
        """Приём готовых выводов консолидации фактов (идея fact-consolidation).

        Модель внутри ядра не вызывается: `candidates` — JSON-список выводов
        `{subject, predicate, value, because_of: [...], confidence?, derived_depth?}`.
        Операция проверяет `because_of` (существующие активные факты той же
        области), запрет самоподтверждения, лимит (1..3), `derived_depth > 1`
        (только с `confirm_derived_depth`) и пишет результат ТОЛЬКО в `pending`;
        `dry_run=True` — лишь предложение без записи.
        """
        env = self.make_env("fact_consolidate")
        facts_mod, refusal = self._facts_store("fact_consolidate")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).consolidate(
                candidates=candidates, dry_run=dry_run, max_outputs=max_outputs,
                confirm_derived_depth=confirm_derived_depth, scope_id=scope_id,
                cross_scope=cross_scope)
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_consolidate", exc.code,
                                       exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "fact"
        env.extra["dry_run"] = bool(data.get("dry_run"))
        env.extra["created"] = list(data.get("created") or [])
        return env.to_dict()

    def op_fact_history(self, fact_id: str = "", scope_id: str = "",
                        cross_scope: str = "") -> dict:
        """История факта: чем он был, когда и почему перестал быть правдой.

        Здесь только прежние версии; активная названа полем `active_version`,
        чтобы «история пуста» не путалось с «факта нет вообще» (второе — отказ
        `fact_not_found`). Область — как у recall; чужая без cross_scope —
        `scope_violation`.
        """
        env = self.make_env("fact_history")
        facts_mod, refusal = self._facts_store("fact_history")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).history(
                fact_id=fact_id, scope_id=scope_id, cross_scope=cross_scope)
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_history", exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data["versions"]
        env.found = bool(data["versions"])
        env.extra["source"] = "fact"
        env.extra["active_version"] = data["active_version"]
        env.extra["deleted"] = data["deleted"]
        # N и ревизия переживают историю: счётчик наблюдений активной версии и
        # число строк append-only журнала — рядом с версиями, а не внутри них.
        for key in ("observations", "strength", "observation_note", "observation_rows"):
            if key in data:
                env.extra[key] = data[key]
        return env.to_dict()

    def op_fact_neighbors(self, fact_id: str = "", depth: int = 1,
                          include_pending: bool = False,
                          scope_id: str = "", cross_scope: str = "") -> dict:
        """Соседи факта по рёбрам about/supersedes в пределах области.

        Глубина ограничена 1..3. Удалённые/rejected/pending (без
        include_pending) узлы не отдаются; рёбра через границу области
        запрещены. Возможность pro (memory-facts).
        """
        env = self.make_env("fact_neighbors")
        facts_mod, refusal = self._facts_store("fact_neighbors")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).neighbors(
                fact_id=fact_id, depth=depth, include_pending=include_pending,
                scope_id=scope_id, cross_scope=cross_scope)
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_neighbors", exc.code,
                                       exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = {"nodes": data["nodes"], "edges": data["edges"]}
        env.found = bool(data["nodes"])
        env.extra["source"] = "fact"
        env.extra["root"] = data["root"]
        env.extra["scope_id"] = data["scope_id"]
        env.extra["depth"] = data["depth"]
        env.extra["max_depth"] = data["max_depth"]
        env.extra["total_nodes"] = data["total_nodes"]
        env.extra["total_edges"] = data["total_edges"]
        env.extra["hidden"] = data["hidden"]
        return env.to_dict()

    def op_source_add(self, kind: str = "", locator: str = "",
                      consent_ref: str = "", scope_id: str = "",
                      cross_scope: str = "") -> dict:
        """Зарегистрировать внешний источник (file|mbox|imap|chat-export)."""
        env = self.make_env("source_add")
        facts_mod, refusal = self._facts_store("source_add")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).source_add(
                kind=kind, locator=locator, consent_ref=consent_ref,
                scope_id=scope_id, cross_scope=cross_scope)
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "source_add", exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"импорт источников недоступен: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "fact"
        return env.to_dict()

    def op_source_import(self, source_id: str = "", limit: int = 0,
                         scope_id: str = "", cross_scope: str = "") -> dict:
        """Импортировать источник в pending-кандидаты (без полного текста в факт)."""
        env = self.make_env("source_import")
        facts_mod, refusal = self._facts_store("source_import")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).source_import(
                source_id=source_id, limit=limit, scope_id=scope_id,
                cross_scope=cross_scope)
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "source_import", exc.code, exc.message,
                                       exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"импорт источников недоступен: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = bool(data.get("imported"))
        env.extra["source"] = "fact"
        env.extra["imported"] = data.get("imported", 0)
        env.extra["duplicates"] = data.get("duplicates", 0)
        env.extra["skipped"] = data.get("skipped", 0)
        return env.to_dict()

    def op_source_status(self, source_id: str = "", scope_id: str = "",
                         cross_scope: str = "") -> dict:
        """Состояние источника импорта или список источников области."""
        env = self.make_env("source_status")
        facts_mod, refusal = self._facts_store("source_status")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).source_status(
                source_id=source_id, scope_id=scope_id, cross_scope=cross_scope)
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "source_status", exc.code, exc.message,
                                       exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"импорт источников недоступен: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "fact"
        return env.to_dict()

    # ---------------- каталог навыков (возможность skills-catalog, уровень pro) ----------------
    #
    # Почему операция, а не дерево файлов. Тело навыка проекта — около 58 КБ
    # вместе со справками; клиент без доступа к файловой системе не мог
    # прочитать навык вовсе. Каталог отдаёт цену до чтения, тело и справку —
    # по требованию. Механика — `skills_catalog.py`.

    def _skills_catalog_root(self):
        """Корень навыков корпуса: `<root>/docs/skills`.

        Один способ, без второго: у каждого корпуса свои навыки рядом с
        документами. Нет каталога — каталог навыков честно пуст (`total: 0`), а
        не отвечает ошибкой на вопрос «что есть».
        """
        return self.cfg.root / "docs" / "skills"

    def _skills_refusal(self, env, operation: str, code: str, reason: str,
                        detail: dict | None = None) -> dict:
        """Конверт отказа каталога навыков: код, причина, возможность."""
        env.found = False
        env.error = f"SkillCatalogError: {code}: {reason}"
        env.extra["refused"] = {
            "reason": reason,
            "operation": operation,
            "feature": "skills-catalog",
            "code": code,
            **(detail or {}),
        }
        return env.to_dict()

    def op_skill_catalog(self) -> dict:
        """Что есть: имена навыков, описания, размеры и остаток бюджета.

        Цена названа до чтения: `body_bytes` у каждого навыка и `budget_left` в
        ответе. Агент выбирает, читать ли тело или сразу справку, а не узнаёт
        стоимость после того, как уже потратил контекст.
        """
        env = self.make_env("skill_catalog")
        skills_mod, refusal = self._feature_module(
            "skill_catalog", "skills_catalog", "skills-catalog")
        if skills_mod is None:
            return refusal
        try:
            data = skills_mod.SkillCatalog(self._skills_catalog_root()).catalog()
        except Exception as exc:  # noqa: BLE001 — каталог не должен ронять работу
            env.found = False
            env.error = f"каталог навыков недоступен: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data["skills"]
        env.found = bool(data["skills"])
        env.extra["source"] = "skills"
        env.extra["total"] = data["total"]
        env.extra["budget_total"] = data["budget_total"]
        env.extra["budget_used"] = data["budget_used"]
        env.extra["budget_left"] = data["budget_left"]
        env.extra["note"] = data["note"]
        return env.to_dict()

    def op_skill_load(self, name: str = "", offset: int = 0,
                      limit: int = 0) -> dict:
        """Тело навыка постранично, с `sha256` и `next_offset`.

        `limit=0` — всё тело. Постраничность не украшение: «прочитать целиком»
        — это и есть то, что дорого; `next_offset=0` значит «продолжения нет».
        """
        env = self.make_env("skill_load")
        skills_mod, refusal = self._feature_module(
            "skill_load", "skills_catalog", "skills-catalog")
        if skills_mod is None:
            return refusal
        try:
            data = skills_mod.SkillCatalog(self._skills_catalog_root()).load(
                name, offset=offset, limit=limit)
        except skills_mod.SkillCatalogError as exc:
            return self._skills_refusal(env, "skill_load", exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"каталог навыков недоступен: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "skills"
        return env.to_dict()

    def op_skill_reference(self, name: str = "", file: str = "") -> dict:
        """Файл справки навыка: только `<имя>.md` внутри `reference/`.

        Именно ради этого операция и нужна: справка — половина тела навыка, и
        читать её целиком ради одного раздела не надо.
        """
        env = self.make_env("skill_reference")
        skills_mod, refusal = self._feature_module(
            "skill_reference", "skills_catalog", "skills-catalog")
        if skills_mod is None:
            return refusal
        try:
            data = skills_mod.SkillCatalog(self._skills_catalog_root()).read_reference(
                name, file)
        except skills_mod.SkillCatalogError as exc:
            return self._skills_refusal(env, "skill_reference", exc.code,
                                        exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"каталог навыков недоступен: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "skills"
        return env.to_dict()

    def op_excludes(self, action: str = "show", dirs: str = "",
                    force: bool = False) -> dict:
        """P2-4. Профиль «шумных» каталогов: что исключается и чего это стоит.

        Действия: `show`/`impact` показывают набор и цену включения, `apply`
        заменяет набор имён, `add`/`remove` правят его по одному имени (так
        агент исключает `.tmp`, не выясняя сперва состав списка), `disable`
        выключает профиль.

        Зачем операция, а не только настройка. Включение профиля меняет СОСТАВ
        корпуса, поэтому «просто не считать temp» — обещание, которое надо
        проверять. Замер 28.10.2026 по 40 корпусам (tools/measure_noisy_dirs.py):
        в каталогах `tmp` лежит 1215 файлов КОДА, в `bin` — 56 из 56. Поэтому
        действие `apply` сначала считает эффект и ОТКАЗЫВАЕТ, если выпадают
        файлы кода, называя их; `force=true` — осознанное решение владельца, и
        оно видно в ответе полем `forced`.

        Границы: правится только секция `index` конфига корпуса (через
        settings.write_project_settings — с резервной копией); базовый список
        `DEFAULT_EXCLUDES` не меняется; `.ragraf` добавить нельзя.
        """

        env = self.make_env("excludes")
        return _excludes_apply(env, self.cfg, action=action, dirs=dirs,
                               force=force)

    def op_gate(self, payload: dict | str | None = None, mode: str | None = None) -> dict:
        """P3-1 (§3.2). Решение гейта по вызову инструмента: allow / ask / deny.

        Гейт ставится хуком DSH `PreToolUse` и получает `tool_name`, `tool_input`,
        `cwd`, `session_id`. Операция отвечает тем же решением, что и хук, и
        записывает его в состояние гейта — иначе «проверка гейта» разошлась бы с
        тем, что гейт делает на самом деле.

        Границы: гейт не переписывает команду (протокол хуков не применяет
        `updatedInput`), не читает историю переписки и не переиндексирует корпус —
        только дешёвая проверка свежести.
        """
        from . import gate as gate_mod

        env = self.make_env("gate")
        data = payload
        if isinstance(data, str):
            try:
                data = _json.loads(data)
            except Exception as exc:  # noqa: BLE001
                env.found = False
                env.error = f"payload не разобран как JSON: {type(exc).__name__}"
                return env.to_dict()
        if not isinstance(data, dict) or not data:
            env.found = False
            env.error = (
                "нужен payload вызова: {\"tool_name\": ..., \"tool_input\": ..., "
                "\"cwd\": ..., \"session_id\": ...}"
            )
            return env.to_dict()
        try:
            decision = gate_mod.handle_payload(data, mode=mode)
        except Exception as exc:  # noqa: BLE001 — гейт не имеет права падать
            env.found = False
            env.error = f"гейт не смог решить: {type(exc).__name__}: {exc}"
            return env.to_dict()
        state = gate_mod.state().summary(limit=5)
        env.result = {
            **decision.to_dict(),
            "hook": {
                "event": "PreToolUse",
                "stdout": decision.hook_response()[0],
                "exit_code": decision.hook_response()[1],
                "stderr": decision.stderr(),
            },
            "counters": state["counters"],
            "note": (
                "решение гейта записано в состояние; `deny` мост хуков применяет "
                "кодом возврата 2 (причина — в stderr), `ask` — формой "
                "hookSpecificOutput.permissionDecision"
            ),
        }
        env.found = True
        env.extra["verdict"] = decision.verdict
        return env.to_dict()

    def op_task_set(self, name: str | None = None, *, clear: bool = False) -> dict:
        """P3-3. Назвать текущую задачу (`RAGRAF_TASK` без клиента).

        Зачем операция, если есть переменная окружения. Метка `RAGRAF_TASK`
        задаётся при СТАРТЕ процесса, а клиент запускает MCP-сервер один раз на
        сеанс: назвать задачу в его окружении по ходу нельзя. Поэтому метку
        задаёт сам агент — одним вызовом, а состояние общее для процессов
        (его читают и MCP-сервер, и CLI, и хук), поэтому одна названная задача
        собирает все обращения к индексу, каким бы путём они ни шли.

        Пустое имя (или `clear=true`) снимает метку: обращения пойдут без задачи,
        а не под чужой.
        """
        from . import gate as gate_mod

        env = self.make_env("task_set")
        state_obj = gate_mod.state()
        previous = state_obj.current_task(str(self.cfg.root))
        wanted = "" if clear else str(name or "").strip()
        if not wanted:
            record = state_obj.set_current_task("", root=str(self.cfg.root))
            # Метка снимается ТОЛЬКО у этого корня; живой фасад и журнал
            # перестают её применять сразу.
            self.task = None
            self.task_source = ""
            if self.telemetry is not None:
                self.telemetry.set_task("")
            env.result = {
                "task": "",
                "applied": "",
                "previous": previous,
                "cleared": bool(previous),
                "root": record["root"],
                "label_source": "",
                "state_file": str(gate_mod.state_path()),
            }
            env.found = True
            env.extra["note"] = (
                "метка задачи снята (только для этого корня): обращения к индексу "
                "пойдут без задачи (в отчёте это видно как 0 по любой метке)"
            )
            return env.to_dict()
        record = state_obj.set_current_task(wanted, root=str(self.cfg.root),
                                           session_id=self.task or "")
        self.task = record["name"]
        self.task_source = "named"
        if self.telemetry is not None:
            self.telemetry.set_task(record["name"])
        env.result = {
            "task": record["name"],
            "applied": record["name"],
            "previous": previous,
            "changed": previous != record["name"],
            "root": record["root"],
            "label_source": "named",
            "ttl_seconds": int(gate_mod.TASK_TTL_SEC),
            "state_file": str(gate_mod.state_path()),
            "env_var": "RAGRAF_TASK",
        }
        env.found = True
        env.extra["note"] = (
            "метка применена к этому корню и живёт "
            f"{int(gate_mod.TASK_TTL_SEC)} с; её читают и CLI-процессы этого "
            "корня, и MCP-сервер; метки других корней не затираются; метка "
            "сеанса уступает названной, а переменная окружения RAGRAF_TASK — ей"
        )
        return env.to_dict()

    def op_task_stats(self, task: str | None = None, fmt: str = "markdown",                      limit: int = 10) -> dict:
        """P3-2 (§3.4). Строка отчёта по задаче: чем подтверждена работа.

        Отчёт собирается из трёх независимых источников и называет их прямо:
        журнал обращений (телеметрия), состояние гейта (решения по вызовам
        инструментов) и заметки. Если по задаче обращений не было, отчёт говорит
        об этом числом `0`, а не молчанием: «ноль обращений» — это находка, а не
        отсутствие данных.
        """
        from . import gate as gate_mod
        from .notes import NotesStore

        env = self.make_env("task_stats")
        resolved = (task or self.task or "").strip()
        label_source = ("argument" if task else self.task_source) if resolved else ""
        summary = self.usage_summary(task=resolved or None)
        if summary.get("error"):
            env.found = False
            env.error = str(summary["error"])
            return env.to_dict()
        figures = {
            "task": resolved,
            "task_source": label_source,
            "calls": int(summary.get("calls_total") or 0),
            "calls_with_facts": int(summary.get("calls_with_facts") or 0),
            "facts": int(summary.get("facts_total") or 0),
            "hit_rate": summary.get("hit_rate"),
            "saved_calls": int(summary.get("saved_calls") or 0),
            "stale_served": int(summary.get("stale_served") or 0),
            "misses": int(summary.get("misses") or 0),
            "avg_ms": summary.get("avg_ms"),
            "by_op": summary.get("by_op") or {},
            "by_task": summary.get("by_task") or {},
        }
        gate = gate_mod.state().summary(limit=500)
        # При пустой метке чужие решения НЕ подмешиваются: `not resolved or …`
        # раньше превращал отчёт без метки в сводку по всему состоянию гейта
        # (замер A/B 23.12.2026: 63 решения тестовых сессий в отчёте задачи).
        # Тестовые сессии (test-*, ragraf-preflight, t-N, RAGRAF_GATE_TEST) и
        # решения другого корня отсеиваются: у них своё пространство имён.
        _own_root = gate_mod._path_key(str(self.cfg.root))

        def _decision_belongs(d: dict) -> bool:
            if d.get("test") or gate_mod.is_test_session(str(d.get("session_id") or "")):
                return False
            if d.get("task") != resolved:
                return False
            droot = str(d.get("root") or "")
            if droot and _own_root and gate_mod._path_key(droot) != _own_root:
                return False
            return True

        recent_all = ([d for d in gate["recent"] if _decision_belongs(d)]
                      if resolved else [])
        recent = recent_all[:max(1, min(50, int(limit or 10)))]
        gate_figures = {
            "counters": gate["counters"],
            "counters_test": gate.get("counters_test") or {},
            "decisions_for_task": len(recent_all),
            "ask": sum(1 for d in recent_all if d.get("verdict") == "ask"),
            "deny": sum(1 for d in recent_all if d.get("verdict") == "deny"),
            "sessions": gate["sessions"],
            "sessions_test": int(gate.get("sessions_test") or 0),
            "write_failures": gate["write_failures"],
        }
        try:
            notes_total = NotesStore(self.control).count(task=resolved or None)
        except Exception:  # noqa: BLE001
            notes_total = 0
        figures["notes"] = notes_total
        figures["gate"] = gate_figures

        lines = [f"# Отчёт по задаче: {resolved or '(метка не задана)'}", ""]
        if resolved:
            origin = {
                "named": "названа `task_set` для этого корня",
                "session": "активный сеанс гейта",
                "explicit": "аргумент/переменная RAGRAF_TASK",
                "argument": "аргумент --task",
            }.get(label_source, label_source or "—")
            lines.append(f"* метка задачи: `{resolved}` (источник: {origin})")
        else:
            lines.append("* метка задачи не задана: решения гейта чужих корней и "
                         "задач в отчёт НЕ подмешиваются (решений по задаче 0)")
        lines.append(f"* индекс: ревизия `{self.current_rev() or '—'}`, "
                     f"режим `{self.capability()}`")
        lines.append(f"* обращений к индексу: **{figures['calls']}**, "
                     f"с фактами {figures['calls_with_facts']}, "
                     f"фактов {figures['facts']}")
        # W8: источник и СМЫСЛ числа называются рядом с числом. Замер 30.11.2026:
        # сводка показывала долю попаданий 0,83 там, где из пяти содержательных
        # вопросов был принят один факт (20 %). Это не ошибка арифметики, а
        # разные предметы: «ответ не пуст» и «факт принят».
        lines.append(
            "* доля вызовов с непустым ответом: "
            f"**{figures['hit_rate'] if figures['hit_rate'] is not None else '—'}** "
            "(журнал вызовов; это НЕ доля принятых фактов), "
            f"фактов на вызов: {summary.get('facts_per_call', '—')}")
        if summary.get("journal_preexisting") is False:
            lines.append("* журнал вызовов не создан: числа выше — нули, "
                         "а не «индексом не пользовались»")
        lines.append(f"* заменено чтения файлов: **{figures['saved_calls']}**, "
                     f"ответов по устаревшей ревизии: {figures['stale_served']}, "
                     f"среднее время вызова: "
                     f"{figures['avg_ms'] if figures['avg_ms'] is not None else '—'} мс")
        lines.append(f"* заметок по задаче: {notes_total}")
        lines.append("")
        lines.append("## Гейт использования индекса")
        lines.append(f"* решений по задаче: {gate_figures['decisions_for_task']} "
                     f"(запрос подтверждения {gate_figures['ask']}, "
                     f"отказов {gate_figures['deny']})")
        lines.append(f"* всего решений (рабочие сессии): "
                     f"{gate_figures['counters'].get('total', 0)} "
                     f"(allow {gate_figures['counters'].get('allow', 0)}, "
                     f"ask {gate_figures['counters'].get('ask', 0)}, "
                     f"deny {gate_figures['counters'].get('deny', 0)})")
        lines.append(f"* тестовые сессии — отдельно: {gate_figures['sessions_test']} "
                     f"(решений {gate_figures['counters_test'].get('total', 0)}); "
                     "в решения задачи и счётчики выше НЕ входят")
        if recent:
            lines.append("")
            for d in recent[:5]:
                when = time.strftime("%H:%M:%S", time.localtime(float(d.get("ts") or 0)))
                lines.append(f"* {when} `{d.get('tool')}` → **{d.get('verdict')}** "
                             f"({d.get('rule')}): {str(d.get('reason') or '')[:120]}")
        if not figures["calls"]:
            lines.append("")
            lines.append("> Обращений к индексу по этой задаче НЕ БЫЛО: факты, если "
                         "они использовались, взяты чтением файлов.")
        markdown = "\n".join(lines) + "\n"

        env.result = {
            "task": resolved,
            "task_source": label_source,
            "markdown": markdown,
            "figures": figures,
            "report": markdown if str(fmt).lower() == "markdown" else figures,
        }
        env.found = True
        env.extra["note"] = (
            "отчёт собран по журналу обращений, состоянию гейта и заметкам; "
            "числа проверяемы: `usage --task <метка>`"
        )
        return env.to_dict()

    def _group_hits(self, hit_paths: dict[str, int], kn, entrypoints: dict,
                    rev: str, all_files: dict | None = None) -> tuple[list[dict], list[str]]:
        """Сгруппировать файлы с совпадениями по семействам и назвать их роль.

        Роль определяется ДВУМЯ независимыми признаками, и оба попадают в
        ответ: входящие ссылки кода (include/require и пути, упомянутые
        строкой — их собирает индексатор) и признак точки входа (роут,
        суперглобальные переменные, CLI). Ссылки и отвечают на вопрос «какой
        из копий рабочий»: в шаблоне BWO стоит
        `var BWO_FILES_ENDPOINT = "/php/Wizard/Files7.php"`.

        Семейство бывает ШИРЕ найденных файлов: `Files7.php` подключён из
        `templates/Files.html`, но искомой строки в нём может не быть. Поэтому
        после разбора найденных файлов ссылки спрашиваются ещё раз — по
        остальным членам тех же семейств: без этого ответ называл бы
        «активным» не самый подключённый файл, а самый подключённый из
        совпавших.
        """
        by_family: dict[str, list[str]] = {}
        for path in hit_paths:
            by_family.setdefault(analysis.family_key(path), []).append(path)

        # Члены тех же семейств, которых нет среди найденных.
        extra_refs: dict[str, list] = {}
        if all_files:
            extra: set[str] = set()
            for path in all_files:
                if path in hit_paths:
                    continue
                if analysis.family_key(path) in by_family:
                    extra.add(path)
            extra = set(sorted(extra)[:80])
            if extra:
                extra_refs = analysis.graph_refs(
                    self.graph, rev, kn.files, targets=extra
                )[0]

        # Роли определяются по ГРАФУ и точкам входа. Текстовые ссылки
        # (`BWO_FILES_ENDPOINT = "/php/Wizard/Files7.php"`) попадают в граф на
        # этапе индексации (`file_ref_edges`), поэтому отдельный поиск по
        # тексту здесь не нужен: измерено на BWO — он стоит 0,5 с на файл и
        # уводил ответ за две секунды, которые требует приёмка. У операции
        # `duplicates` такой поиск остаётся: там он делается для одного
        # главного файла группы, а не для всех найденных.
        out: list[dict] = []
        for key, members in sorted(by_family.items()):
            members = sorted(members)
            graph_refs = {p: kn.incoming(p) for p in members}
            details = []
            for path in members:
                code_refs = graph_refs[path]
                text_refs: list = []
                # Роль отвечает на РАЗНЫЕ вопросы, и смешивать их нельзя:
                #   * на файл ссылаются из кода или разметки — это и есть
                #     «рабочий файл», только он и считается главным;
                #   * файл обслуживает запрос напрямую (`$_GET`), но на него
                #     никто не ссылается — он не копия, но и не подтверждён
                #     как рабочий.
                # Порядок проверок именно такой: у копий `Files*.php` признак
                # «читает $_GET» есть у ВСЕХ восьми, и ранжирование по нему
                # выбирало главным первый по алфавиту, а не подключённый.
                if code_refs:
                    role = "active"
                elif path in entrypoints:
                    role = "entrypoint"
                else:
                    role = "copy"
                evidence = [
                    {"path": r.path, "line": r.line, "kind": r.kind, "text": r.text}
                    for r in (list(code_refs) + list(text_refs))[:5]
                ]
                details.append({
                    "path": path,
                    "role": role,
                    "hits": hit_paths.get(path, 0),
                    "incoming_code_refs": len(code_refs),
                    "referenced_in_text": [
                        {"path": r.path, "line": r.line, "text": r.text}
                        for r in text_refs[:5]
                    ],
                    "evidence": evidence,
                    "lang": kn.files.get(path).lang if path in kn.files else "",
                })
            ranking = {"active": 0, "entrypoint": 1, "copy": 2}
            # Порядок внутри роли: больше подтверждённых ссылок → больше
            # совпадений поиска → путь. Число ссылок важнее числа совпадений:
            # на BWO `Files7.php` подключён из семи шаблонов (в том числе
            # `templates/Files.html`), а `Files.php` — из пяти; решать по
            # количеству найденных строк значило бы выбирать главного файла
            # по тому, сколько раз строка попала в его окна.
            details.sort(key=lambda d: (ranking.get(d["role"], 3),
                                        -d["incoming_code_refs"], -d["hits"], d["path"]))
            active = details[0]["path"] if details else ""
            copies = [d["path"] for d in details if d["role"] == "copy"]
            also_referenced = [d["path"] for d in details[1:] if d["role"] == "active"]
            # Подключённые копии ВНЕ найденных совпадений: они не хиты, но
            # именно они отвечают на вопрос «какой файл семейства рабочий».
            outside = [
                {
                    "path": p,
                    "incoming_code_refs": len(items),
                    "evidence": [
                        {"path": r.path, "line": r.line, "kind": r.kind, "text": r.text}
                        for r in items[:3]
                    ],
                }
                for p, items in sorted(extra_refs.items())
                if analysis.family_key(p) == key
            ]
            item = {
                "family": key,
                "members": details,
                "active": active,
                "copies": copies,
                "also_referenced": also_referenced,
                "referenced_outside_hits": outside,
            }
            if len(members) == 1:
                item["note"] = "одно вхождение семейства: копий рядом нет"
            elif details[0]["role"] == "active":
                first = details[0]
                why = first["evidence"][0] if first["evidence"] else None
                note = f"активен {active}" + (
                    f": ссылка {why['path']}:{why['line']}" if why else ""
                )
                if also_referenced:
                    note += f"; подключены также: {', '.join(also_referenced)}"
                if copies:
                    note += f"; не подключены: {', '.join(copies)}"
                item["note"] = note
            else:
                item["note"] = (
                    "ни на один файл семейства нет ссылок: активного нет, "
                    "все — кандидаты на проверку вручную"
                )
                item["copies"] = []
            if outside:
                best = outside[0]
                item["note"] += (
                    f". Семейство шире найденного: на {best['path']} ссылаются"
                    + (f" из {best['evidence'][0]['path']}:{best['evidence'][0]['line']}"
                       if best.get("evidence") else "")
                )
            out.append(item)
        notes: list[str] = []
        if not any(kn.incoming(p) for p in hit_paths):
            # Ни одна ссылка не подтверждена графом — это надо назвать прямо,
            # а не выдавать «копия» за доказанный факт. Ссылки строкой
            # попадают в граф при индексации; если индекс построен прежней
            # версией, их там нет, и поможет переиндексация.
            notes.append(
                "подтверждённых ссылок в графе нет ни на один найденный файл: "
                "если код ссылается на них строкой, индекс построен до появления "
                "разбора таких ссылок — поможет переиндексация"
            )
        out.sort(key=lambda g: (0 if g["active"] and g["copies"] else 1, -sum(m["hits"] for m in g["members"]), g["family"]))
        return out, notes

    # ------------------------------------------------------------------
    # Документный слой (этап «документы», фаза A)
    #
    # Четыре операции названы `doc_*` намеренно: у чанка документа адрес
    # устроен НЕ строкой файла (`path:sheet=Данные!A1:C20`, `path#/items/0`),
    # поэтому «нашлось в search» и «адрес открывается» — разные утверждения, и
    # проверить второе можно только отдельной операцией.
    # ------------------------------------------------------------------

    def _doc_conn(self):
        """Соединение документных таблиц или None, если слой не построен."""
        try:
            row = self.lexvec.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='document'"
            ).fetchone()
        except Exception:  # noqa: BLE001 — отсутствие слоя не должно ронять операцию
            return None
        return self.lexvec.conn if row else None

    def _doc_not_built(self, env: Envelope) -> dict:
        env.found = False
        env.error = (
            "документный слой не построен в активной ревизии: таблицы `document` "
            "нет. Причина названа, а не скрыта: ревизия собрана сборкой без "
            "документного слоя либо старше его. Выполните reindex."
        )
        return env.to_dict()

    def _docgraph_layer(self, env: Envelope):
        """Соединение слоя документного графа либо готовый конверт отказа.

        Три состояния названы раздельно: индекса нет, таблиц слоя нет, таблицы
        есть и пусты. Это не педантизм: «слой не собран» требует прохода, «слой
        пуст» — проверки настройки LLM, и один текст на оба случая увёл бы не
        туда.
        """
        rev = self.current_rev()
        if not rev:
            return None, self._no_index(env)
        if self._doc_conn() is None:
            env.found = False
            env.error = ("слой документного графа не построен в этой ревизии: таблиц "
                         "`entity`/`entity_mention` нет. Выполните `docgraph build` "
                         "или `index --doc-graph`")
            return None, env.to_dict()
        from . import docgraph_ops

        state = docgraph_ops.layer_state(self.lexvec.conn, rev)
        if not state.get("built"):
            env.found = False
            env.error = str(state.get("reason") or "слой документного графа пуст")
            env.extra["layer"] = state
            return None, env.to_dict()
        env.extra["layer"] = state
        return self.lexvec.conn, None

    def op_entity_neighbors(self, entity: str, depth: int = 1, kind: str = "entity",
                            limit: int = 50, asof: str | None = None) -> dict:
        """Соседи сущности по документному графу: каждый с адресом цитаты.

        Возможность объявлена изданием Pro (`doc-graph`), поэтому на Community
        вызов получает отказ слоя изданий с названием нужного издания — ДО
        чтения слоя. Проверку делает общая обёртка фасада: она одна на все
        операции, и забыть её в новой операции невозможно.
        """
        env = self.make_env("entity_neighbors")
        conn, refusal = self._docgraph_layer(env)
        if refusal is not None:
            return refusal
        from . import docgraph_ops, provenance

        rev = str(self.current_rev())
        day, problem = provenance.parse_date(asof) if asof else ("", "")
        if asof and not day:
            env.found = False
            env.error = problem or f"дата не разобрана: {asof!r}"
            env.extra["suggest"] = ["doc_asof", "doc_search"]
            return env.to_dict()
        data = docgraph_ops.entity_neighbors(conn, rev, entity, depth=depth,
                                            kind=kind, limit=limit)
        if day:
            versions = provenance.path_index(conn, rev)
            kept, dropped = [], 0
            for item in data.get("neighbors") or []:
                citations = [cite for cite in item.get("citations") or []
                             if provenance.keep(cite, versions.get(str(cite.get("path") or "")),
                                                asof=day)]
                if not citations:
                    dropped += 1
                    continue
                item["citations"] = citations
                item["validity"] = "current"
                kept.append(item)
            data["neighbors"] = kept
            data["filtered_by_asof"] = dropped
        env.result = data
        env.found = bool(data.get("neighbors"))
        if not env.found:
            env.limits.append(str(data.get("reason") or "соседей не найдено"))
        env.extra["limits_declared"] = {
            "depth": [1, docgraph_ops.MAX_DEPTH],
            "limit": [1, docgraph_ops.MAX_LIMIT],
            "citations_per_fact": docgraph_ops.MAX_CITATIONS,
        }
        return env.to_dict()

    def op_doc_relations(self, doc: str | None = None, entity: str | None = None,
                         limit: int = 50, asof: str | None = None) -> dict:
        """Связи документов через общие сущности: адреса с обеих сторон.

        Нужен ровно один вход (`doc` или `entity`). Оба сразу — ошибка вызова, а
        не «взяли первый»: у двух входов разный смысл ответа.
        """
        env = self.make_env("doc_relations")
        conn, refusal = self._docgraph_layer(env)
        if refusal is not None:
            return refusal
        from . import docgraph_ops, provenance

        rev = str(self.current_rev())
        day, problem = provenance.parse_date(asof) if asof else ("", "")
        if asof and not day:
            env.found = False
            env.error = problem or f"дата не разобрана: {asof!r}"
            env.extra["suggest"] = ["doc_asof", "doc_search"]
            return env.to_dict()
        data = docgraph_ops.doc_relations(conn, rev, doc=doc, entity=entity,
                                         limit=limit)
        if day:
            versions = provenance.path_index(conn, rev)
            kept, dropped = [], 0
            for pair in data.get("pairs") or []:
                first = versions.get(str(pair.get("from") or ""))
                second = versions.get(str(pair.get("to") or ""))
                if not (provenance.keep(pair, first, asof=day)
                        and provenance.keep(pair, second, asof=day)):
                    dropped += 1
                    continue
                pair["validity"] = {"from": provenance.state_of(first, day),
                                   "to": provenance.state_of(second, day)}
                kept.append(pair)
            data["pairs"] = kept
            data["filtered_by_asof"] = dropped
        env.result = data
        env.found = bool(data.get("pairs"))
        if not env.found:
            env.limits.append(str(data.get("reason") or "связей не найдено"))
        env.extra["limits_declared"] = {
            "limit": [1, docgraph_ops.MAX_LIMIT],
            "citations_per_fact": docgraph_ops.MAX_CITATIONS,
        }
        return env.to_dict()

    def op_themes(self, scope: str | None = None, limit: int = 20) -> dict:
        """Темы документного графа: участники, адреса и сводка, если она есть.

        Тема — группа сущностей, встречающихся вместе чаще случайного
        (`themes.build`). Кластеры детерминированы: тот же слой даёт те же
        `theme_id` на любой машине, поэтому темы сравнимы между ревизиями.

        Сводка — единственная платная часть: без модели её нет, и это названо
        полем `summary=null` и причиной в `degraded`, а не пустой строкой.
        Тему без адресов не выдаём: у каждого участника есть `citations`.
        """
        env = self.make_env("themes")
        conn, refusal = self._docgraph_layer(env)
        if refusal is not None:
            return refusal
        from . import themes as themes_mod

        rev = str(self.current_rev())
        data = themes_mod.read(conn, rev, scope=scope, limit=limit)
        env.result = data
        env.found = bool(data.get("themes"))
        if not env.found:
            code = (themes_mod.DEGRADE_NO_THEMES if not data.get("themes_total")
                    else themes_mod.DEGRADE_NO_COOCCURRENCE)
            reason = str(data.get("reason") or "тем нет")
            text = themes_mod.describe_degraded(code, reason)
            env.extra["degraded"] = {"code": code, "reason": reason, "text": text}
            env.limits.append(text)
        env.extra["limits_declared"] = {
            "limit": [1, themes_mod.MAX_THEMES],
            "citations_per_fact": themes_mod.MAX_CITATIONS,
            "min_weight": themes_mod.MIN_WEIGHT_DEFAULT,
            "max_size": themes_mod.MAX_SIZE,
        }
        return env.to_dict()

    def op_global_overview(self, limit: int = 20) -> dict:
        """Карта документного графа: сколько чего и какие темы главные.

        Отвечает не «что найдено», а «что вообще есть»: документы, сущности,
        связи, темы, сводки и топ-темы с адресами. Каждая тема приходит с
        цитатами, поэтому карту можно проверить, а не принять на веру.
        """
        env = self.make_env("global_overview")
        conn, refusal = self._docgraph_layer(env)
        if refusal is not None:
            return refusal
        from . import themes as themes_mod

        rev = str(self.current_rev())
        data = themes_mod.overview(conn, rev, limit=limit)
        env.result = data
        env.found = bool((data.get("counts") or {}).get("entities"))
        code = str(data.get("degraded") or "")
        if code:
            reason = str(data.get("reason") or "")
            text = themes_mod.describe_degraded(code, reason)
            env.extra["degraded"] = {"code": code, "reason": reason, "text": text}
            env.limits.append(text)
        env.extra["limits_declared"] = {"limit": [1, themes_mod.MAX_THEMES],
                                        "citations_per_theme": themes_mod.MAX_CITATIONS}
        return env.to_dict()

    def op_doc_ocr(self, path: str = "") -> dict:
        """Состояние возможности OCR и решение по конкретному файлу.

        Возможность объявлена изданием Pro (`doc-ocr`), поэтому на Community вызов
        получает отказ слоя изданий с причиной — ДО того, как проверится движок.
        Так «не положено» и «движка нет» остаются разными ответами.

        Почему операция одна, а не две (`doc_ocr` + `doc_ocr_status`): правилу
        честности слоя изданий достаточно одной операции, а второй вызов не даёт
        нового факта — состояние возможности и есть её статус.
        """
        env = self.make_env("doc_ocr")
        from .docread import ocr as ocr_reader

        state = ocr_reader.state()
        env.found = True
        env.result = {
            "enabled": state["enabled"],
            "state": state["status"],
            "reason": state["reason"],
            "engine": state["engine"] or None,
            "edition": self.edition_state().effective,
        }
        if path:
            env.result["path"] = path
            env.result["image"] = ocr_reader.supported(path)
            env.result["decision"] = (
                state["reason"] if state["status"] != "ready"
                else "изображение будет распознано локальным движком"
            )
        return env.to_dict()

    def op_doc_crop(self, locator: str = "", quote: str = "",
                    dpi: int = 110, inline: bool = False) -> dict:
        """Кроп визуального доказательства документа по адресу документного слоя.

        Ссылка `file:line` для таблицы, слайда или скана почти бесполезна:
        значение видно только на картинке. Операция отдаёт PNG-кроп того места
        по тому же адресу, что и `doc_get`: страница PDF (`path:page=N`, с
        `quote` — вокруг найденной цитаты), лист Excel с диапазоном
        (`path:sheet=Имя[!A1:C5]`), слайд и таблица PowerPoint
        (`path:slide=N`, `path:slide=N#table=M`), таблица Word (`path:table=N`),
        изображение (`path:image`). Координаты — из рендера: он записывает
        границы ячеек/фигур, кроп идёт по записанным границам.

        Возможность `visual-evidence` объявлена изданием enterprise, поэтому на
        других изданиях вызов получает отказ обёртки изданий с причиной ДО
        рендера. Кроп пишется в `<ragraf_dir>/crops/` (вне corpus_hash);
        повторный вызов с тем же входом возвращает тот же файл и байты.
        """
        env = self.make_env("doc_crop")
        from . import docnode as docnode_mod
        from . import docvisual

        text = str(locator or "").strip()
        if not text:
            env.found = False
            env.error = ("не задан локатор: укажите адрес документа "
                         "(path:page=N, path:sheet=Имя[!A1:C5], path:slide=N, "
                         "path:table=N, path:image)")
            env.extra["suggest"] = ["doc_get", "doc_search"]
            return env.to_dict()
        rel = docnode_mod.path_of(text)
        if not rel:
            env.found = False
            env.error = f"локатор не разобран: {text[:120]!r}"
            env.extra["suggest"] = ["doc_get", "doc_search"]
            return env.to_dict()
        abs_path = Path(str(self.cfg.root)) / rel
        try:
            dpi_int = int(dpi if dpi not in (None, "") else docvisual.DEFAULT_DPI)
        except (TypeError, ValueError):
            dpi_int = docvisual.DEFAULT_DPI
        try:
            body = docvisual.render(rel, abs_path, text,
                                    quote=str(quote or ""), dpi=dpi_int)
        except docvisual.VisualError as exc:
            env.found = False
            env.error = f"{exc.code}: {exc.message}"
            env.extra["reason_code"] = exc.code
            if exc.detail:
                env.extra["detail"] = exc.detail
            env.extra["suggest"] = ["doc_get", "doc_search"]
            return env.to_dict()
        except Exception as exc:  # noqa: BLE001 — отказ рендера не роняет фасад
            env.found = False
            env.error = f"render_failed: {type(exc).__name__}: {exc}"
            env.extra["suggest"] = ["doc_get"]
            return env.to_dict()
        try:
            saved = docvisual.save_crop(self.cfg, rel, text, str(quote or ""),
                                        dpi_int, body)
        except Exception as exc:  # noqa: BLE001 — запись кропа не роняет ответ
            env.found = False
            env.error = f"crop_write_failed: {type(exc).__name__}: {exc}"
            return env.to_dict()
        crop = dict(saved)
        if inline:
            import base64 as _base64

            raw = Path(str(saved.get("file") or "")).read_bytes()
            crop["data_uri"] = ("data:image/png;base64,"
                                + _base64.b64encode(raw).decode("ascii"))
        env.found = True
        env.result = {
            "locator": text,
            "path": rel,
            "kind": body.get("kind"),
            "unit": body.get("unit"),
            "renderer": body.get("renderer"),
            "crop": crop,
            "bbox_px": body.get("bbox_px"),
            "page_size_px": body.get("page_size_px"),
            "matches": body.get("matches", 0),
            "layout": body.get("layout"),
        }
        for note in body.get("limits") or []:
            env.limits.append(str(note))
        env.extra["source"] = "render"
        env.extra["renderer_version"] = docvisual.RENDERER_VERSION
        return env.to_dict()

    def op_doc_search(self, query: str, limit: int = 20, kind: str | None = None,
                      doc: str | None = None, with_text: bool = True,
                      text_width: int = 240, asof: str | None = None,
                      include_superseded: bool = False) -> dict:
        """Поиск по документным чанкам: факт, адрес, провенанс.

        Почему не просто `search --kind doc`: тот ищет по всем чанкам, а адрес
        документа живёт в `document_chunk`. Здесь один пакетный запрос даёт
        адрес, структуру и статус извлечения — то, по чему проверяется доверие.
        """
        env = self.make_env("doc_search")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        conn = self._doc_conn()
        if conn is None:
            return self._doc_not_built(env)
        from . import docindex, period as period_mod, provenance

        day = ""
        if asof:
            day, problem = provenance.parse_date(asof)
            if not day:
                env.found = False
                env.error = problem or f"дата не разобрана: {asof!r}"
                env.extra["suggest"] = ["doc_search", "doc_asof"]
                return env.to_dict()
        versions = provenance.version_index(conn, rev)
        filtered_superseded = 0
        # Период из вопроса (question-period-filter): только когда явный asof
        # не задан: asof сильнее. Разбор — только явные выражения периода.
        period: dict | None = None
        if not day:
            candidate = period_mod.parse_period(query)
            if candidate.get("found") and (candidate.get("latest")
                                           or (candidate.get("from") and candidate.get("to"))):
                period = candidate
        filtered_period = 0
        period_unknown = 0

        vector = None
        if self.embedder.available():
            try:
                vector = self._vector_after_embed(
                    rev, self.embedder.embed_one(query), env)
            except Exception:  # noqa: BLE001 — без вектора работает лексика
                vector = None
        fetch = max(int(limit) * 20, 200)
        hits = [hit for hit in self.lexvec.search_hybrid(
            rev, query, vector, limit=fetch) if hit.source_kind == "doc"]
        rows = docindex.rows_by_chunk_ids(conn, rev, [hit.chunk_id for hit in hits])
        stale = self.stale_paths()
        out: list[dict] = []
        for hit in hits:
            row = rows.get(hit.chunk_id)
            if not row:
                continue
            version = versions.get(str(row.get("doc_id") or ""))
            # Провенанс решает ДО накопления выдачи: иначе `limit` считал бы
            # отброшенные строки и ответ был бы короче запрошенного без причины.
            period_unknown_hit = False
            if period and period.get("from") and period.get("to"):
                # Диапазон из вопроса: версия входит, если её интервал действия
                # пересекается с периодом (включая заменённые редакции, действовавшие
                # в этом периоде); вне — считается отброшенной; без дат — остаётся
                # с пометкой unknown.
                where = period_mod.overlaps(version, str(period["from"]), str(period["to"]))
                if where == "out":
                    filtered_period += 1
                    continue
                if where == "unknown":
                    period_unknown += 1
                    period_unknown_hit = True
            elif not provenance.keep(row, version, asof=day or None,
                                     include_superseded=include_superseded):
                filtered_superseded += 1
                continue
            if kind and str(row.get("kind") or "") != str(kind):
                continue
            if doc:
                doc_id = str(row.get("doc_id") or "")
                path = str(row.get("path") or "")
                if doc not in (doc_id, path) and not path.startswith(str(doc)):
                    continue
            item = {
                "locator": row.get("locator"),
                "path": row.get("path"),
                "doc_id": row.get("doc_id"),
                "kind": row.get("kind"),
                "tokens": row.get("tokens"),
                "extraction_status": row.get("extraction_status"),
                "structure": row.get("structure") or {},
                "provenance": row.get("provenance") or {},
                "score": round(float(hit.score), 4),
                "why": hit.why,
            }
            if with_text:
                text = str(row.get("text") or "")
                item["snippet"] = text[:int(text_width)]
                if len(text) > int(text_width):
                    item["snippet_truncated"] = True
            if str(row.get("path") or "") in stale:
                item["stale"] = True
            provenance.annotate(item, version, day or None)
            if period_unknown_hit:
                item["period_unknown"] = True
            out.append(item)
            if len(out) >= max(1, int(limit)):
                break
        if period and period.get("latest"):
            # «последняя версия» — не фильтр, а сортировка по дате: новая
            # редакция выше, документы без даты — в конце.
            out.sort(key=lambda it: (str(it.get("valid_from") or ""),
                                     float(it.get("score") or 0.0)), reverse=True)
        env.found = bool(out)
        env.result = {
            "query": query,
            "hits": out,
            "count": len(out),
            "doc_hits_before_filter": len(hits),
            "asof": day or None,
            "include_superseded": bool(include_superseded),
            "filtered_by_validity": filtered_superseded,
        }
        if period:
            env.result["period"] = {
                "found": True, "kind": period.get("kind"),
                "label": period.get("label"), "from": period.get("from"),
                "to": period.get("to"), "latest": bool(period.get("latest")),
                "filtered_out": filtered_period, "unknown": period_unknown,
                "reason": period.get("reason") or "",
            }
            if period.get("from") and period.get("to"):
                env.limits.append(
                    f"период из вопроса: {period.get('label')} "
                    f"[{period.get('from')}..{period.get('to')}): "
                    f"вне периода скрыто {filtered_period}"
                    + (f", без дат оставлено {period_unknown}" if period_unknown else ""))
            elif period.get("latest"):
                env.limits.append(
                    "период из вопроса: последняя версия — выдача упорядочена по valid_from")
        if filtered_superseded:
            env.limits.append(
                f"скрыто заменённых редакций: {filtered_superseded}; "
                "показать их можно `include_superseded=true`, а редакцию на дату — "
                "операцией `doc_asof(query, date)`")
        if not out:
            env.limits.append(
                "совпадений в документах нет; чанки документов появляются только "
                "для форматов, разобранных документным слоем (doc_status)"
            )
        # Этап 10: у документной выдачи своя природа доказательства — ТЕКСТ и
        # его происхождение, а не ребро графа. Это называется прямо, иначе
        # отсутствие `evidence_kind` читается как «связь не проверена».
        env.extra["evidence"] = {
            "applies_to_calls": False,
            "note": ("вопрос «чем подтверждён вызов» к документному слою не "
                     "применяется: это текст и его происхождение (`provenance`), "
                     "а не связь графа"),
        }
        return env.to_dict()

    def op_doc_asof(self, query: str, date: str, limit: int = 20,
                   kind: str | None = None, with_text: bool = True,
                   text_width: int = 240) -> dict:
        """Поиск по документам, действительным на дату (интервал действия).

        Почему через `doc_search`, а не вторым поиском. Фильтр по дате — это
        тот же отбор чанков плюс одно условие на версию документа. Второй
        поисковый путь разошёлся бы с первым на первой правке (ранжирование,
        обрезка, форма выдачи), и «две операции ищут по-разному» стало бы
        дефектом, который виден только сравнением. Поэтому здесь одна
        реализация, а `doc_asof` добавляет к ней ДАТУ и меняет имя операции.

        Границы: дата — только действительность документа; состояние индекса
        называется отдельно (`index_rev`). Документы без объявленного
        интервала не выбрасываются: они возвращаются с `validity="unknown"`.
        """
        env = self.make_env("doc_asof", provenance="document")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        from . import provenance

        day, problem = provenance.parse_date(date)
        if not day:
            env.found = False
            env.error = problem or f"дата не разобрана: {date!r}"
            env.extra["suggest"] = ["doc_search", "doc_status"]
            return env.to_dict()
        data = self.op_doc_search(query, limit=limit, kind=kind, with_text=with_text,
                                  text_width=text_width, asof=day,
                                  include_superseded=False)
        data["op"] = "doc_asof"
        data["asof"] = day
        result = data.get("result")
        if isinstance(result, dict):
            result["asof"] = day
            result["index_rev"] = rev
        return data

    def op_dependents(self, fact: str = "", locator: str = "", depth: int = 3,
                      include_stated: bool = True) -> dict:
        """Что опиралось на факт: прямые и транзитивные зависимости по рёбрам.

        Вход — идентификатор факта или его адрес (`path:строки`). Обход в ширину
        до `depth` (по умолчанию 3). Разделение обязательно и названо в каждой
        строке: `derived` пересчитывается автоматически, `stated` — решение
        человека, а не вычисление.

        За глубиной факты не теряются: они считаются в `outside_cap`. Молчаливая
        обрезка читалась бы как «ничего не зависит».
        """
        env = self.make_env("dependents", provenance="document")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        conn = self._doc_conn()
        if conn is None:
            return self._doc_not_built(env)
        from . import provenance

        if not provenance.tables_present(conn):
            env.found = False
            env.error = (
                "слой провенанса не построен в этой ревизии: таблиц "
                "`fact_assertion` нет. Выполните reindex — слой строится вместе "
                "с документным слоем, отдельной настройки нет")
            env.extra["suggest"] = ["ensure", "index_status"]
            return env.to_dict()
        ref = str(fact or locator or "").strip()
        if not ref:
            env.found = False
            env.error = "нужен факт: `fact` (идентификатор) или `locator` (path:строки)"
            env.extra["suggest"] = ["doc_asof", "doc_search"]
            return env.to_dict()
        data = provenance.dependents(conn, rev, ref, depth=depth,
                                     include_stated=include_stated)
        env.result = data
        env.found = data.get("fact") is not None
        if not env.found:
            env.limits.append(str(data.get("reason") or "факт не найден"))
        elif not data.get("dependents"):
            env.limits.append(
                "зависимых фактов нет: на этот факт не опирается ни один вывод "
                "(это ответ, а не отсутствие данных)")
        env.extra["counts"] = {
            "direct": data.get("direct", 0), "total": data.get("total", 0),
            "outside_cap": data.get("outside_cap", 0),
            "classified": data.get("classified"),
        }
        return env.to_dict()

    def op_stale_cascade(self, changed: str = "", depth: int = 3,
                         apply: bool = False, clear: bool = False,
                         limit: int = 50) -> dict:
        """Что пересчитать после изменения входов: каскад по рёбрам факт → факт.

        Отличие от `dependents` — в вопросе, а не в обходе: там «что зависит от
        одного факта», здесь «что пересчитать, если изменился этот набор», с
        пометками и закрытием. Видов вызова три и на вызов — один: `apply` пишет
        пометки, `clear` закрывает их после пересчёта, пустой `changed` без них
        читает уже поставленное.

        Пометка относится к ревизии: после переиндексации она не «висит вечно»
        и не выдаётся за текущее состояние. Факт без адреса не выдаётся.
        """
        env = self.make_env("stale_cascade", provenance="document")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        conn = self._doc_conn()
        if conn is None:
            return self._doc_not_built(env)
        from . import provenance

        if not provenance.tables_present(conn):
            env.found = False
            env.error = (
                "слой провенанса не построен в этой ревизии: таблиц "
                "`fact_assertion` нет. Выполните reindex — слой строится вместе "
                "с документным слоем, отдельной настройки нет")
            env.extra["suggest"] = ["ensure", "index_status"]
            return env.to_dict()
        try:
            data = provenance.cascade(conn, rev, changed, depth=depth,
                                      apply=bool(apply), clear=bool(clear),
                                      reason="cascade", limit=limit)
        except ValueError as exc:
            advice = util.next_action("stale_cascade", self._config_hint(),
                                      kind="bad_input", detail=str(exc))
            env.found = False
            env.error = f"StaleCascadeRefusal: {exc}"
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["dependents", "doc_asof"]
            return env.to_dict()
        env.result = data
        plan = list(data.get("plan") or [])
        env.found = bool(plan or data.get("cleared") or data.get("seeds"))
        if data.get("reason"):
            env.limits.append(str(data["reason"]))
        if not plan and not data.get("reason"):
            env.limits.append(
                "пересчитывать нечего: от изменённых входов ни один вывод не "
                "зависит (это ответ, а не отсутствие данных)")
        if data.get("unresolved"):
            env.limits.append("ссылки не разрешены: "
                              + ", ".join(str(item) for item in data["unresolved"]))
        env.extra["counts"] = dict(data.get("counts") or {})
        return env.to_dict()

    def op_doc_get(self, locator: str, with_provenance: bool = True,
                   asof: str | None = None) -> dict:
        """Текст по адресу документа и провенанс: из индекса или с диска.

        Порядок важен. Сначала индекс: он отвечает быстро и относится к той же
        ревизии, что и остальные факты. Если адреса в ревизии нет — документ
        разбирается заново тем же читателем, и источник называется `disk`. Так
        «адрес устарел» не выдаётся за «адреса нет».
        """
        env = self.make_env("doc_get")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        from . import docindex, docnode, docread, provenance

        day = ""
        if asof:
            day, problem = provenance.parse_date(asof)
            if not day:
                env.found = False
                env.error = problem or f"дата не разобрана: {asof!r}"
                env.extra["suggest"] = ["doc_search", "doc_asof"]
                return env.to_dict()

        conn = self._doc_conn()
        if conn is not None:
            rows = docindex.chunks(conn, rev, locator=locator)
            if rows:
                first = rows[0]
                env.found = True
                env.result = {
                    "locator": locator,
                    "path": first.get("path"),
                    "doc_id": first.get("doc_id"),
                    "kind": first.get("kind"),
                    "parts": len(rows),
                    "text": "\n\n".join(str(row.get("text") or "") for row in rows),
                    "extraction_status": first.get("extraction_status"),
                    "vector_chars": first.get("vector_chars"),
                    "source": "index",
                }
                if with_provenance:
                    env.result["provenance"] = first.get("provenance") or {}
                    env.result["structure"] = first.get("structure") or {}
                versions = provenance.version_index(conn, rev)
                provenance.annotate(env.result, versions.get(str(first.get("doc_id") or "")),
                                   day or None)
                if env.result.get("validity") == "out_of_interval":
                    env.limits.append(
                        f"адрес относится к редакции за пределами даты {day}: текст "
                        "выдан, но это не редакция на запрошенную дату")
                env.extra["evidence"] = {
                    "applies_to_calls": False,
                    "note": ("вид доказательства связи к тексту документа не "
                             "применяется; доказательство здесь — адрес чанка и "
                             "`provenance` разбора, источник назван в `source`"),
                }
                try:
                    from . import docvisual as _docvisual

                    _hint_path = str(first.get("path") or docnode.path_of(locator) or "")
                    env.extra["visual_evidence"] = _docvisual.locator_support(
                        _hint_path, locator)
                except Exception:  # noqa: BLE001 — подсказка не обязательна
                    pass
                return env.to_dict()
        path = docnode.path_of(locator)
        if not path:
            env.found = False
            env.error = f"локатор не разобран ни одной формой: {locator!r}"
            return env.to_dict()
        from pathlib import Path as _Path

        abs_path = _Path(self.cfg.root) / path
        try:
            data = abs_path.read_bytes()
        except OSError as exc:
            env.found = False
            env.error = (f"адреса нет в ревизии, а файл недоступен: "
                         f"{type(exc).__name__}: {exc}")
            return env.to_dict()
        text, info = docread.resolve(path, data, locator)
        env.extra["resolved"] = info
        if info.get("error"):
            env.found = False
            env.error = str(info["error"])
            return env.to_dict()
        env.found = True
        env.result = {
            "locator": locator,
            "path": path,
            "text": text,
            "source": "disk",
        }
        if with_provenance:
            env.result["resolved"] = info
        env.limits.append(
            "адреса нет в активной ревизии — текст разрешён по диску тем же "
            "читателем, поэтому номера строк могли сдвинуться"
        )
        try:
            from . import docvisual as _docvisual

            env.extra["visual_evidence"] = _docvisual.locator_support(path, locator)
        except Exception:  # noqa: BLE001 — подсказка не обязательна
            pass
        return env.to_dict()

    def op_doc_status(self, doc_id: str | None = None) -> dict:
        """Состояние документного слоя: статусы, причины, бюджеты."""
        env = self.make_env("doc_status")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        conn = self._doc_conn()
        if conn is None:
            return self._doc_not_built(env)
        from . import docindex

        data = docindex.status(conn, rev, doc_id)
        env.result = data
        env.found = bool(data.get("documents"))
        if not env.found:
            env.error = (
                f"документ не найден в ревизии: {doc_id}" if doc_id
                else "в ревизии нет документов, разобранных документным слоем"
            )
        return env.to_dict()

    def op_doc_validate(self, doc_id: str | None = None) -> dict:
        """Проверить целостность чанкинга: вердикт, а не впечатление.

        Возвращает `ok` и список нарушений с номером проверки. Провал — это не
        исключение: операция обязана назвать, какое правило и на каком адресе
        нарушено, иначе «индекс плохой» нечего исправлять.
        """
        env = self.make_env("doc_validate")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        conn = self._doc_conn()
        if conn is None:
            return self._doc_not_built(env)
        from . import docindex

        data = docindex.validate(conn, rev, doc_id)
        env.result = data
        env.found = bool(data.get("documents"))
        if data.get("problems"):
            env.extra["problems"] = len(data["problems"])
        return env.to_dict()

    def op_live_read(self, path: str, start: int | None = None,
                     end: int | None = None, full: bool = False) -> dict:
        """16. Чтение актуального файла с выделением отличий от индекса (ФТ-31).

        Построчного сравнения с индексом здесь нет и быть не может: в индексе
        хранятся чанки, а не текст файла целиком, поэтому отличие выражается
        признаком `changed_since_index` по sha256. Параметр `context` (контекст
        вокруг отличающихся строк) раньше принимался и НИ НА ЧТО не влиял —
        замер 28.10.2026 нашёл его единственной пустышкой среди 54 операций;
        удалён, чтобы объявление не обещало несделанного.
        """
        full = budget_mod.want_full(full)
        env = self.make_env("live_read", provenance="live")
        rev = self.current_rev()
        # Пустой путь раньше превращался в корень корпуса: `root / ""` — это
        # каталог, он существует, а `read_bytes()` на каталоге давал
        # PermissionError. Наружу уходила «ошибка выполнения» без объяснения,
        # хотя причина — отсутствующий адрес. Проверка пути и того, что это
        # файл, ставится до чтения.
        if not (path or "").strip():
            env.found = False
            env.error = "не указан путь файла"
            env.extra["suggest"] = ["repo_map", "search"]
            return env.to_dict()
        abs_path = self.cfg.root / util.to_posix(path)
        try:
            resolved = abs_path.resolve()
            resolved.relative_to(self.cfg.root.resolve())
        except (ValueError, OSError):
            env.found = False
            env.error = f"путь вне корпуса: {path}"
            return env.to_dict()
        if not resolved.exists():
            env.found = False
            env.error = f"файл не найден: {path}"
            return env.to_dict()
        if resolved.is_dir():
            # Каталог — не файл: говорим об этом прямо, а не отдаём отказ
            # доступа, который читается как проблема прав.
            env.found = False
            env.error = f"это каталог, а не файл: {path}"
            env.extra["suggest"] = ["repo_map"]
            return env.to_dict()

        data = resolved.read_bytes()
        sha_now = util.sha256_bytes(data)
        sha_index = None
        if rev:
            r = self.graph.execute(
                "SELECT sha256, lines FROM file WHERE rev_id = ? AND path = ?",
                (rev, util.to_posix(path)),
            ).fetchone()
            sha_index = str(r["sha256"]) if r else None

        text = util.decode_text(data, path)
        extract_kind = ""
        # Документ читается тем же извлекателем, что и при индексации: иначе
        # номера строк в `path:line` и в `live_read` разошлись бы, и сверка
        # «изменился ли файл» показывала бы ложное расхождение.
        try:
            from . import documents as _documents

            suffix = resolved.suffix.lower()
            if suffix in _documents.SUPPORTED or suffix in _documents.LEGACY:
                doc = _documents.extract(resolved)
                extract_kind = doc.kind
                if doc.status == "ok":
                    text = doc.text
                else:
                    text = ""
                    env.limits.append(f"текст документа не извлечён: {doc.reason}")
        except Exception as exc:  # noqa: BLE001 — live_read не должен падать из-за извлекателя
            env.limits.append(f"извлечение документа недоступно: {type(exc).__name__}: {exc}")
        lines = text.splitlines()
        if start is None:
            start = 1
        if end is None:
            end = min(len(lines), start + 400)
        # Окно за границами файла — отказ с числами, а не пустой текст при
        # found=True (замер 28.10.2026: start=9000 при 6117 строках отдавал
        # text="", found=True и total_lines=6117, без объяснения).
        if int(start) > int(end):
            env.found = False
            env.error = f"окно задано наоборот: начало {start} больше конца {end}"
            return env.to_dict()
        if not lines:
            env.found = False
            env.error = "файл не содержит текста: извлекать нечего"
            env.extra["extract_kind"] = extract_kind or None
            return env.to_dict()
        if int(start) > len(lines):
            env.found = False
            env.error = (f"окно {start}-{end} за пределами файла: "
                         f"строк всего {len(lines)}")
            env.extra["total_lines"] = len(lines)
            return env.to_dict()
        seg = lines[max(0, start - 1) : end]
        env.result = {
            "path": util.to_posix(path),
            "requested": {"start": start, "end": end},
            "total_lines": len(lines),
            "text": "\n".join(seg),
            "sha256_now": sha_now,
            "sha256_index": sha_index,
            "changed_since_index": sha_index is not None and sha_now != sha_index,
        }
        if sha_index is None:
            env.extra["in_index"] = False
            env.limits.append("файл отсутствует в индексе: вывод опирается только на текущее содержимое")
        else:
            env.extra["in_index"] = True
        if extract_kind:
            env.extra["extract_kind"] = extract_kind
            env.extra["extract_note"] = (
                "строки — извлечённый текст документа (маркеры страницы/листа/слайда), "
                "а не строки двоичного файла"
            )
        if env.result["changed_since_index"]:
            env.stale_warnings.append(
                {"path": util.to_posix(path), "reason": f"файл изменён после {rev}",
                 "since": self.drift_summary().get("last_ts"), "suggest": "live_read"}
            )
            env.provenance = "mixed"
        return env.to_dict()

    def op_drift_report(self, since: int | None = None, limit: int = 500) -> dict:
        """14. Журнал расхождений."""
        env = self.make_env("drift_report")
        rev = self.current_rev()
        sql = "SELECT id, index_rev, ts, path, kind, old_hash, new_hash, symbols_added," \
              " symbols_removed, symbols_changed, edges_invalidated, detected_by, commit_sha," \
              " ack, note FROM drift_entry"
        params: list[Any] = []
        where = []
        if rev:
            where.append("index_rev = ?")
            params.append(rev)
        if since is not None:
            where.append("id > ?")
            params.append(since)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        rows = self.control.conn.execute(sql, tuple(params)).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            for col in ("symbols_added", "symbols_removed", "symbols_changed"):
                if item.get(col):
                    try:
                        item[col] = util.loads(item[col])
                    except Exception:
                        item[col] = []
            item["ack"] = util.loads(item["ack"]) if item.get("ack") else None
            out.append(item)
        env.result = out
        env.found = bool(out)
        env.extra["summary"] = self.drift_summary()
        if not out:
            env.extra["suggest"] = ["index_status"]
            env.limits.append("журнал пуст: индекс соответствует рабочему дереву")
        return env.to_dict()

    def op_schema(self, table: str | None = None, limit: int = 200) -> dict:
        """10. Схема БД из миграций проекта (M2, P1-4).

        Признаки колонки отдаются отдельными полями, а не одной строкой
        `column_key`: по ним принимается решение о записи (`write_check`), и
        «строка, которую каждый читатель разбирает сам» уже давала измеренный
        дефект — колонка считалась генерируемой по подстроке `GENERATED`.
        """
        env = self.make_env("schema")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        if not store.table_exists(self.graph, "db_table"):
            env.found = False
            env.error = "слой схемы БД не построен (этап M2)"
            return env.to_dict()
        params: list[Any] = [rev]
        sql = "SELECT table_id, table_name, engine, row_estimate, source FROM db_table WHERE rev_id = ?"
        if table:
            sql += " AND table_name = ?"
            params.append(table)
        sql += " LIMIT ?"
        params.append(limit)
        rows = self.graph.execute(sql, tuple(params)).fetchall()
        # Пустой миграционный источник — не «таблицы нет», а «схемы из миграций нет».
        # Замер 28.10.2026 (rev-0489): `db_table` 0 строк при собранной живой схеме
        # (`db_live_table` 315), и `schema(users)` отвечал found=false, error=None:
        # клиент читал это как «такой таблицы нет». Теперь причина названа числами и
        # указан источник, который действительно отвечает.
        if not rows:
            live_tables = live_names = live_databases = 0
            if store.table_exists(self.graph, "db_live_table"):
                row = self.graph.execute(
                    "SELECT COUNT(*) AS rows_, COUNT(DISTINCT table_name) AS names_,"
                    " COUNT(DISTINCT database_name) AS dbs_"
                    " FROM db_live_table WHERE rev_id = ?",
                    (rev,),
                ).fetchone()
                if row:
                    live_tables = int(row["rows_"] or 0)
                    live_names = int(row["names_"] or 0)
                    live_databases = int(row["dbs_"] or 0)
            env.found = False
            # Три числа, а не одно: строк 315 в трёх базах при 212 уникальных именах —
            # «таблиц 212» без границы читается как «в базе 212 таблиц».
            env.error = (
                "схема из миграций пуста: таблиц разобрано 0"
                + (f"; живая схема собрана — баз {live_databases}, таблиц {live_tables}"
                   f" (уникальных имён {live_names}), см. `db_schema` и `db_table`"
                   if live_tables else "; живая схема тоже не собрана")
            )
            env.extra["migrations_tables"] = 0
            env.extra["live_tables"] = live_tables
            env.extra["live_table_names"] = live_names
            env.extra["live_databases"] = live_databases
            env.extra["schema_source"] = "migrations"
            env.extra["suggest"] = ["db_schema", "db_table"] if live_tables else ["index_status"]
            return env.to_dict()
        cols_available = self._db_column_marks_available()
        out = []
        for r in rows:
            extra_cols = (
                ", is_unique, auto_increment, generated_kind, has_default"
                if cols_available else ""
            )
            cols = self.graph.execute(
                "SELECT column_name, data_type, is_nullable, column_key"
                + extra_cols
                + " FROM db_column WHERE rev_id = ? AND table_id = ? ORDER BY ordinal",
                (rev, r["table_id"]),
            ).fetchall()
            columns = []
            for c in cols:
                item = dict(c)
                kind = str(item.pop("generated_kind", "") or "")
                item.update(
                    {
                        "pk": str(item.get("column_key") or "").upper() == "PRI",
                        "unique": bool(item.pop("is_unique", 0))
                        or str(item.get("column_key") or "").upper() == "UNI",
                        "auto_increment": bool(item.pop("auto_increment", 0)),
                        "has_default": bool(item.pop("has_default", 0)),
                        "generated": bool(kind),
                        "generated_kind": kind,
                    }
                )
                columns.append(item)
            table_item = dict(r)
            table_item["columns"] = columns
            table_item["primary_key"] = [c["column_name"] for c in columns if c["pk"]]
            table_item["unique_columns"] = [c["column_name"] for c in columns if c["unique"]]
            table_item["generated_columns"] = [c["column_name"] for c in columns if c["generated"]]
            out.append(table_item)
        env.result = out
        env.found = bool(out)
        if out:
            env.extra["columns_total"] = sum(len(t["columns"]) for t in out)
            env.extra["generated_total"] = sum(len(t["generated_columns"]) for t in out)
        return env.to_dict()

    def _db_column_marks_available(self) -> bool:
        """Есть ли в `db_column` колонки признаков (P1-4).

        На корпусах, построенных до этой правки, их нет: догоняющая миграция
        выполняется при ЗАПИСИ, а операции чтения открывают граф только для
        чтения. Без проверки `SELECT` упал бы на «no such column».
        """
        try:
            cols = {str(r[1]) for r in self.graph.execute("PRAGMA table_info(db_column)")}
        except Exception:
            return False
        return "generated_kind" in cols

    def op_table_usage(self, table: str, limit: int = 200, mode: str = "all") -> dict:
        """11. Кто читает и кто пишет таблицу (U4, U5).

        Что изменилось по итогам исследования GAPS_FOR_LLM:
          * U4: в каждом факте есть `write` и `access` (select/insert/update/
            delete/ddl). Раньше признак вычислялся при извлечении и выбрасывался,
            поэтому на вопрос «где именно идёт вставка» ответить было нечем;
          * U5: таблицы, которых НЕТ в схеме из миграций, выносятся отдельным
            списком `unresolved_tables`. Причина: регулярка имени таблицы
            срабатывает на конструкциях языка (CREATE TABLE, <table> в разметке),
            и в выдаче появлялись фантомные имена вида `value`, `hash`, `ugroup`,
            смешанные с подтверждёнными таблицами. Доверие к операции от этого
            падало, а различие «подтверждено схемой» и «похоже на таблицу» важно.

        Параметр mode: all — всё, read — только читающие обращения,
        write — только изменяющие.
        """
        env = self.make_env("table_usage")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        if not _require_choice(env, "table_usage", "mode", mode):
            return env.to_dict()

        # Схема из миграций: по ней решается, подтверждена таблица или нет.
        known = self._known_tables(rev)
        # Отсутствие миграций и отсутствие таблицы в миграциях — разные факты.
        # Замер 28.10.2026: при `db_table` 0 строк операция писала «таблицы нет в схеме
        # из миграций — проверьте имя и написание», то есть обвиняла имя клиента.
        migrations_empty = not known
        if migrations_empty:
            env.extra["schema_source"] = "none"
            env.limits.append(
                "схема из миграций пуста (таблиц 0): подтвердить имя таблицы по ней "
                "нельзя; сверяйтесь с живой схемой (`db_schema`, `db_table`)")

        dst = f"@table:{table.lower()}"
        rows = self.graph.execute(
            """SELECT src, kind, provenance, evidence_path, evidence_line, confidence, props
               FROM edge WHERE rev_id = ? AND dst = ? LIMIT ?""",
            (rev, dst, limit),
        ).fetchall()
        out = []
        for r in rows:
            owner = self.graph.execute(
                "SELECT name, fqn, kind, path, start_line FROM node WHERE rev_id = ? AND node_id = ?",
                (rev, r["src"]),
            ).fetchone()
            edge_props: dict = {}
            try:
                edge_props = util.loads(r["props"]) if r["props"] else {}
            except Exception:
                edge_props = {}
            access = str(edge_props.get("access") or "")
            is_write = bool(edge_props.get("write"))
            # Фильтр по виду доступа, если он запрошен.
            if mode == "read" and is_write:
                continue
            if mode == "write" and not is_write:
                continue
            evidence = f"{r['evidence_path']}:{r['evidence_line']}"
            # Плоские path/line: агент должен получать ссылку в том же виде, что и
            # в других операциях. Без этого проверяемость ответа падала до нуля
            # (найдено замером на полигоне: 29 фактов, ни одного со ссылкой).
            item = {
                "path": r["evidence_path"],
                "line": r["evidence_line"],
                "symbol": dict(owner) if owner else None,
                "kind": r["kind"],
                "provenance": r["provenance"],
                "evidence": evidence,
            }
            # Поля доступа добавляются только при наличии данных: пустая строка
            # читалась бы как «в индексе нет признака», хотя он есть.
            if access:
                item["write"] = is_write
                item["access"] = access
            # Текст запроса и способ вызова (P1-4): «кто пишет» без текста
            # заставляет идти в файл за подтверждением, а `via` отличает
            # подготовленное выражение от прямого вызова.
            if edge_props.get("sql"):
                item["sql"] = str(edge_props["sql"])
            if edge_props.get("via"):
                item["via"] = str(edge_props["via"])
            out.append(item)

        # Список таблиц, на которые есть обращения, но которых нет в схеме.
        unresolved = [] if table.lower() in known else [
            {
                "name": table,
                "reason": (
                    "обращения в коде есть, но схема из миграций пуста — подтвердить "
                    "имя нечем; это не признак опечатки"
                    if migrations_empty
                    else "обращения в коде есть, но в схеме из миграций таблица не найдена"
                ),
                "hint": "возможная опечатка в SQL, обращение к системной таблице или неполнота разбора миграций",
            }
        ]

        env.result = {
            "table": table,
            "table_in_schema": table.lower() in known,
            "references": out,
            "read_count": sum(1 for x in out if not x.get("write")),
            "write_count": sum(1 for x in out if x.get("write")),
            "unresolved_tables": unresolved,
        }
        env.found = bool(out)
        if not env.found:
            env.extra["suggest"] = ["schema", "write_check", "search"]
            if table.lower() in known:
                env.extra["note"] = "обращений к таблице в коде не найдено; проверьте имя через schema"
            elif migrations_empty:
                env.extra["note"] = (
                    "обращений к таблице в коде не найдено; схема из миграций пуста, "
                    "поэтому имя не подтверждено и не опровергнуто")
            else:
                env.extra["note"] = "таблицы нет в схеме из миграций — проверьте имя и написание"
        self.attach_stale(env, [str(x["path"]) for x in out if x["path"]])
        return env.to_dict()

    def _known_tables(self, rev: str) -> set[str]:
        """Набор таблиц из схемы (миграции) в нижнем регистре.

        Нужен, чтобы отличать подтверждённые таблицы от фантомных имён
        (U5): регулярка имени таблицы срабатывает и на конструкциях языка.
        """
        try:
            rows = self.graph.execute(
                "SELECT table_name FROM db_table WHERE rev_id = ?", (rev,)
            ).fetchall()
            return {str(r["table_name"]).lower() for r in rows}
        except Exception:
            return set()

    def op_policy_trace(self, symbol: str, action: str | None = None,
                        depth: int = 3, limit: int = 300,
                        min_confidence: float | None = None) -> dict:
        """22. Трассировка решений о правах (U6).

        Зачем операция. Самый дорогой дефект на полигоне (№9 в отчёте по
        разработке) нашёлся только проверкой под реальной ролью: роль
        `employee` получала права `approve`, `mark_paid`, `sign`, `archive`,
        потому что ветвь `switch` возвращала `true` всем, кому выдан журнал.
        Никакой замер навигации такое не показывает, а глазами в большом
        `switch` это теряется.

        Что делает операция: по символу, принимающему решение о правах,
        собирает все места, где возвращается разрешение, вместе с условиями,
        и все места, где вызывается проверка этого символа.

        Что возвращает:
          * allows: ветви, возвращающие разрешение, — файл, строка, текст строки,
            номер ветви `case` (если определён);
          * denies: ветви явного отказа;
          * default_behavior: что происходит, если ни одно условие не совпало.
            Значение `deny` означает fail-closed — это правильно; `allow` —
            признак дефекта, потому что неизвестное действие получает право;
          * callers: кто вызывает проверку — это точки, где решение применяется.

        Границы: операция статическая. Она показывает ветви в коде, а не
        фактический результат для конкретного пользователя: значения ролей
        берутся из базы, которой у индекса нет.
        """
        env = self.make_env("policy_trace")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)

        rows = self._symbol_rows(rev, symbol, None, 3)
        if not rows:
            env.found = False
            env.error = f"символ не найден: {symbol}"
            env.extra["suggest"] = ["symbol", "search"]
            return env.to_dict()

        target = rows[0]
        path = str(target.get("path") or "")
        start = int(target.get("start_line") or 0)
        end = int(target.get("end_line") or 0)

        allows: list[dict] = []
        denies: list[dict] = []
        resolved_read = False

        # Разбор тела идёт по актуальному файлу: решение о правах важно видеть
        # в текущем виде, а не в версии на момент индексации.
        try:
            abs_path = self.cfg.root / path
            text = util.decode_text(abs_path.read_bytes(), path)
            resolved_read = True
            lines = text.splitlines()
            # Ветвь `case` отслеживается, чтобы в выдаче было видно,
            # к какому действию относится решение.
            current_case = ""
            default_line = 0
            default_allow = False

            for i in range(max(0, start - 1), min(len(lines), end)):
                line = lines[i]
                line_no = i + 1
                stripped = line.strip()

                # Номер ветви: `case 'create':` или `case "update":`.
                cm = re.match(r"case\s+['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s*:", stripped)
                if cm:
                    current_case = cm.group(1)
                    continue
                if re.match(r"default\s*:", stripped):
                    current_case = "default"
                    default_line = line_no
                    continue

                if action and current_case and action.lower() not in current_case.lower():
                    # Если запрошено конкретное действие, ветви других действий
                    # пропускаются: цель — не вывалить весь switch.
                    continue

                ret = re.search(r"\breturn\s+(true|false)\s*;", stripped)
                if ret or re.search(r"return\s+\$?\w*(?:->|\[).*;|return\s+\$\w+\s*;", stripped):
                    # Решение: явное true/false либо возврат вычисленного значения.
                    value = ret.group(1) if ret else "computed"
                    item = {
                        "path": path,
                        "line": line_no,
                        "case": current_case or None,
                        "returns": value,
                        "text": stripped[:160],
                    }
                    if value == "false":
                        denies.append(item)
                    else:
                        allows.append(item)
                    if current_case == "default":
                        default_allow = value in ("true", "computed")
        except Exception as exc:
            env.limits.append(f"тело символа прочитать не удалось: {type(exc).__name__}")

        # Кто вызывает проверку: это точки применения решения.
        # Вид доказательства у вызывающих (этап 10). Операция отдавала `callers`
        # без него, хотя это ТЕ ЖЕ рёбра графа, что у `callers`/`impact`: без
        # вида `provenance=stated` читалось как «вызов доказан», а это могла
        # быть привязка по имени.
        threshold = edge_floor(min_confidence)
        callers: list[dict] = []
        try:
            steps = self._bfs(rev, [str(target.get("node_id"))], depth, reverse=True,
                              limit=limit, threshold=threshold)
            for s in steps:
                # Ключ шага — edge_kind, а не relation. Ошибка в имени ключа
                # привела к тому, что вызывающие не находились, хотя рёбра
                # в графе есть (найдено проверкой .staging/check_callers.py).
                if s.get("edge_kind") in ("calls", "calls_heuristic"):
                    callers.append({
                        "path": s.get("path"),
                        "line": s.get("start_line"),
                        "symbol": s.get("name") or s.get("fqn"),
                        "provenance": s.get("provenance"),
                        "edge_kind": s.get("edge_kind"),
                        "confidence": s.get("confidence"),
                        "evidence": s.get("evidence"),
                        "evidence_kind": s.get("evidence_kind"),
                        "evidence_label": s.get("evidence_label"),
                        "evidence_how": s.get("evidence_how"),
                    })
        except Exception as exc:
            env.limits.append(f"обход вызовов не выполнен: {type(exc).__name__}")

        # Поведение по умолчанию: если ни одно условие не совпало, остаётся
        # последний `return false` или ветвь default.
        if default_line:
            default_behavior = "allow" if default_allow else "deny"
        else:
            default_behavior = "deny" if denies else ("allow" if allows else "unknown")

        env.result = {
            "symbol": symbol,
            "path": path,
            "lines": {"start": start, "end": end},
            "action_filter": action,
            "allows": allows,
            "denies": denies,
            "default_behavior": default_behavior,
            "callers": callers,
            "body_read": resolved_read,
        }
        env.found = bool(allows or denies)

        # Самый важный вывод операции: признак fail-closed. Если функция разрешает
        # всё, что не описано явно, это дефект, а не решение.
        if default_behavior == "allow":
            env.extra["warning"] = (
                "проверка разрешает действие, если оно не описано явно: "
                "неизвестное действие получает право"
            )
            env.stale_warnings.append({
                "path": path,
                "reason": "fail-open: неназванное действие разрешено",
                "suggest": "проверить ветви глазами",
            })
        env.extra["fail_closed"] = default_behavior == "deny"
        # Две природы доказательства названы РАЗДЕЛЬНО, потому что они разные:
        # `allows`/`denies` прочитаны из ТЕКСТА символа (ветви `if`/`case`), а
        # `callers` — рёбра графа с видом доказательства. Смешать их значило бы
        # выдать текст за связь.
        env.extra["evidence"] = {
            "applies_to_calls": True,
            "branches": {
                "source": "тело символа (ветви if/case/return), не рёбра графа",
                "allows": len(allows),
                "denies": len(denies),
            },
            "callers": evidence_mod.summarize(callers),
            "note": ("`allows` и `denies` — текст ветвей, а не связи: попадание "
                     "в объект проверяется координатой `path:line`. `callers` — "
                     "рёбра графа, у каждого назван вид доказательства"),
        }
        env.limits.append(floor_note(
            threshold, int((getattr(self, "_bfs_stats", {}) or {}).get(
                "skipped_low_confidence", 0) or 0)))
        summary = env.extra["evidence"]["callers"]
        if summary["derived"]:
            env.limits.append(
                f"вид доказательства у вызывающих: подтверждено CPG "
                f"{summary['confirmed']}, выведено {summary['derived']} из "
                f"{summary['total']} ({summary['derived_share'] * 100:.1f} %) — "
                f"выведенная связь не доказывает, что решение применяется")
        if not env.found:
            env.extra["suggest"] = ["code", "search"]
            env.extra["note"] = "в теле символа не найдено решений о правах"
        self.attach_stale(env, [path])
        return env.to_dict()

    def op_class_usage(self, name: str | None = None, limit: int = 200,
                       mode: str = "all") -> dict:
        """23. Классы оформления: где определён, где использован, что расходится.

        Зачем операция. Класс оформления — самый частый объект, с которым
        сверяются при правке интерфейса: «есть ли стиль», «где ещё используется»,
        «не останется ли кнопка без оформления». Без этой операции агент ищет
        классы текстом по файлам и пропускает расхождения.

        Три режима:
          * `all` (по умолчанию) — сводка по одному классу или список проблемных;
          * `missing` — классы, используемые в разметке, но НЕ описанные
            в стилях. Это реальный класс дефектов: страница работает и
            выглядит «как-то» за счёт оформления браузера по умолчанию,
            поэтому ошибка не проявляется при запуске;
          * `unused` — классы, описанные в стилях, но нигде не используемые.

        Параметр `name` задаёт конкретный класс (без ведущей точки). Если он
        не задан — возвращается список по режиму.
        """
        env = self.make_env("class_usage")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        if not _require_choice(env, "class_usage", "mode", mode):
            return env.to_dict()

        clean_name = (name or "").lstrip(".")

        if clean_name:
            rows = self.graph.execute(
                """SELECT e.kind, e.evidence_path AS path, e.evidence_line AS line,
                          e.provenance, e.props
                     FROM edge e JOIN node n
                       ON n.rev_id = e.rev_id AND n.node_id = e.dst
                    WHERE e.rev_id = ? AND n.kind = 'css_class' AND n.name = ?
                      AND e.kind IN ('defines_class','uses_class')
                    ORDER BY e.kind, e.evidence_path, e.evidence_line LIMIT ?""",
                (rev, clean_name, limit),
            ).fetchall()
            defines = [dict(r) for r in rows if r["kind"] == "defines_class"]
            uses = [dict(r) for r in rows if r["kind"] == "uses_class"]
            env.result = {
                "class": clean_name,
                "defined": [
                    {"path": r["path"], "line": r["line"],
                     "selector": (util.loads(r["props"]) or {}).get("selector")
                                 if r["props"] else None}
                    for r in defines
                ],
                "used": [{"path": r["path"], "line": r["line"]} for r in uses],
                "defined_count": len(defines),
                "used_count": len(uses),
                "status": ("только используется: правила в стилях нет"
                           if uses and not defines else
                           "только описан: в разметке не найден"
                           if defines and not uses else
                           "описан и используется" if defines and uses else
                           "не найден ни в стилях, ни в разметке"),
            }
            env.found = bool(defines or uses)
            if not env.found:
                env.extra["suggest"] = ["search", "class_usage"]
                env.limits.append(
                    "класс не найден: если он определён вне проиндексированных файлов, "
                    "добавьте путь в include конфигурации корпуса"
                )
            self.attach_stale(env, [r["path"] for r in rows if r["path"]])
            return env.to_dict()

        # Сводный режим: список классов по состоянию.
        having = "HAVING defs = 0 AND uses > 0" if mode == "missing" else \
                 "HAVING defs > 0 AND uses = 0" if mode == "unused" else \
                 "HAVING defs = 0 AND uses > 0"
        rows = self.graph.execute(
            f"""SELECT n.name,
                       SUM(CASE WHEN e.kind = 'defines_class' THEN 1 ELSE 0 END) AS defs,
                       SUM(CASE WHEN e.kind = 'uses_class' THEN 1 ELSE 0 END) AS uses
                  FROM node n JOIN edge e
                    ON e.rev_id = n.rev_id AND e.dst = n.node_id
                 WHERE n.rev_id = ? AND n.kind = 'css_class'
                   AND e.kind IN ('defines_class','uses_class')
                 GROUP BY n.node_id {having}
                 ORDER BY uses DESC, n.name LIMIT ?""",
            (rev, limit),
        ).fetchall()
        out = []
        for r in rows:
            first = self.graph.execute(
                """SELECT e.evidence_path AS path, e.evidence_line AS line
                     FROM edge e JOIN node n ON n.rev_id = e.rev_id AND n.node_id = e.dst
                    WHERE e.rev_id = ? AND n.name = ?
                      AND e.kind = ? LIMIT 1""",
                (rev, r["name"],
                 "uses_class" if mode != "unused" else "defines_class"),
            ).fetchone()
            out.append({
                "name": r["name"],
                "defined_count": int(r["defs"] or 0),
                "used_count": int(r["uses"] or 0),
                "first_at": (f"{first['path']}:{first['line']}" if first else None),
            })
        env.result = {
            "mode": mode,
            "classes": out,
            "count": len(out),
            "note": ("классы используются в разметке, но правил в стилях нет: "
                     "страница отрисуется оформлением браузера по умолчанию"
                     if mode == "missing" else
                     "классы описаны, но нигде не используются" if mode == "unused"
                     else "классы без правил в стилях"),
        }
        env.found = bool(out)
        if not out:
            env.limits.append(
                "расхождений нет" if mode == "missing"
                else "неиспользуемых классов нет"
            )
        return env.to_dict()

    def op_write_check(self, table: str, columns: list[str] | None = None,
                       operation: str = "insert", values: int | None = None) -> dict:
        """18. Сверка плана записи со схемой ДО выполнения (U1).

        Зачем операция. Дефект №7 на полигоне: код писал в колонки AuthorUserID
        и UpdatedBy, которых в таблицах журналов нет (там InitiatorID, а UpdatedBy
        есть только у одной таблицы). Ошибка драйвера 42S22 всплыла только при
        первом сохранении — то есть после написания кода и запуска.

        Схема в индексе есть (стадия schema разбирает миграции), но операции
        «сверь мой список колонок» не было: каждый раз её делали глазами.
        Эта операция закрывает разрыв и отвечает ДО запуска.

        Что возвращает:
          ok               — все колонки найдены и обязательные (NOT NULL без
                             значения по умолчанию) при вставке заданы;
          unknown_columns  — колонки, которых нет, с ближайшим похожим именем
                             (подсказка правится одним сравнением);
          insert_required  — колонки NOT NULL без DEFAULT, которые надо задать;
          primary_key      — ключевые колонки (для UPDATE нужны в условии).

        Границы: операция НЕ подключается к базе. Источник — схема из миграций,
        то есть индексация остаётся работоспособной без СУБД.
        """
        env = self.make_env("write_check")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)

        operation = (operation or "insert").lower()
        if operation not in ("insert", "update", "delete"):
            env.found = False
            env.error = "неизвестная операция: ожидается insert, update или delete"
            return env.to_dict()

        # Ищем таблицу без учёта регистра: в миграциях и в коде регистр различается.
        trow = self.graph.execute(
            "SELECT table_id, table_name, source FROM db_table"
            " WHERE rev_id = ? AND lower(table_name) = lower(?) LIMIT 1",
            (rev, table),
        ).fetchone()
        # Таблицы может не быть в миграциях — и это НЕ повод отказывать.
        # Измерено на BWO: рабочие таблицы импорта (`TestConfig`, `TestData`,
        # `StringData`, `cellvoltagedata`) есть в живой базе `wizard_online`,
        # а миграций в корпусе нет вовсе (`db_table` пуст). Прежняя редакция в
        # этом случае отвечала «таблица не найдена», то есть проверка плана
        # записи не работала ровно там, где она и нужна: в проекте без миграций.
        live_only = False
        if trow is None and store.table_exists(self.graph, "db_live_table"):
            found_live = self.graph.execute(
                "SELECT COUNT(*) AS n FROM db_live_table"
                " WHERE rev_id = ? AND lower(table_name) = lower(?)",
                (rev, table),
            ).fetchone()
            live_only = bool(found_live and int(found_live["n"] or 0))
        if trow is None and not live_only:
            env.found = False
            # Подсказка с похожими именами: без неё агент не поймёт, опечатка это
            # или таблица вообще не разобрана из миграций.
            near = [
                str(r["table_name"])
                for r in self.graph.execute(
                    "SELECT table_name FROM db_table WHERE rev_id = ? ORDER BY table_name",
                    (rev,),
                ).fetchall()
            ]
            if store.table_exists(self.graph, "db_live_table"):
                near.extend(
                    str(r["table_name"])
                    for r in self.graph.execute(
                        "SELECT DISTINCT table_name FROM db_live_table"
                        " WHERE rev_id = ? ORDER BY table_name LIMIT ?",
                        (rev, 2000),
                    ).fetchall()
                )
            liked = util.closest_names(table, sorted(set(near)), limit=5)
            env.extra["suggest"] = ["schema", "db_schema"]
            env.extra["similar_tables"] = liked
            env.result = {
                "table": table,
                "table_found": False,
                "unknown_columns": [],
                "insert_required": [],
                "primary_key": [],
                "checked_columns": [],
                "note": "таблицы нет ни в схеме из миграций, ни в собранной живой схеме",
            }
            return env.to_dict()

        table_name = str(trow["table_name"]) if trow is not None else table
        source_name = str(trow["source"]) if trow is not None else "live"

        cols: list[dict] = []
        # Наличие DEFAULT проверяется по тексту миграции: в db_column этого
        # признака нет. Запрос идёт по text_chunk того же файла — разбор миграций
        # уже хранит определения таблиц как текст.
        #
        # P1-4: если схема построена новым индексатором, признаки (уникальность,
        # AUTO_INCREMENT, генерируемая колонка, DEFAULT) лежат в самом `db_column`,
        # и читать файл миграции не нужно. Проверка наличия колонок обязательна:
        # у корпусов, построенных раньше, их нет.
        marks_available = self._db_column_marks_available()
        extra_cols = (
            ", is_unique, auto_increment, generated_kind, has_default"
            if marks_available else ""
        )
        if trow is not None:
            for r in self.graph.execute(
                "SELECT column_name, data_type, is_nullable, column_key, ordinal"
                + extra_cols
                + " FROM db_column WHERE rev_id = ? AND table_id = ? ORDER BY ordinal",
                (rev, str(trow["table_id"])),
            ).fetchall():
                rec = dict(r)
                kind = str(rec.get("generated_kind") or "")
                has_default = (
                    bool(rec.get("has_default"))
                    if marks_available
                    else _column_has_default(rev, table_name, str(r["column_name"]))
                )
                cols.append(
                    {
                        "name": str(r["column_name"]),
                        "type": r["data_type"],
                        "nullable": bool(r["is_nullable"]),
                        "key": r["column_key"],
                        "has_default": has_default,
                        "unique": bool(rec.get("is_unique")) or str(r["column_key"] or "").upper() == "UNI",
                        "auto_increment": bool(rec.get("auto_increment")),
                        "generated": bool(kind),
                        "generated_kind": kind,
                    }
                )
        else:
            # Таблица известна только по живой базе: колонки берутся из неё же,
            # с теми же признаками (`db_marks`), что и в `db_schema`. Признаки
            # уже разобраны в `db_ops.schema`, поэтому здесь только перенос в
            # общий формат — второй разбор строки `extra` был бы вторым
            # источником правды об одном и том же.
            from . import db_ops

            live_tables = db_ops.schema(self.graph, rev, table=table, limit=5)
            live_row = live_tables[0] if live_tables else None
            if live_row is None:
                env.found = False
                env.error = "таблица есть в живой схеме, но её колонки не собраны"
                return env.to_dict()
            table_name = str(live_row.get("table_name") or table)
            for c in live_row.get("columns", []):
                cols.append(
                    {
                        "name": str(c.get("column_name")),
                        "type": c.get("data_type"),
                        "nullable": bool(c.get("nullable")),
                        "key": c.get("column_key"),
                        "has_default": bool(str(c.get("default_value") or "").strip())
                        or bool(c.get("default_expression")),
                        "unique": bool(c.get("unique")),
                        "auto_increment": bool(c.get("auto_increment")),
                        "generated": bool(c.get("generated")),
                        "generated_kind": c.get("generated_kind") or "",
                    }
                )

        existing = {c["name"].lower(): c["name"] for c in cols}
        given = _column_list(columns)

        # --- живая схема БД: генерируемые колонки, ключи и колонки вне миграций ---
        # Зачем. Миграции генерируемых колонок не описывают, а СУБД запрещает в них
        # писать: «The value specified for generated column 'String Nominal Voltage'»
        # (замер на BWO: два INSERT упали уже после написания кода). Живая схема в
        # индексе знает про GENERATED (db_live_column.extra), поэтому проверяем и её.
        live: dict[str, dict] = {}
        try:
            if (store.table_exists(self.graph, "db_live_column")
                    and store.table_exists(self.graph, "db_live_table")):
                rows = self.graph.execute(
                    "SELECT c.column_name, COALESCE(c.extra,'') AS extra,"
                    " COALESCE(c.column_key,'') AS key"
                    " FROM db_live_column c"
                    " JOIN db_live_table t ON t.rev_id = c.rev_id AND t.table_id = c.table_id"
                    " WHERE c.rev_id = ? AND lower(t.table_name) = lower(?)",
                    (rev, table_name),
                ).fetchall()
                for r in rows:
                    live[str(r["column_name"]).lower()] = {
                        "name": str(r["column_name"]),
                        "extra": str(r["extra"] or ""),
                        "key": str(r["key"] or ""),
                    }
        except Exception:  # noqa: BLE001 — живой схемы может не быть, это не отказ
            live = {}

        # Генерируемые колонки: ДВА источника, и оба обязательны.
        #   1. живая схема — СУБД прямо говорит `VIRTUAL/STORED GENERATED`;
        #   2. миграции — `GENERATED ALWAYS AS (...) VIRTUAL|STORED`.
        # Только живой схемы мало: если таблица есть в миграциях, но её нет в
        # подключённой базе (другой стенд), запрет не находился, и вставка
        # падала уже в СУБД — ровно тот дефект, ради которого проверка заведена.
        # Признак разбирается ЕДИНЫМ правилом (`db_marks`): прежняя подстрока
        # "GENERATED" ловила ещё и DEFAULT_GENERATED — измерено на живой базе:
        # 171 совпадение, из них 92 ложных.
        live_marks = {
            key: db_marks.marks(c["extra"], c["key"]) for key, c in live.items()
        }
        generated_from_live = {
            c["name"]: live_marks[key]["generated_kind"]
            for key, c in live.items() if live_marks[key]["generated"]
        }
        generated_from_migrations = {
            c["name"]: (c.get("generated_kind") or "virtual")
            for c in cols if c.get("generated")
        }
        generated_kinds = dict(generated_from_migrations)
        generated_kinds.update(generated_from_live)
        generated = sorted(generated_kinds)
        default_expression = sorted(
            c["name"] for key, c in live.items()
            if live_marks[key]["default_expression"]
        )
        generated_lower = {g.lower() for g in generated}
        generated_given = [g for g in given if g.lower() in generated_lower]
        live_only = sorted(
            c["name"] for c in live.values() if c["name"].lower() not in existing
        )
        live_keys = {
            "primary": sorted(c["name"] for c in live.values() if c["key"].upper() == "PRI"),
            "unique": sorted(c["name"] for c in live.values() if c["key"].upper() == "UNI"),
        }
        # Признаки колонок миграций: по ним отвечает и `schema`, и сообщение
        # «почему нельзя писать». Собираются только для колонок таблицы.
        columns_marks = {
            c["name"]: {
                "pk": str(c.get("key") or "").upper() == "PRI",
                "unique": bool(c.get("unique")),
                "auto_increment": bool(c.get("auto_increment")),
                "generated": bool(c.get("generated")),
                "generated_kind": c.get("generated_kind") or "",
                "has_default": bool(c.get("has_default")),
                "nullable": bool(c.get("nullable")),
            }
            for c in cols
        }
        values_mismatch = bool(values is not None and given and int(values) != len(given))
        unknown: list[dict] = []
        for name in given:
            if name.lower() not in existing:
                unknown.append({
                    "name": name,
                    "nearest": util.closest_names(name, list(existing.values()), limit=2),
                })

        # Обязательные при вставке: NOT NULL и без значения по умолчанию.
        # AUTO_INCREMENT в разборе миграций не выделяется отдельным признаком,
        # поэтому исключаются PRIMARY-колонки (их значение даёт СУБД) и колонки
        # с явным DEFAULT — иначе проверка выдавала бы ложные «обязательные»,
        # и агент перестал бы ей доверять. Замерено на DocPayments: без этого
        # правила в обязательные попадали ID и Deleted (у обоих есть DEFAULT).
        required = []
        for c in cols:
            if c["nullable"] or (c["key"] or "") == "PRI":
                continue
            if c.get("has_default"):
                continue
            # Генерируемую колонку нельзя заполнить, а AUTO_INCREMENT СУБД ведёт
            # сама: требовать их значения — значит выдавать ложное «обязательно».
            if c.get("generated") or c.get("auto_increment"):
                continue
            required.append(c["name"])
        required_missing = [
            n for n in required if n.lower() not in {g.lower() for g in given}
        ]
        primary = [c["name"] for c in cols if (c["key"] or "") == "PRI"]

        env.result = {
            "table": table_name,
            "table_found": True,
            "operation": operation,
            "checked_columns": given,
            "unknown_columns": unknown,
            "insert_required": required_missing if operation == "insert" else [],
            "all_required_columns": required,
            "primary_key": primary,
            "column_count": len(cols),
            # Источник схемы назван прямо: «миграции» и «живая база» — разные
            # степени доверия, и от них зависит, что означает пустой список
            # расхождений.
            "source": source_name,
            # Что добавляет проверка по живой схеме: в эти колонки писать нельзя,
            # эти есть в базе но не в миграциях, ключи для ON DUPLICATE KEY.
            "generated_columns": generated,
            "generated_kinds": generated_kinds,
            "generated_from_migrations": sorted(generated_from_migrations),
            "generated_from_live": sorted(generated_from_live),
            "generated_requested": generated_given,
            "live_only_columns": live_only,
            "keys_live": live_keys,
            "default_expression_columns": default_expression,
            "columns_marks": columns_marks,
            "values_count": values,
            "values_mismatch": values_mismatch,
        }
        # Результат считаем найденным только при отсутствии проблем: агент должен
        # видеть «проверка не пройдена» как отрицательный ответ, а не как данные.
        problems = bool(unknown) or bool(required_missing) or bool(generated_given)
        env.found = (problems or values_mismatch) if given else True
        # ВСЕ найденные проблемы перечисляются списком, а не одной первой:
        # замер на живой схеме `TestData` дал одновременно запись в генерируемую
        # колонку И несовпадение числа значений, а сообщение показывало только
        # первое — вторую ошибку агент увидел бы уже от СУБД.
        found_problems: list[str] = []
        if unknown:
            found_problems.append(
                "колонки отсутствуют в таблице: "
                + ", ".join(str(u["name"]) for u in unknown)
            )
        if generated_given:
            found_problems.append(
                "нельзя писать в генерируемые колонки (значение считает СУБД): "
                + ", ".join(generated_given)
            )
        if values_mismatch:
            found_problems.append(
                f"число значений ({values}) не равно числу колонок ({len(given)}): "
                f"СУБД ответит Column count doesn't match value count"
            )
        if required_missing and operation == "insert":
            found_problems.append(
                "обязательные колонки не заданы: " + ", ".join(required_missing)
            )
        env.result["problems"] = found_problems
        if found_problems:
            env.extra["problem"] = found_problems[0]
            if len(found_problems) > 1:
                env.extra["problems"] = found_problems
        return env.to_dict()

    def op_routes(self, path: str | None = None, limit: int = 200) -> dict:
        """12. Маршруты и точки входа: регистрации и ссылки разметки (P1-3).

        Реестр заполняется при индексации извлекателями PHP/HTML/JS. Вид
        точки входа назван полем `kind`: `route` — маршрут зарегистрирован
        в коде (`Route::post('/x')`), `endpoint` — файл упомянут как адрес
        (`action=`, `src=`, `fetch(...)`, серверное включение). Это разные
        степени доверия, и смешивать их в одном списке нельзя.
        """
        env = self.make_env("routes")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        if not store.table_exists(self.graph, "web_route"):
            env.found = False
            env.error = "слой маршрутов не построен (этап M2)"
            return env.to_dict()
        params: list[Any] = [rev]
        sql = "SELECT route, method, node_id, evidence_path, evidence_line FROM web_route WHERE rev_id = ?"
        if path:
            sql += " AND route LIKE ?"
            params.append(f"%{path}%")
        sql += " LIMIT ?"
        params.append(limit)
        rows = self.graph.execute(sql, tuple(params)).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["kind"] = "route" if str(item.get("method") or "").strip() else "endpoint"
            out.append(item)
        env.result = out
        env.found = bool(rows)
        env.extra["by_kind"] = _count_by(x["kind"] for x in out)
        if not rows:
            env.extra["suggest"] = ["entrypoints", "search_multi"]
            env.limits.append(
                "точек входа в реестре нет: корпус построен до появления разбора "
                "маршрутов — поможет переиндексация"
            )
        return env.to_dict()

    def op_entrypoints(self, path: str | None = None, scope: str | None = None,
                       limit: int = 200) -> dict:
        """12a. Точки входа и достижимость файлов (P1-2).

        Зачем операция. Вопрос «какие файлы реально работают, а какие лежат
        мёртвым грузом» на живых разработках задаётся первым: рядом с рабочим
        `import.pl` лежат `import1.pl`, `import2.pl`, `import_stdin.pl`, а
        рядом с `Files7.php` — шесть его копий. Раньше это выяснялось
        чтением листингов и JS вручную.

        Что считается точкой входа (виды разделены, у них разная сила):
          * `route`    — маршрут зарегистрирован в коде (`web_route`);
          * `http`     — файл читает `$_GET/$_POST/$_SERVER` (доказано ребром);
          * `endpoint` — путь файла упомянут в `action=`/`src=`/`href=`/`fetch(...)`
                         другого файла: ссылка разметки, а не вызов кода;
          * `cli`      — скрипт с shebang или из служебного каталога (`cgi-bin/`, `bin/`).

        При `path` ответ дополняется разбором ОДНОГО файла: точка ли он входа,
        достижим ли от точек входа, кто на него ссылается и есть ли ссылки
        в тексте (литеральные упоминания пути).
        """
        env = self.make_env("entrypoints")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        kn = analysis.knowledge(self.graph, self.lexvec.conn, rev, with_entrypoints=True,
                                root=self.cfg.root)

        items = []
        for p in sorted(kn.entrypoints):
            if scope and not (p == scope.rstrip("/") or p.startswith(scope.rstrip("/") + "/")):
                continue
            refs = kn.entrypoints[p]
            items.append({
                "path": p,
                "kinds": sorted({r.kind for r in refs}),
                "reachable": p in kn.reachable,
                "incoming_refs": len(kn.incoming(p)),
                "lang": kn.files.get(p).lang if p in kn.files else "",
                "evidence": [
                    {"path": r.path, "line": r.line, "kind": r.kind, "text": r.text}
                    for r in refs[:5]
                ],
            })
        result: dict = {
            "scope": scope or "весь корпус",
            "entrypoints": items[:limit],
            "entrypoints_total": len(items),
            "files_total": len(kn.files),
            "reachable_total": len(kn.reachable),
            "by_kind": _count_by(r.kind for refs in kn.entrypoints.values() for r in refs),
            "notes": kn.notes,
        }

        target = (path or "").strip()
        if target:
            norm = util.to_posix(target).strip("/")
            if norm not in kn.files:
                result["target"] = {"path": norm, "in_files": False,
                                    "reason": "файла нет в индексе ревизии"}
            else:
                refs = kn.incoming(norm)
                literal = analysis.literal_refs(
                    self.lexvec.conn, self.graph, rev, [norm]
                ).get(norm, [])
                result["target"] = {
                    "path": norm,
                    "in_files": True,
                    "is_entrypoint": kn.is_entrypoint(norm),
                    "entrypoint_kinds": sorted({r.kind for r in kn.entrypoints.get(norm, [])}),
                    "reachable": norm in kn.reachable,
                    "incoming_refs": len(refs),
                    "referenced_by_code": [
                        {"path": r.path, "line": r.line, "kind": r.kind, "text": r.text}
                        for r in refs[:20]
                    ],
                    "referenced_by_text": [
                        {"path": r.path, "line": r.line, "kind": r.kind, "text": r.text}
                        for r in literal[:20]
                    ],
                    "verdict": _activity_verdict(kn, norm),
                }
        env.result = result
        # Этап 10: у достижимости свой вид доказательства — РЕБРО графа, а не
        # текст. Он и называется: `referenced_by_code` — рёбра, `referenced_by_text`
        # — литеральное упоминание. Смешивать их нельзя: «упомянут в тексте» не
        # значит «вызывается».
        env.extra["evidence"] = {
            "applies_to_calls": False,
            "note": ("достижимость считается по рёбрам графа (calls/imports/"
                     "contains), порог достоверности к ней не применяется; "
                     "`referenced_by_code` — связи графа, `referenced_by_text` — "
                     "литеральные упоминания пути: это разные виды доказательства"),
        }
        env.found = bool(items) or bool(result.get("target", {}).get("in_files"))
        if not env.found:
            env.extra["suggest"] = ["repo_map", "duplicates", "dead_code"]
        self.attach_stale(env, list(kn.entrypoints)[:200])
        return env.to_dict()

    def op_duplicates(self, scope: str | None = None, limit: int = 100) -> dict:
        """12b. Копии файлов: группы «одно имя с номерами» и байт-идентичные (P1-2).

        Зачем операция. `Files.php` … `Files7.php` и `import.pl` /
        `import1.pl` / `import2.pl` — это копии, разошедшиеся правками.
        Штатное схлопывание дублей (`dedupe.py`) их не видит: оно сравнивает
        sha256 и служит контрольной сумме корпуса, а не ответу человеку.
        Здесь группы строятся по ИМЕНИ и подтверждаются сходством текста,
        а главный файл выбирается по фактам: точка входа → достижимость →
        число входящих ссылок → путь.

        Поле `evidence` у группы — это и есть доказательство активности:
        ссылки кода (`include`) и упоминания пути в разметке/скриптах
        (`BWO_FILES_ENDPOINT = 'php/Wizard/Files7.php'`) с адресом `path:line`.
        """
        env = self.make_env("duplicates")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        data = analysis.duplicates_report(self.graph, self.lexvec.conn, rev,
                                          scope=scope, limit=limit, root=self.cfg.root)
        env.result = data
        env.found = bool(data["groups"])
        if not env.found:
            env.extra["suggest"] = ["search", "repo_map"]
            env.limits.append(
                "групп копий не найдено: либо копий нет, либо фильтр scope их отсёк"
            )
        env.extra["groups_total"] = data["groups_total"]
        env.extra["files_checked"] = data["files_checked"]
        self.attach_stale(env, [g["primary"] for g in data["groups"]])
        return env.to_dict()

    def op_dead_code(self, scope: str | None = None, limit: int = 200,
                     full: bool = False) -> dict:
        """12c. Файлы и подпрограммы без ссылок и вне достижимости (P1-2).

        Приговор выносится только при совпадении ДВУХ независимых проверок:
        нет входящих рёбер в графе И нет литерального упоминания пути в
        тексте других файлов. Файлы, которые сами являются точками входа
        (скрипт с shebang), мёртвыми не объявляются: это рабочий сценарий
        запуска, у которого входящих ссылок и не должно быть.

        dead-code-precision-compact (24.12.2026): кандидаты делятся по
        уверенности (dead / possibly_dead / alive). Файл, на СИМВОЛЫ которого
        есть входящие рёбра из других файлов, — alive и в мёртвые не попадает;
        partial-класс без таких рёбер — possibly_dead с причиной. По умолчанию
        ответ компактный: счётчики по уверенности + первые кандидаты с
        path:line, остальное — `full=True` (CLI `--full`) и `limit`.
        В ответе назван запрос, которым получен список (`query`).

        В ответе есть `refuted` — кандидаты, оправданные найденной ссылкой.
        Это не мусор: именно он показывает, что проверка не выдумывает
        вердикт, а снимает его по факту.
        """
        env = self.make_env("dead_code")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        data = analysis.dead_code_report(self.graph, self.lexvec.conn, rev,
                                         scope=scope, limit=limit, root=self.cfg.root)
        # Файл, у которого остались НЕПРИВЯЗАННЫЕ вызовы, не может быть объявлен
        # мёртвым: «связи нет» и «связь не построена» — разные факты, и второй
        # не доказывает первый. Такие файлы уходят в `unproven` с именами
        # неразрешённых вызовов.
        unresolved: dict[str, list[str]] = {}
        for path, name in self.graph.execute(
                "SELECT n2.path, n1.name FROM edge e"
                " JOIN node n1 ON n1.rev_id = e.rev_id AND n1.node_id = e.dst"
                " JOIN node n2 ON n2.rev_id = e.rev_id AND n2.node_id = e.src"
                " WHERE e.rev_id = ? AND e.evidence_kind = 'external_call'"
                " AND n1.kind = 'external' AND n2.path IS NOT NULL",
                (rev,)):
            unresolved.setdefault(str(path), []).append(str(name))
        unproven = [item for item in data["files"] if item["path"] in unresolved]
        if unproven:
            data["files"] = [item for item in data["files"] if item["path"] not in unresolved]
            data["unproven"] = [
                {"path": item["path"], "unresolved_calls": sorted(set(
                    unresolved[item["path"]]))[:10],
                 "reason": ("есть вызовы, не привязанные к определению: файл может "
                            "быть живым, а связь — не построенной")}
                for item in unproven
            ]
        else:
            data["unproven"] = []

        files_all = list(data["files"])
        possibly_all = list(data.get("possibly_dead_files") or [])
        alive_all = list(data.get("alive_files") or [])
        sym_dead_all = list(data.get("symbols") or [])
        sym_poss_all = list(data.get("possibly_dead_symbols") or [])
        refuted_all = list(data.get("refuted") or [])
        unproven_all = list(data.get("unproven") or [])
        counts = {
            "dead_files": len(files_all),
            "possibly_dead_files": int(data.get("possibly_dead_files_total")
                                       if data.get("possibly_dead_files_total") is not None
                                       else len(possibly_all)),
            "alive_files": int(data.get("alive_files_total")
                               if data.get("alive_files_total") is not None
                               else len(alive_all)),
            "dead_symbols": int(data.get("symbols_dead_total")
                                if data.get("symbols_dead_total") is not None
                                else len(sym_dead_all)),
            "possibly_dead_symbols": int(data.get("possibly_dead_symbols_total")
                                         if data.get("possibly_dead_symbols_total") is not None
                                         else len(sym_poss_all)),
            "unproven_files": len(unproven_all),
            "refuted_files": int(data.get("refuted_total")
                                 if data.get("refuted_total") is not None
                                 else len(refuted_all)),
        }
        query_info = {"op": "dead_code", "scope": scope, "limit": int(limit),
                      "full": bool(full), "mode": "full" if full else "compact",
                      "rev": rev}
        env.extra["query"] = query_info
        env.extra["candidates"] = data["files_candidates"]
        env.extra["checked"] = data["files_checked"]
        # Этап 10: вердикт «мёртвый код» строится на ДВУХ независимых проверках,
        # и вид доказательства у них разный. Без этого поля ответ читается как
        # «связей нет» без указания, что именно проверялось.
        env.extra["evidence"] = {
            "applies_to_calls": False,
            "checks": ["входящие рёбра графа", "литеральное упоминание пути в тексте",
                       "входящие связи на символы файла из других файлов",
                       "partial-класс в объявлении"],
            "note": ("вердикт выносится только при совпадении двух проверок и "
                     "отсутствии связей на символы файла; вид доказательства "
                     "вызова (CPG/имя) к нему не применяется — здесь проверяется "
                     "наличие ЛЮБОЙ входящей связи и упоминания"),
        }
        if full:
            result = {
                "scope": data["scope"],
                "confidence": counts,
                "files": files_all,
                "possibly_dead": possibly_all,
                "alive": alive_all,
                "symbols": sym_dead_all,
                "possibly_dead_symbols": sym_poss_all,
                "refuted": refuted_all,
                "unproven": unproven_all,
                "files_candidates": data["files_candidates"],
                "files_checked": data["files_checked"],
                "files_not_checked": data["files_not_checked"],
                "entrypoints": data["entrypoints"],
                "reachable_files": data["reachable_files"],
                "notes": data["notes"],
            }
        else:
            # Компактный ответ: счётчики по уверенности и первые кандидаты с
            # path:line. Остальное — `--full`/`--limit`. Списки режутся, чтобы
            # ответ не вернулся к 54 226 символам.
            compact_files = [
                {"path": f["path"], "lines": f.get("lines", 0),
                 "confidence": "dead", "reason": f["reason"]}
                for f in files_all[:10]
            ]
            compact_possible = []
            for f in possibly_all[:5]:
                others = f.get("other_files") or []
                classes = ", ".join(f.get("classes") or [])
                compact_possible.append({
                    "path": f["path"], "confidence": "possibly_dead",
                    "reason": (
                        f"partial-класс {classes}: "
                        + (f"{len(others) + 1} файл(ов)" if others
                           else "partial-модификатор")
                        + "; связей на символы нет — неполный граф смерть не доказывает"),
                })
            compact_alive = [
                {"path": f["path"], "confidence": "alive",
                 "incoming_edges": f.get("incoming_edges"),
                 "incoming_files": len(f.get("incoming_files") or []),
                 "reason": (
                     f"входящие связи на символы файла из других файлов: "
                     f"{f.get('incoming_edges')} рёбер, "
                     f"{len(f.get('incoming_files') or [])} файл(ов)")}
                for f in alive_all[:3]
            ]
            compact_symbols = [
                f"{s['path']}:{s.get('line', 0)} {s['name']} ({s.get('kind', 'symbol')})"
                for s in sym_dead_all[:max(0, int(limit))]
            ]
            compact_refuted = [{"path": r["path"]} for r in refuted_all[:3]]
            compact_unproven = [
                {"path": u["path"],
                 "unresolved_calls": (u.get("unresolved_calls") or [])[:2],
                 "reason": "есть непривязанные вызовы — мёртвым не объявлен"}
                for u in unproven_all[:3]
            ]
            result = {
                "scope": data["scope"],
                "confidence": counts,
                "files": compact_files,
                "possibly_dead": compact_possible,
                "alive": compact_alive,
                "symbols": compact_symbols,
                "refuted": compact_refuted,
                "refuted_total": counts["refuted_files"],
                "unproven": compact_unproven,
                "unproven_total": counts["unproven_files"],
                "files_candidates": data["files_candidates"],
                "files_checked": data["files_checked"],
                "files_not_checked": data["files_not_checked"],
                "entrypoints": data["entrypoints"],
                "reachable_files": data["reachable_files"],
                "notes": data["notes"],
            }
            if len(files_all) > 10:
                result["files_more"] = len(files_all) - 10
            if counts["possibly_dead_files"] > len(compact_possible):
                result["possibly_dead_more"] = (counts["possibly_dead_files"]
                                                - len(compact_possible))
            if counts["alive_files"] > len(compact_alive):
                result["alive_more"] = counts["alive_files"] - len(compact_alive)
            if counts["dead_symbols"] > len(compact_symbols):
                result["symbols_more"] = counts["dead_symbols"] - len(compact_symbols)
            if len(refuted_all) > 3:
                result["refuted_more"] = len(refuted_all) - 3
            if len(unproven_all) > 3:
                result["unproven_more"] = len(unproven_all) - 3
        env.result = result
        env.found = bool(files_all) or bool(sym_dead_all) or bool(possibly_all)
        if data.get("unproven"):
            env.limits.append(
                f"файлов с непривязанными вызовами: {len(data['unproven'])} — "
                "мёртвыми они НЕ объявлены: отсутствие связи не доказано"
            )
            env.extra["unproven_count"] = len(data["unproven"])
        if data["files_not_checked"]:
            env.limits.append(
                f"проверено {data['files_checked']} из {data['files_candidates']} кандидатов: "
                "остальные не осмотрены (увеличьте limit или сузьте scope)"
            )
        if not full:
            env.limits.append("ответ компактный: полные записи — --full, больше — --limit")
        if not env.found:
            env.extra["suggest"] = ["entrypoints", "duplicates"]
            env.extra["note"] = (
                "мёртвого кода не найдено: у всех файлов есть входящие ссылки "
                "либо они достижимы из точек входа"
            )
        self.attach_stale(env, [f["path"] for f in files_all][:200])
        return env.to_dict()


    def op_drift_ack(self, entry_ids: list[int], note: str | None = None, by_whom: str = "agent") -> dict:
        """15. Признание дельт: дописывание ack, БЕЗ удаления записи (ФТ-36)."""
        env = self.make_env("drift_ack")
        done = []
        for eid in entry_ids:
            row = self.control.conn.execute(
                "SELECT id FROM drift_entry WHERE id = ?", (eid,)
            ).fetchone()
            if row is None:
                continue
            payload = util.dumps({"by": by_whom, "ts": util.now_iso(), "note": note})
            self.control.conn.execute(
                "UPDATE drift_entry SET ack = ? WHERE id = ?", (payload, eid)
            )
            self.control.conn.execute(
                "INSERT INTO ack(drift_entry_id, by_whom, ts, note) VALUES(?, ?, ?, ?)",
                (eid, by_whom, util.now_iso(), note),
            )
            done.append(eid)
        self.control.conn.commit()
        env.result = {"acked": done, "requested": entry_ids}
        env.extra["note"] = "записи журнала не удаляются: ack только дописывается"
        return env.to_dict()

    def op_calibrate(self, kind: str = "confidence", samples: dict | None = None) -> dict:
        """17. Калибровка порогов (ФТ-11 ТЗ)."""
        env = self.make_env("calibrate")
        if kind == "confidence":
            params = samples or self.cfg.raw.get("confidence", {})
            note = "стартовые значения из архитектуры §5.2"
        else:
            params = samples or {}
            note = "пользовательская калибровка"
        n = int((samples or {}).get("sample_size", 0)) if isinstance(samples, dict) else 0
        self.control.conn.execute(
            "INSERT INTO calibration(created_at, kind, params, sample_size, note) VALUES(?,?,?,?,?)",
            (util.now_iso(), kind, util.dumps(params), n, note),
        )
        self.control.conn.commit()
        env.result = {"kind": kind, "params": params, "sample_size": n, "note": note}
        env.limits.append(
            "пороги требуют калибровки на ~20 размеченных примерах: в литературе разброс в 3 раза"
        )
        return env.to_dict()

    # ---------------- внутреннее ----------------

    def _resolve_entry_ids(self, rev: str, raws: list[str]) -> tuple[
        list[tuple[str, int, int, str | None]], list[str], int, int
    ]:
        """Разрешить идентификаторы хита поиска (node_id и/или chunk_id) в спаны.

        Зачем. Хит `search` отдаёт `node_id` и `chunk_id`, но ДО этой правки их
        нельзя было передать никуда: `code --entry-ids <node_id>` отвечал
        «нужен параметр fqn или path», и агент шёл искать файл заново — то есть
        двухшаговая схема была двухшаговой только формально.

        Порядок разрешения и его границы:
        * сначала `node_id` — по таблице узлов (даёт точный путь и границы);
        * затем `chunk_id` — по таблице чанков (есть только при `source_kind`
          символ/файл; у чанков без узла путь есть, а имени нет);
        * что не разрешилось — возвращается списком, а не выбрасывается молча:
          агент должен видеть, что именно не найдено.
        """
        spans: list[tuple[str, int, int, str | None]] = []
        unresolved: list[str] = []
        via_node = 0
        via_chunk = 0
        seen: set[tuple[str, int, int]] = set()
        for raw in raws:
            ident = str(raw).strip()
            if not ident:
                continue
            # 1) node_id из графа (даёт точный путь, границы и имя)
            row = self.graph.execute(
                """SELECT path, start_line, end_line, COALESCE(fqn, name) AS label
                   FROM node WHERE rev_id = ? AND node_id = ?""",
                (rev, ident),
            ).fetchone()
            if row is not None and row["path"] is not None:
                key = (str(row["path"]), int(row["start_line"]), int(row["end_line"]))
                if key not in seen:
                    seen.add(key)
                    spans.append((key[0], key[1], key[2], row["label"]))
                via_node += 1
                continue
            # 2) chunk_id из хранилища чанков. Колонки chunk_id НЕТ в таблице node
            # (DDL store.py:122-131: rev_id, node_id, kind, name, fqn, path, ...),
            # а прежняя редакция делала по ней запрос к графу — сервер отвечал
            # OperationalError «no such column», то есть адресация по chunk_id
            # падала вместо разрешения. Такой идентификатор ищется там, где он
            # действительно есть: в chunk_map и chunk_text.
            cm = self.lexvec.conn.execute(
                """SELECT path, start_line, end_line FROM chunk_map
                   WHERE rev_id = ? AND chunk_id = ?""",
                (rev, ident),
            ).fetchone()
            if cm is not None and cm["path"] is not None:
                cstart = int(cm["start_line"] or 1)
                cend = int(cm["end_line"] or 0)
                if cend >= cstart:
                    key = (str(cm["path"]), cstart, cend)
                    if key not in seen:
                        seen.add(key)
                        spans.append((key[0], key[1], key[2], None))
                via_chunk += 1
                continue
            # 3) node_id, но без пути (например внешний узел) — не адресуемо
            unresolved.append(ident)
        return spans, unresolved, via_node, via_chunk

    def _config_hint(self) -> str:
        """Подсказка пути к конфигу для текста отказа: он есть у фасада всегда.

        Нужна, чтобы совет в отказе был ГОТОВОЙ командой, а не «сделайте что-то
        подходящее»: агент не обязан угадывать путь к конфигу корпуса.
        """
        path = getattr(self.cfg, "config_path", None)
        return util.to_posix(path) if path else ""

    def _no_index(self, env: Envelope) -> dict:
        """Отказ «индекса нет» — с одной командой и признаком возможности.

        Формулировка одна на весь продукт (`util.next_action`): прежде текст был
        зашит здесь, и другой отказ того же вида говорил иначе.
        """
        env.found = False
        advice = util.next_action(env.op, self._config_hint(), kind="no_index")
        # Совет читается через `.get`: неполный совет не имеет права превратить
        # отказ в трассировку (это ловится подсадкой в наборе).
        action = str(advice.get("action") or "")
        env.error = ("индекс не создан: " + action if action
                     else "индекс не создан: у корпуса нет действующей ревизии")
        env.extra["next_action"] = advice
        return env.to_dict()

    def _coverage(self, rev: str) -> dict:
        rows = self.graph.execute(
            "SELECT metric, value, note FROM coverage WHERE rev_id = ?", (rev,)
        ).fetchall()
        return {str(r["metric"]): r["value"] for r in rows}

    def _parse_health(self, rev: str, cov: dict) -> dict:
        """Сколько файлов не разобрано и по какой причине — по состоянию ревизии.

        Зачем отдельный раздел. Молчание — измеренный дефект (03.12.2026):
        `ensure` говорил «успех», а 710 файлов из 958 не разобрались, и
        причина лежала в `file.parse_note`, куда никто не смотрел. Тонкий
        индекс нельзя было отличить от нормального. Сам разбор — в
        `indexer.parse_health`, один на всех потребителей.
        """
        from .indexer import parse_health

        return parse_health(self.graph, rev, cov)

    def _table_names(self, rev: str) -> set[str]:
        if not store.table_exists(self.graph, "db_table"):
            return set()
        try:
            rows = self.graph.execute(
                "SELECT table_name FROM db_table WHERE rev_id = ?", (rev,)
            ).fetchall()
            return {str(r["table_name"]).lower() for r in rows}
        except sqlite3.Error:
            return set()

    def _symbol_rows(self, rev: str, name: str, path: str | None, limit: int) -> list[dict]:
        """Поиск символа: сначала точное fqn, затем по имени, затем по вхождению.

        ПОРЯДОК ВАЖЕН, и это измеренный дефект. У имени может быть ДВА узла:
        реальное определение (`path` заполнен) и внешняя заглушка
        (`kind='external'`, `path` пуст) — её создаёт разрешение вызовов для
        целей вне корпуса. Сортировка по `COALESCE(path,'')` ставила заглушку
        ПЕРВОЙ (пустая строка меньше любого пути), а `callers`, `callees`,
        `impact` и `slice` берут `rows[0]`: замер 14.10.2026 — `callers` для
        `cross_check` отвечал «связей 0», потому что работал по заглушке
        `python:cross_check`, у которой рёбер нет вовсе. Теперь реальные
        определения идут первыми, заглушки — последними.
        """
        order = ("ORDER BY CASE WHEN kind = 'external' OR path IS NULL OR path = ''"
                 " THEN 1 ELSE 0 END, COALESCE(path, ''), start_line")
        exact = self.graph.execute(
            """SELECT node_id, kind, name, fqn, path, start_line, end_line, signature, props
               FROM node WHERE rev_id = ? AND (fqn = ? OR (name = ? AND kind <> 'file'))
               """ + order + " LIMIT ?",
            (rev, name, name, limit),
        ).fetchall()
        if not exact and "::" in name:
            cls, meth = name.split("::", 1)
            exact = self.graph.execute(
                """SELECT node_id, kind, name, fqn, path, start_line, end_line, signature, props
                   FROM node WHERE rev_id = ? AND fqn LIKE ? AND name = ?
                   """ + order + " LIMIT ?",
                (rev, f"%{cls}%", meth, limit),
            ).fetchall()
        # Поиск по имени класса без метода: "Config" → сам класс
        if not exact and "::" not in name:
            exact = self.graph.execute(
                """SELECT node_id, kind, name, fqn, path, start_line, end_line, signature, props
                   FROM node WHERE rev_id = ? AND name = ?
                     AND kind IN ('class','interface','trait','enum','property','constant')
                   """ + order + " LIMIT ?",
                (rev, name, limit),
            ).fetchall()
        if not exact and path:
            exact = self.graph.execute(
                """SELECT node_id, kind, name, fqn, path, start_line, end_line, signature, props
                   FROM node WHERE rev_id = ? AND path = ? AND name = ?
                   """ + order + " LIMIT ?",
                (rev, util.to_posix(path), name, limit),
            ).fetchall()
        if not exact:
            exact = self.graph.execute(
                """SELECT node_id, kind, name, fqn, path, start_line, end_line, signature, props
                   FROM node WHERE rev_id = ? AND fqn LIKE ?
                   ORDER BY CASE WHEN kind = 'external' OR path IS NULL OR path = ''
                   THEN 1 ELSE 0 END, LENGTH(COALESCE(fqn, '')) LIMIT ?""",
                (rev, f"%{name}%", limit),
            ).fetchall()
        out = []
        for r in exact:
            item = dict(r)
            try:
                item["props"] = util.loads(item["props"]) if item["props"] else {}
            except Exception:
                item["props"] = {}
            # U3: машинный список параметров поднимается из props на верхний уровень
            # ответа: агенту нужны типы и порядок аргументов, а не вложенность.
            params = (item["props"] or {}).get("signature_params")
            if params is not None:
                item["signature_params"] = params
                item["signature_truncated"] = bool(
                    (item["props"] or {}).get("signature_truncated")
                )
            elif item.get("kind") in ("function", "method"):
                # Функция без параметров и без признака обрезки — это норма,
                # но об этом надо сказать явно, чтобы отсутствие поля не читалось
                # как «индекс не смог разобрать».
                item["signature_params"] = []
                item["signature_truncated"] = False
            out.append(item)
        return out

    def _graph_walk(self, fqn: str, depth: int, hard_only: bool, op: str, limit: int,
                    answer: bool = False, min_confidence: float | None = None) -> dict:
        env = self.make_env(op)
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        rows = self._symbol_rows(rev, fqn, None, 3)
        if not rows:
            env.found = False
            env.error = f"символ не найден: {fqn}"
            env.extra["suggest"] = ["symbol", "search"]
            self._attach_coverage(env, rev)
            return env.to_dict()
        reverse = op == "callers"
        threshold = edge_floor(min_confidence)
        steps = self._bfs(rev, [rows[0]["node_id"]], max(1, depth), reverse=reverse,
                          limit=limit, threshold=threshold)
        # первый уровень — сама цель, исключаем её из результата
        steps = [s for s in steps if s["node_id"] != rows[0]["node_id"]]
        # Порог достоверности применяется ВТОРОЙ раз — на выходе операции, а не
        # только в SQL обхода. Это защита от того, что порог останется в одной
        # строке SQL и разойдётся между операциями; правило берётся из одного
        # места (_edge_passes_floor), поэтому расхождения быть не может.
        steps = [
            s for s in steps
            if _edge_passes_floor(s.get("provenance"), s.get("confidence"), threshold)
        ]
        if hard_only:
            steps = [s for s in steps if s["provenance"] == "stated"]
        below_floor = self._count_below_floor(rev, rows[0]["node_id"], reverse, threshold)
        # Правило отсечения называется ВСЕГДА (этап 10). Раньше строка появлялась
        # только при пустом ответе, и при непустом агент не знал, что часть
        # связей отсечена: «связей 3» читалось как «связей всего 3».
        env.limits.append(floor_note(threshold, below_floor))
        # Вызовы по имени, не привязанные к определению: только для `callers`
        # (вопрос «кто меня зовёт» — единственный, где это меняет ответ).
        name_links = (
            self._unresolved_name_links(rev, str(rows[0].get("name") or ""))
            if reverse else []
        )
        env.result = {
            "target": rows[0]["fqn"],
            "direction": "кто вызывает" if reverse else "кого вызывает",
            "depth": depth,
            "items": steps,
            "count": len(steps),
            "stated": sum(1 for s in steps if s["provenance"] == "stated"),
            "derived": sum(1 for s in steps if s["provenance"] == "derived"),
            # Порог назван в ответе: агент, не увидевший знакомого ребра, обязан
            # иметь возможность отличить «связи нет» от «связь отсечена порогом».
            "confidence_floor": threshold,
            # Источник значения: «по умолчанию» и «задано вызовом» — разные
            # состояния, и ответ обязан их различать (этап 10).
            "confidence_floor_source": ("default" if threshold == MIN_EDGE_CONFIDENCE
                                        else "min_confidence"),
            # Сколько связей отсечено ПОРОГОМ: без этого числа «связей 0»
            # читается как «никто не вызывает», хотя связь в графе есть, но
            # помечена как вывод (например `calls_heuristic` 0.4). Измерено
            # 14.10.2026: `callers cross_check` отвечал «связей 0» при живой
            # связи `op_db_cross → cross_check` достоверности 0.4.
            "below_confidence_floor": below_floor,
            # Вызовы, адресованные ИМЕНИ, но не привязанные к ЭТОМУ определению
            # (межфайловое разрешение по имени намеренно не делается).
            "name_links": name_links,
            "name_links_count": len(name_links),
            # Этап 8: «связей 40» без этой сводки читается как «40 доказанных
            # связей». Замер 30.10.2026: выведённых по имени среди рёбер вызова
            # 77,8 %, поэтому доля называется в каждом ответе.
            "evidence": evidence_mod.summarize(steps),
        }
        # W5: доказан ли ответ. Замер 30.11.2026: `stated=0`, `derived=20` в одном
        # ответе читались как «вызывают 20 мест». Теперь шапка называет
        # `proven`/`cpg`, а строки `stated` и `derived` разделены — построить
        # утверждение на выводе по имени нельзя без явного решения агента.
        verdict = callers_verdict(
            env.result["stated"], env.result["derived"],
            cpg_used=self.capability_joern_used(),
            name_links=len(name_links),
        )
        env.result.update(verdict)
        env.extra["proven"] = verdict["proven"]
        env.extra["cpg"] = verdict["cpg"]
        if not verdict["proven"]:
            env.limits.append(verdict["proven_reason"])
        env.found = bool(steps)
        ev = env.result["evidence"]
        if ev["derived"]:
            env.limits.append(
                f"вид доказательства связей: подтверждено CPG {ev['confirmed']}, "
                f"выведено {ev['derived']} из {ev['total']} "
                f"({ev['derived_share'] * 100:.1f} %) — выведенная связь не "
                f"является доказательством, её нельзя называть подтверждённой"
            )
        # Этап 11: внешние вызовы называются отдельно. Замер rev-0986: 55 632
        # ребра с видом «выведено по имени» вели в узлы `external` (`print`,
        # `get`, `len`), то есть доля «выводов» описывала вызовы библиотек, а не
        # догадки про код проекта. Смешать их — соврать в обе стороны: и про
        # точность графа, и про долю внешних зависимостей.
        external_hits = sum(int(c["count"]) for c in ev["counts"]
                            if c["evidence_kind"] == "external_call")
        if external_hits:
            env.limits.append(
                f"связей с внешними символами: {external_hits} — цели в корпусе "
                f"нет (встроенная функция или библиотека); это не вывод по имени "
                f"о коде проекта")
        if name_links:
            env.limits.append(
                f"вызовов по имени без доказанной привязки к этому определению: "
                f"{len(name_links)} — они в списке `name_links` с достоверностью "
                f"0.4; пустой `count` означает «связь не доказана», а не "
                f"«вызовов нет»"
            )
        if not env.found:
            env.extra["suggest"] = ["search", "live_read"]
            env.limits.append("связи не найдены: возможен динамический вызов вне статического анализа")

        self.attach_stale(env, [s["path"] for s in steps if s.get("path")])
        if answer:
            verb = "Вызывают" if reverse else "Вызывает"
            # Этап 8: в ответе-словами называется ВИД ДОКАЗАТЕЛЬСТВА, а не
            # происхождение: `stated` читалось как «доказано», хотя это могла
            # быть привязка по имени.
            items = [
                {"path": s.get("path"), "line": s.get("start_line"),
                 "name": f"{s.get('name')} ({s.get('evidence_kind')})"}
                for s in steps
            ]
            notes = [floor_note(threshold, below_floor)]
            if ev["total"]:
                notes.append(
                    f"подтверждено CPG {ev['confirmed']}, выведено {ev['derived']} "
                    f"из {ev['total']} — вывод не является доказательством"
                )
            if name_links:
                for link in name_links[:3]:
                    items.append({"path": link["path"], "line": link["line"],
                                  "name": f"по имени (не доказано): {link['caller']}"})
                notes.append(
                    f"вызовов по имени без доказанной привязки: {len(name_links)} — "
                    f"они показаны как «по имени (не доказано)», достоверность 0.4"
                )
            if below_floor:
                notes.append(
                    f"ниже порога отсечено связей: {below_floor} — в графе они есть, "
                    f"но помечены как вывод, а не факт; смотрите результат без "
                    f"`answer=true`, поле `below_confidence_floor`"
                )
            self._answer_mode(
                env, f"{verb} `{rows[0]['fqn']}`: связей {len(steps)}", items,
                notes=notes,
            )
        self._attach_coverage(env, rev)
        return env.to_dict()

    def _unresolved_name_links(self, rev: str, name: str, *, limit: int = 20) -> list[dict]:
        """Вызовы, адресованные ИМЕНИ символа и не привязанные к его определению.

        Зачем отдельный список. Разрешение внешних имён привязывает вызов к
        определению только при совпадении имени И файла: замер журнала
        индексации собственного корпуса — «по имени и файлу 1458, по имени без
        файла 0, не разрешено 14 365». Значит вызов из ДРУГОГО файла остаётся
        заглушкой `@ext:` с именем символа, у которой `path` пуст, и `callers`
        отвечает «связей 0» — хотя вызов в коде ЕСТЬ.

        Выдумывать связь из этого нельзя (по имени без файла легко попасть в
        одноимённую функцию другого класса — ловушка 11), поэтому такие вызовы
        отдаются ОТДЕЛЬНЫМ списком с достоверностью вывода и названной границей:
        «вызов по имени есть, привязка к определению не доказана». Агент видит
        и число, и место, и решает сам.
        """
        try:
            rows = self.graph.execute(
                """SELECT e.src, e.evidence_path, e.evidence_line,
                          caller.fqn AS caller_fqn, caller.path AS caller_path,
                          caller.start_line AS caller_line
                     FROM node ext
                     JOIN edge e ON e.rev_id = ext.rev_id AND e.dst = ext.node_id
                     LEFT JOIN node caller
                       ON caller.rev_id = e.rev_id AND caller.node_id = e.src
                    WHERE ext.rev_id = ? AND ext.kind = 'external' AND ext.name = ?
                      AND e.kind LIKE 'calls%'
                    ORDER BY e.evidence_path, e.evidence_line LIMIT ?""",
                (rev, name, limit),
            ).fetchall()
        except Exception:
            return []
        out: list[dict] = []
        seen: set[tuple] = set()
        for r in rows:
            key = (str(r["evidence_path"]), int(r["evidence_line"] or 0))
            if key in seen:
                continue
            seen.add(key)
            out.append({
                "caller": str(r["caller_fqn"] or r["src"]),
                "path": str(r["caller_path"] or r["evidence_path"] or ""),
                "line": int(r["caller_line"] or r["evidence_line"] or 0),
                "evidence": f"{r['evidence_path']}:{r['evidence_line']}",
                "provenance": "derived",
                "confidence": 0.4,
                # Этап 8: такие вызовы по определению вывод — имени без места
                # в привязке недостаточно.
                "evidence_kind": "name_inference",
                "evidence_label": evidence_mod.label("name_inference"),
                "why": ("вызов назвал это имя, но привязка к определению не "
                        "доказана: разрешение идёт по имени И файлу"),
            })
        return out

    def _count_below_floor(self, rev: str, node_id: str, reverse: bool,
                           threshold: float | None = None) -> int:
        """Сколько связей узла отсечено ПОРОГОМ достоверности.

        Зачем отдельный запрос: обход (`_bfs`) отсекает слабые рёбра внутри SQL,
        поэтому в результате их уже нет и посчитать «сколько потеряно» по нему
        нельзя. Без этого числа ответ «связей 0» читается как «никто не
        вызывает», хотя связь в графе есть — она лишь помечена как вывод.
        Измерено 14.10.2026: `callers cross_check` отвечал «связей 0» при живой
        связи `op_db_cross → cross_check` достоверности 0.4.
        """
        column = "dst" if reverse else "src"
        neighbor = "src" if reverse else "dst"
        try:
            row = self.graph.execute(
                f"SELECT COUNT(DISTINCT {neighbor}) AS n FROM edge"
                f" WHERE rev_id = ? AND {column} = ?"
                f" AND NOT (provenance = 'stated' OR COALESCE(confidence, 0) >= ?)",
                (rev, node_id, edge_floor(threshold)),
            ).fetchone()
            return int(row["n"] or 0) if row else 0
        except Exception:
            return 0

    def _edge_evidence_column(self) -> bool:
        """Есть ли в схеме графа колонка вида доказательства (этап 8).

        Зачем проверка. Хранилище, построенное до этапа 8, и самодельная схема
        в проверках колонки `evidence_kind` не имеют. Если читать её напрямую,
        ответ падает с `no such column` — ровно это поймал `tests/test_mcp.py`
        на фикстурном корпусе. Тогда читатели подставляют пустое значение, а вид
        восстанавливается по полям ребра: та же обратная совместимость, что и в
        `store._migrate_graph`, только без записи в чужую базу.

        Результат запоминается: `PRAGMA` на каждый обход графа — лишний запрос в
        горячем пути.
        """
        cached = getattr(self, "_edge_evidence_col", None)
        if cached is not None:
            return bool(cached)
        has = False
        try:
            rows = self.graph.execute("PRAGMA table_info(edge)").fetchall()
            has = any(str(r[1]) == "evidence_kind" for r in rows)
        except Exception:  # noqa: BLE001 — схема не имеет права ломать ответ
            has = False
        self._edge_evidence_col = has
        return has

    def _bfs(self, rev: str, roots: list[str], depth: int, reverse: bool, limit: int,
             threshold: float | None = None) -> list[dict]:
        """Обход графа в ширину. Каждый шаг несёт доказательство и достоверность.

        Рёбра слабее `MIN_EDGE_CONFIDENCE` в обход не берутся (доказанные — берутся
        всегда). Обход один на callers, callees, impact, slice, references и
        policy_trace, поэтому порог действует одинаково во всех этих операциях.
        """
        threshold = edge_floor(threshold)
        seen: dict[str, dict] = {}
        frontier = list(roots)
        root_set = set(roots)
        # Сколько рёбер отсечено порогом достоверности. Без этого числа ответ
        # «связей нет» неотличим от «связи есть, но слабее порога» — замер
        # 30.10.2026: так выглядели 53 226 эвристических вызовов с confidence 0.4.
        self._bfs_stats = {"threshold": threshold, "skipped_low_confidence": 0}
        # Направление обхода:
        #   reverse=True  — ищем ВХОДЯЩИЕ связи (кто вызывает / откуда приходят данные);
        #                   фильтр по dst, сосед = src.
        #   reverse=False — ищем ИСХОДЯЩИЕ связи (кого вызывает); фильтр по src, сосед = dst.
        # Раньше было наоборот: callers и impact возвращали вызываемых вместо вызывающих.
        rel = "dst" if reverse else "src"          # колонка, по которой ищем известный узел
        join = "src" if reverse else "dst"         # колонка, откуда берём соседа
        for level in range(depth):
            if not frontier:
                break
            next_frontier: list[str] = []
            CH = 200
            for i in range(0, len(frontier), CH):
                part = frontier[i : i + CH]
                marks = ",".join("?" for _ in part)
                # Порог достоверности отсекается ЗДЕСЬ, в самом обходе, а не в
                # оформлении ответа: ребро, не прошедшее порог, не должно даже
                # попадать в `seen`, иначе оно вытеснит более достоверного соседа
                # по лимиту `limit` и останется в ответе как «связь не найдена».
                # Доказанные рёбра не отсекаются — см. MIN_EDGE_CONFIDENCE.
                # Этап 8: вместе с ребром читается вид доказательства и
                # свойства (из них он восстанавливается у старых рёбер).
                ev_col = ("COALESCE(evidence_kind, '') AS evidence_kind"
                          if self._edge_evidence_column() else "'' AS evidence_kind")
                sql = f"""SELECT src, dst, kind, provenance, evidence_path, evidence_line, confidence,
                                  {ev_col}, props
                          FROM edge WHERE rev_id = ? AND {rel} IN ({marks})
                          AND kind IN ('calls','calls_heuristic','instantiates','extends',
                                       'implements','overrides','queries','imports',
                                       'imports_heuristic','handles','renders','tested_by',
                                       'documented_by')
                          AND (provenance = 'stated' OR confidence >= ?)"""
                rows = self.graph.execute(sql, (rev, *part, threshold)).fetchall()
                # Считается при любом действующем пороге: если порог задан
                # НИЖЕ значения по умолчанию, прежнее условие не считало
                # ничего, и ответ «отсечено 0» был неправдой — отсекались
                # связи ниже 0,3, но в число не попадали.
                if threshold > 0.0:
                    dropped = self.graph.execute(
                        f"""SELECT COUNT(*) FROM edge WHERE rev_id = ? AND {rel} IN ({marks})
                            AND provenance <> 'stated' AND confidence < ?""",
                        (rev, *part, threshold)).fetchone()
                    self._bfs_stats["skipped_low_confidence"] += int(dropped[0] if dropped else 0)
                for r in rows:
                    other = str(r[join])
                    if other in root_set or other in seen:
                        continue
                    node = self.graph.execute(
                        """SELECT node_id, kind, name, fqn, path, start_line, end_line
                           FROM node WHERE rev_id = ? AND node_id = ?""",
                        (rev, other),
                    ).fetchone()
                    node_external = bool(node) and str(node["kind"]) == "external"
                    kind_ev = str(r["evidence_kind"] or "").strip() or evidence_mod.classify(
                        r["kind"], r["provenance"], r["props"], r["confidence"],
                        r["evidence_path"], r["evidence_line"],
                        target_external=node_external,
                    )
                    # Ревизии, записанные ДО этапа 11, несут у вызовов внешнего
                    # символа вид `name_inference` — он записан в хранилище и
                    # потому приоритетнее вывода. Уточняем по узлу: узел
                    # `external` определения не имеет, значит это внешний вызов.
                    # Без этого «выведено 77 %» осталось бы у старых ревизий.
                    if node_external and kind_ev == "name_inference" \
                            and evidence_mod.is_call_kind(r["kind"]):
                        kind_ev = "external_call"
                    item = {
                        "node_id": other,
                        "level": level + 1,
                        "edge_kind": r["kind"],
                        "provenance": r["provenance"],
                        "confidence": r["confidence"],
                        "evidence": f"{r['evidence_path']}:{r['evidence_line']}",
                        # Чем именно подтверждена связь. Поле отдаётся ВСЕГДА:
                        # его отсутствие читалось бы как «связь проверена».
                        "evidence_kind": kind_ev,
                        "evidence_label": evidence_mod.label(kind_ev),
                        "evidence_how": evidence_mod.how_of(r["props"]),
                        "via": str(r["dst"]) if reverse else str(r["src"]),
                        # B5: связь не доказана, если происхождение не `stated`,
                        # и не доказана тем более, если цель — заглушка внешней
                        # цели, которой в корпусе нет. Поле отдаётся ВСЕГДА, а не
                        # только при `true`: отсутствие поля читается как «связь
                        # проверена», и это была бы та же ошибка, ради которой
                        # поле добавлено.
                        "ambiguous": (
                            str(r["provenance"]) != "stated"
                            or (bool(node) and str(node["kind"]) == "external")
                        ),
                    }
                    if node:
                        item.update(
                            {
                                "kind": node["kind"],
                                "name": node["name"],
                                "fqn": node["fqn"],
                            }
                        )
                        # B5: заглушка внешней цели не объявлена НИ В ОДНОМ файле,
                        # но в индексах, построенных до правки indexer.py, ей
                        # проставлен путь ПОСЛЕДНЕГО файла, который её упомянул
                        # (ключ node — (rev_id, node_id), запись INSERT OR REPLACE).
                        # Поэтому у `external` путь и строки не отдаются вовсе:
                        # пустой ответ честнее чужого файла. Правка работает и на
                        # уже построенном индексе — переиндексация не нужна.
                        if str(node["kind"]) != "external":
                            item["path"] = node["path"]
                            item["start_line"] = node["start_line"]
                            item["end_line"] = node["end_line"]
                    else:
                        item["kind"] = "external"
                        item["fqn"] = other
                    seen[other] = item
                    next_frontier.append(other)
                    if len(seen) >= limit:
                        return list(seen.values())
            frontier = next_frontier
        return list(seen.values())

    def _impact_table(self, env: Envelope, rev: str, table: str, mode: str) -> dict:
        dst = f"@table:{table}"
        ev_col = ("COALESCE(evidence_kind, '') AS evidence_kind"
                  if self._edge_evidence_column() else "'' AS evidence_kind")
        rows = self.graph.execute(
            f"""SELECT src, kind, provenance, evidence_path, evidence_line,
                       {ev_col}, props, confidence
                  FROM edge WHERE rev_id = ? AND dst = ?""",
            (rev, dst),
        ).fetchall()
        roots = [str(r["src"]) for r in rows]
        steps = self._bfs(rev, roots, 2, reverse=True, limit=300) if roots else []
        stated = [s for s in steps if s["provenance"] == "stated"]
        derived = [s for s in steps if s["provenance"] == "derived"]
        direct = []
        for r in rows:
            kind_ev = str(r["evidence_kind"] or "").strip() or evidence_mod.classify(
                r["kind"], r["provenance"], r["props"], r["confidence"],
                r["evidence_path"], r["evidence_line"],
            )
            direct.append(
                {
                    "symbol": str(r["src"]),
                    "kind": r["kind"],
                    "provenance": r["provenance"],
                    "evidence": f"{r['evidence_path']}:{r['evidence_line']}",
                    "evidence_kind": kind_ev,
                    "evidence_label": evidence_mod.label(kind_ev),
                }
            )
        env.result = {
            "target": f"table:{table}",
            "mode": mode,
            "direct_readers_writers": direct,
            "indirect": stated + ([] if mode == "hard" else derived),
            "affected_count": {"direct": len(direct), "indirect": len(steps)},
        }
        env.found = bool(direct or steps)
        self.attach_stale(env, [d["evidence"].split(":")[0] for d in direct if d.get("evidence")])
        return env.to_dict()

    # ---------------- внешний доступ (ПРОМТ-И7) ----------------
    #
    # Четыре операции одной группы. Они объявлены в данных слоя изданий
    # (возможности `sso` и `siem-export`, издание enterprise), поэтому до этой
    # правки честно попадали в раздел `missing` как «в сборке нет операций».
    # Здесь только конверт ответа, запись в журнал доступа и причины отказа:
    # проверка токена живёт в `src/ragraf/sso.py`, выгрузка — в
    # `src/ragraf/siem.py`, и это не стилистика. Операция фасада не должна
    # решать, что считать подписью: иначе проверка правды и её вызов
    # разойдутся, и разойдутся молча.

    def _record_external(self, operation: str, result: dict) -> None:
        """Записать попытку внешнего доступа в журнал доступа.

        Причина та же, что у отказа по изданию: без записи владелец не увидит,
        что кто-то пытался войти или выгрузить журнал и чем это кончилось.
        Журнал вспомогательный и не имеет права ломать ответ, но и молчать о
        своей ошибке не должен — причина уходит в stderr.
        """
        try:
            from .access import AccessLog

            log = AccessLog(control=self.control)
            if not getattr(self, "_access_log_ready", False):
                log.ensure_schema()
                self._access_log_ready = True
            ok = bool(result.get("ok"))
            reason = str(result.get("reason") or "")
            if not reason:
                stage = str(result.get("stage") or result.get("state") or "")
                reason = f"этап: {stage}" if stage else "без причины"
            log.record(
                surface=str(self.tool or "unknown"),
                operation=operation,
                result="ok" if ok else "denied",
                reason=reason,
                detail=(
                    "roles=" + (",".join(result.get("roles") or []) or "-")
                    if operation == "sso_login"
                    else "state=" + str(result.get("state") or "")
                ),
            )
        except Exception as exc:  # noqa: BLE001 — журнал не ломает ответ
            print(f"[ragraf-facade] внешний доступ не записан в журнал доступа: "
                  f"{type(exc).__name__}", file=sys.stderr)

    def op_sso_login(self, code: str = "", state: str = "", provider: str = "",
                     redirect_uri: str = "") -> dict:
        """41. Вход по OIDC: обмен кода авторизации и проверка id_token.

        Проверяется подпись по JWKS провайдера, затем утверждения `iss`, `aud`,
        `exp`, `nonce` и наличие `sub`. Роли берутся ТОЛЬКО из групп отображения
        `sso_group_roles`: утверждение роли, положенное в токен напрямую, не
        читается, иначе права приходили бы из клиента.

        Без действующей лицензии enterprise операция не выполняется вовсе: гейт
        издания отказывает раньше, чем начинается работа, и отказ назван в
        разделе `refused`. Это не удобство, а условие честности: возможность
        объявлена платной, и «работает на Community» сделало бы объявление
        ложью.
        """
        env = self.make_env("sso_login", provenance="config")
        sso_mod, refusal = self._feature_module("sso_login", "sso", "sso")
        if refusal is not None:
            return refusal

        try:
            cfg = sso_mod.config_from_settings()
            if provider:
                cfg.provider = str(provider).strip().lower()
            if redirect_uri:
                cfg.redirect_uri = str(redirect_uri).strip()
            result = sso_mod.login(cfg, code=code, state=state)
        except Exception as exc:  # noqa: BLE001 — причина названа, а не спрятана
            result = {"ok": False, "stage": "настройки", "roles": [], "scopes": [],
                      "reason": f"вход завершился ошибкой {type(exc).__name__}: {exc}"}
        env.result = result
        env.found = bool(result.get("ok"))
        if not env.found:
            env.error = f"SsoRefusal: {result.get('reason') or 'вход не выполнен'}"
            env.extra["suggest"] = ["sso_map_roles", "edition"]
        self._record_external("sso_login", result)
        return env.to_dict()

    def op_sso_map_roles(self, groups: list[str] | None = None) -> dict:
        """42. Отображение групп внешнего каталога на роли панели.

        Операция без сети: она отвечает на вопрос «какие права даст эта группа»
        ДО включения входа. Без неё отображение проверялось бы попыткой входа,
        то есть вслепую, и ошибка в настройке выглядела бы как «провайдер не
        пустил».

        Пустой список групп — не ошибка: возвращается само отображение и
        причина, почему прав не будет (по умолчанию право не выдаётся).
        """
        env = self.make_env("sso_map_roles", provenance="config")
        sso_mod, refusal = self._feature_module("sso_map_roles", "sso", "sso")
        if refusal is not None:
            return refusal
        try:
            cfg = sso_mod.config_from_settings()
            given = [str(item) for item in (groups or [])]
            payload = sso_mod.map_roles(given, cfg)
            payload["provider"] = cfg.provider
            payload["issuer"] = cfg.issuer
            payload["provider_problems"] = sso_mod.problems(cfg)
        except Exception as exc:  # noqa: BLE001 — причина названа, а не спрятана
            payload = {"ok": False, "groups": {}, "reason":
                       f"отображение не построено: {type(exc).__name__}: {exc}"}
            env.result = payload
            env.found = False
            env.error = f"SsoRefusal: {payload['reason']}"
            env.extra["suggest"] = ["edition", "sso_login"]
            return env.to_dict()
        env.result = payload
        env.found = bool(given)
        if not given:
            env.extra["note"] = (
                "группы не переданы: показано отображение и правила, но не "
                "результат для конкретного набора групп"
            )
        return env.to_dict()

    def op_siem_export(self, source: str = "all", limit: int = 0,
                       dry_run: bool = False) -> dict:
        """43. Выгрузка журналов во внешнюю SIEM после курсора.

        Уходят только метаданные: кто, когда, операция, результат, причина
        отказа, длительность. Значения секретов не выгружаются никогда, а
        свободный текст `detail` журнала доступа не выгружается вовсе — «мы
        надеемся, что там нет секрета» доказательством не является.

        Курсор сдвигается только после успешной доставки: иначе сбой сети терял
        бы записи, а повтор после сбоя дублировал бы доставленное.
        """
        env = self.make_env("siem_export", provenance="config")
        siem_mod, refusal = self._feature_module("siem_export", "siem", "siem-export")
        if refusal is not None:
            return refusal

        try:
            data = siem_mod.export(self.control, None, source=source,
                                   limit=limit, dry_run=bool(dry_run))
        except Exception as exc:  # noqa: BLE001 — причина названа
            data = {"ok": False, "state": "error", "delivered": 0,
                    "reason": f"выгрузка завершилась ошибкой {type(exc).__name__}: {exc}"}
        env.result = data
        state = str(data.get("state") or "")
        env.found = state in ("ok", "dry-run") and bool(data.get("sources"))
        if state == "refused":
            env.error = f"SiemRefusal: {data.get('reason')}"
            env.extra["suggest"] = ["edition", "siem_test"]
        elif state == "failed" or state == "error":
            env.error = f"SiemDeliveryFailed: {data.get('reason')}"
        self._record_external("siem_export", {**data, "reason": data.get("reason") or ""})
        return env.to_dict()

    def op_siem_test(self) -> dict:
        """44. Пробная доставка в приёмник SIEM.

        Отдельная операция, потому что «выгрузка прошла» и «приёмник нас
        принимает» — разные утверждения. Проба не трогает курсор и не читает
        журналы, поэтому её можно выполнять сколько нужно и до включения
        выгрузки.
        """
        env = self.make_env("siem_test", provenance="config")
        siem_mod, refusal = self._feature_module("siem_test", "siem", "siem-export")
        if refusal is not None:
            return refusal

        try:
            data = siem_mod.test_delivery()
        except Exception as exc:  # noqa: BLE001 — причина названа
            data = {"ok": False, "state": "error",
                    "reason": f"проба завершилась ошибкой {type(exc).__name__}: {exc}"}
        env.result = data
        env.found = bool(data.get("ok"))
        if data.get("state") == "refused":
            env.error = f"SiemRefusal: {data.get('reason')}"
        elif not env.found:
            env.error = f"SiemDeliveryFailed: {data.get('reason') or 'приёмник не ответил'}"
        self._record_external("siem_test", data)
        return env.to_dict()

    # ---------------- офлайн-лицензия и аттестация (ПРОМТ-И8) ----------------
    #
    # Две операции, замыкающие закрытый контур. Как и у четырёх операций И7,
    # здесь только конверт ответа, запись в журнал доступа и названная причина:
    # формат лицензии и состав набора живут в `license_offline.py` и `attest.py`.
    # Операция фасада не имеет права решать, что считать подписью лицензии или
    # хэшем документа: иначе проверка правды и её вызов разойдутся, и разойдутся
    # молча.

    def op_license_offline(self, mode: str = "accept", request: str = "",
                           license: str = "", out: str = "", edition_name: str = "",
                           licensee: str = "", days: int = 365, note: str = "",
                           public_key: str = "") -> dict:
        """45. Офлайн-лицензия закрытого контура: заявка, выпуск, приёмка, перенос.

        Четыре вида работы одной операцией, потому что это один контур и одна
        причина отказа:

        * `request` — установка называет себя; ключ подписи не нужен и сети нет;
        * `issue` — подписать лицензию для установки из заявки; без ключа подписи
          отказ с причиной, а не пустой файл;
        * `accept` — принять лицензию: подпись и авторство, затем отпечаток
          установки, затем сверка с заявкой;
        * `transfer` — заявка на перенос: отдельный явный шаг, который требует
          повторной подписи.

        Отказ по изданию стоит раньше всей этой работы (обёртка издания), поэтому
        на Community операция отвечает причиной издания, а не «нет ключа».
        """
        env = self.make_env("license_offline", provenance="config")
        offline, refusal = self._feature_module(
            "license_offline", "license_offline", "offline-license")
        if refusal is not None:
            return refusal

        what = str(mode or "accept").strip().lower() or "accept"
        span = int(days or offline.DEFAULT_DAYS)
        try:
            if what == "request":
                data = offline.request(
                    out=out or "",
                    edition_name=edition_name or offline.DEFAULT_EDITION,
                    licensee=licensee, days=span, note=note)
            elif what == "issue":
                # Приёмник назван явно. Умолчание «пиши в действующий файл
                # лицензии» уже приводило к молчаливой перезаписи: замер
                # 25.10.2026 на первом прогоне инструмента. Молчаливая замена
                # действующего файла — необратимое действие по последствиям.
                if not out:
                    raise offline.OfflineLicenseRefusal(
                        "выпуск лицензии требует явного приёмника: параметр out")
                data = offline.issue(
                    request or str(offline.default_request_path()), out,
                    edition_name=edition_name, licensee=licensee)
            elif what == "accept":
                data = offline.accept(
                    license or str(edition_mod.license_path()),
                    request_file=request or None,
                    public_key=public_key or None)
            elif what == "transfer":
                data = offline.transfer(
                    license or str(edition_mod.license_path()),
                    out=out or "", note=note, days=span)
            else:
                data = {"ok": False, "state": "usage",
                        "reason": (f"неизвестный вид работы «{what}»: допустимо "
                                   "request, issue, accept, transfer")}
        except Exception as exc:  # noqa: BLE001 — причина названа, а не спрятана
            data = {"ok": False, "state": "refused",
                    "reason": f"{type(exc).__name__}: {exc}"}
        env.result = data
        env.found = bool(data.get("ok"))
        if not env.found:
            env.error = f"OfflineLicenseRefusal: {data.get('reason')}"
            env.extra["suggest"] = ["edition", "license_offline"]
        self._record_external("license_offline", data)
        return env.to_dict()

    def op_attest_bundle(self, verify: bool = False, out: str = "", bundle: str = "",
                         tree: str = "", with_sbom: bool = False,
                         with_editions: bool = True, gate_report: str = "",
                         sign: bool = True) -> dict:
        """46. Аттестация поставки: собрать подписанный набор или проверить готовый.

        Сборка и проверка — одна операция с переключателем `verify`, потому что
        это два ответа на один вопрос «можно ли это отдать аудитору». Собрать
        набор, не умея его проверить, значило бы выпускать доказательство без
        средства проверки.

        Проверка пересчитывает хэши ИЗ ФАЙЛОВ: манифест подписан, и подмена байта
        в любом документе набора ловится сравнением содержимого с подписанным
        хэшем. Набор без подписи помечается `signed=false` и проверенным не
        называется.
        """
        env = self.make_env("attest_bundle", provenance="config")
        attest_mod, refusal = self._feature_module("attest_bundle", "attest", "attestation")
        if refusal is not None:
            return refusal

        try:
            if verify:
                data = attest_mod.verify(bundle or out)
            else:
                if not out:
                    raise attest_mod.AttestRefusal(
                        "не указан приёмник набора: нужен параметр out")
                data = attest_mod.collect(
                    out, tree=tree or None, with_sbom=bool(with_sbom),
                    with_editions=bool(with_editions),
                    gate_report=gate_report or None, sign=bool(sign))
        except Exception as exc:  # noqa: BLE001 — причина названа
            data = {"ok": False, "state": "refused",
                    "reason": f"{type(exc).__name__}: {exc}"}
        env.result = data
        env.found = bool(data.get("ok"))
        if not env.found:
            env.error = f"AttestRefusal: {data.get('reason') or 'набор не проверен'}"
            env.extra["suggest"] = ["edition", "attest_bundle"]
        elif not data.get("complete", True):
            # Подписанный неполный набор — не ошибка, но и не «всё собрано»:
            # отсутствующее называется в пределах ответа, а не замалчивается.
            env.limits.append(
                "набор подписан, но неполон: " + ", ".join(
                    str(item) for item in (data.get("missing") or [])))
        self._record_external("attest_bundle", data)
        return env.to_dict()

    # ---------------- контур качества (ПРОМТ-И9) ----------------

    def op_quality_trace(self, action: str = "list", case_id: str = "",
                         trace_id: int = 0, session: str = "",
                         label: str = "") -> dict:
        """Трасса подтверждённого сбоя: записать, показать, повторить.

        Зачем рядом с `quality_suite`. Прогон отвечает «падает или нет» и не
        хранит, ЧЕМ падал: журнал шагов живёт своей жизнью, объявление кейса
        правится. Здесь сбой сохраняется так, чтобы его можно было повторить
        через неделю: объявление кейса целиком, шаги, решения гейта, ревизия.

        Три вида вызова и один на вызов: `save` (нужны `case_id` и `session`),
        `list` (можно с `case_id`), `replay` (нужен `trace_id`). Вердикт повтора
        на другой ревизии называется `other_rev`, а не «исправлено».
        """
        env = self.make_env("quality_trace", provenance="journal")
        quality_mod, refusal = self._feature_module(
            "quality_trace", "quality_loop", "quality-loop")
        if refusal is not None:
            return refusal
        traces_mod, refusal = self._feature_module(
            "quality_trace", "quality_traces", "quality-loop")
        if refusal is not None:
            return refusal
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        chosen = str(action or "list").strip().lower()
        if chosen not in traces_mod.ACTIONS:
            advice = util.next_action("quality_trace", self._config_hint(),
                                      kind="bad_input",
                                      detail=f"вид вызова {action!r} вне списка")
            env.found = False
            env.error = ("QualityTraceRefusal: вид вызова "
                         f"{chosen!r} вне списка: "
                         + ", ".join(traces_mod.ACTIONS))
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["quality_suite", "quality_pair"]
            return env.to_dict()
        from . import quality_cases as cases_mod

        conn = self.control.conn
        if chosen == "list":
            data = traces_mod.traces(conn, case_id=str(case_id or ""), limit=50)
            env.result = data
            env.found = bool(data.get("traces"))
            if not env.found:
                env.limits.append(
                    "трасс нет: подтверждённых сбоев в журнале не записано "
                    "(это ответ, а не отсутствие данных)")
            env.extra["counts"] = {"traces": int(data.get("total") or 0)}
            return env.to_dict()

        from . import gate as gate_mod

        gate_state = None
        try:
            gate_state = gate_mod.state()
        except Exception:  # noqa: BLE001 — без журнала гейта трасса беднее, но жива
            gate_state = None

        if chosen == "replay":
            if not int(trace_id or 0):
                advice = util.next_action("quality_trace", self._config_hint(),
                                          kind="bad_input",
                                          detail="не назван trace_id")
                env.found = False
                env.error = "QualityTraceRefusal: для replay нужен trace_id"
                env.extra["next_action"] = advice
                env.extra["suggest"] = ["quality_trace --action list"]
                return env.to_dict()
            sources = quality_mod.Sources.from_facade(self)

            def evaluate(case: dict, stored_session: str) -> dict:
                return cases_mod.evaluate_one(
                    case, graph=sources.graph, control=sources.control.conn,
                    rev=rev, session=stored_session, gate_state=gate_state)

            data = traces_mod.replay(conn, int(trace_id), rev=rev,
                                     evaluator=evaluate)
            env.result = data
            env.found = bool(data.get("found"))
            if not env.found:
                env.error = ("QualityTraceRefusal: "
                             + str(data.get("reason") or "трассы нет"))
                env.extra["suggest"] = ["quality_trace --action list"]
            else:
                env.extra["verdict"] = data.get("verdict")
                if not data.get("same_rev"):
                    env.limits.append(
                        "трасса снята на другой ревизии: «прошло» называется "
                        "`other_rev`, а не исправлением")
            return env.to_dict()

        # save
        if not str(case_id or "").strip():
            advice = util.next_action("quality_trace", self._config_hint(),
                                      kind="bad_input",
                                      detail="не назван case_id")
            env.found = False
            env.error = "QualityTraceRefusal: для save нужен case_id"
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["quality_suite", "quality_trace --action list"]
            return env.to_dict()
        if not str(session or "").strip():
            advice = util.next_action("quality_trace", self._config_hint(),
                                      kind="bad_input",
                                      detail="не назван session")
            env.found = False
            env.error = ("QualityTraceRefusal: для save нужен session — без сеанса "
                         "шаги взять неоткуда")
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["quality_suite --session <id>"]
            return env.to_dict()
        root = str(getattr(self.cfg, "root", "") or "")
        declared = cases_mod.load_cases(root)
        bench = cases_mod.load_bench(root)
        pool = list(declared.get("cases") or []) + list(bench.get("cases") or [])
        case = next((item for item in pool
                     if str(item.get("id")) == str(case_id)), None)
        if case is None:
            advice = util.next_action("quality_trace", self._config_hint(),
                                      kind="bad_input",
                                      detail=f"кейса {case_id!r} нет в объявлениях")
            env.found = False
            env.error = ("QualityTraceRefusal: кейса с таким id нет ни в "
                         "quality-cases.yaml, ни в bench/tasks.yaml")
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["quality_suite"]
            return env.to_dict()
        sources = quality_mod.Sources.from_facade(self)
        result = cases_mod.evaluate_one(case, graph=sources.graph,
                                        control=sources.control.conn, rev=rev,
                                        session=session, gate_state=gate_state)
        steps = cases_mod.session_ops(sources.control.conn, session)
        rows = cases_mod.gate_decisions(gate_state, session)
        try:
            data = traces_mod.save(conn, case=case, result=result, steps=steps,
                                   gate_rows=rows, rev=rev, session=session,
                                   label=label,
                                   case_source=str(declared.get("path") or ""))
        except traces_mod.TraceRefusal as exc:
            advice = util.next_action("quality_trace", self._config_hint(),
                                      kind="bad_input", detail=str(exc))
            env.found = False
            env.error = f"QualityTraceRefusal: {exc}"
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["quality_suite", "quality_cases"]
            return env.to_dict()
        env.result = data
        env.found = bool(data.get("saved") or data.get("id"))
        if not data.get("saved"):
            env.limits.append(str(data.get("reason") or "тот же сбой уже записан"))
        env.extra["trace_id"] = int(data.get("id") or 0)
        env.extra["saved"] = bool(data.get("saved"))
        return env.to_dict()

    def op_quality_suite(self, label: str = "", record: bool = True,
                         session: str = "") -> dict:
        """47. Набор проверок индекса: размер чанков, сигнатуры, вектор, режим, разбор.

        Что это отвечает. На вопрос «можно ли доверять этому индексу» до сих пор
        отвечали показатели `index_status.quality`, но их нельзя было СОХРАНИТЬ и
        сравнить с прошлым разом: каждый вызов считал заново и показывал только
        текущее число. Поэтому «стало хуже после правки» выяснялось глазами, а
        обрезанная сигнатура или чанк сверх предела обнаруживались случайно.

        Здесь только измерение и запись, вся логика — в `src/ragraf/quality.py`:
        проверка правды и её вызов не должны расходиться, а сравнивать прогоны
        надо уметь и на копии журнала, без живого фасада и без лицензии.

        Ответ детерминирован: два прогона на неизменённом индексе дают одинаковый
        `digest`, потому что в измерении нет ни времени, ни длительности. Номер
        записи в журнале нов у каждого прогона — он лежит в `result.run.id` и в
        сравнение не входит.
        """
        env = self.make_env("quality_suite", provenance="index")
        quality_mod, refusal = self._feature_module(
            "quality_suite", "quality_loop", "quality-loop")
        if refusal is not None:
            return refusal

        try:
            data = quality_mod.run(
                quality_mod.Sources.from_facade(self),
                rev=self.current_rev(),
                capability=self.capability(),
                label=str(label or ""),
                do_record=bool(record),
                session=str(session or ""),
                ops=self,
            )
        except Exception as exc:  # noqa: BLE001 — причина названа, а не спрятана
            data = {"ok": False, "suite": None, "run": None,
                    "reason": f"прогон не выполнен: {type(exc).__name__}: {exc}"}
        env.result = data
        env.found = bool(data.get("ok"))
        suite = data.get("suite") or {}
        if not env.found:
            env.error = f"QualityRefusal: {data.get('reason') or 'прогон не выполнен'}"
            env.extra["suggest"] = ["index_status", "quality_diff"]
        else:
            totals = suite.get("totals") or {}
            env.extra["checks"] = int(totals.get("checks") or 0)
            env.extra["findings"] = int(len(suite.get("findings") or []))
            cases_block = suite.get("cases") or {}
            env.extra["cases"] = {
                "declared": int(cases_block.get("declared") or 0),
                "totals": dict(cases_block.get("totals") or {}),
                "reason": str(cases_block.get("reason") or ""),
            }
            for limit in suite.get("limits") or []:
                env.limits.append(str(limit))
        self._record_external(
            "quality_suite",
            {**data, "reason": data.get("reason") or str(data.get("digest") or "")},
        )
        return env.to_dict()

    def op_quality_diff(self, from_run: int = 0, to_run: int = 0) -> dict:
        """48. Разбор расхождений между двумя прогонами качества.

        Различие ревизий НЕ выдаётся за дефект индекса. Если прогоны сделаны на
        разных ревизиях, ответ несёт `through_revision: true` и `verdict: null`:
        правка кода законно меняет числа, и называть это деградацией значило бы
        обвинять индекс за работу программиста.
        """
        env = self.make_env("quality_diff", provenance="journal")
        quality_mod, refusal = self._feature_module("quality_diff", "quality_loop", "quality-loop")
        if refusal is not None:
            return refusal
        try:
            data = quality_mod.diff(
                quality_mod.Sources.from_facade(self),
                from_run=int(from_run or 0),
                to_run=int(to_run or 0),
            )
        except quality_mod.QualityRefusal as exc:
            data = {"ok": False, "reason": str(exc)}
        except Exception as exc:  # noqa: BLE001 — причина названа
            data = {"ok": False, "reason": f"сравнение не выполнено: {type(exc).__name__}: {exc}"}
        env.result = data
        env.found = bool(data.get("ok"))
        if not env.found:
            env.error = f"QualityDiffRefusal: {data.get('reason') or 'сравнение не выполнено'}"
            env.extra["suggest"] = ["quality_suite", "index_status"]
        else:
            env.extra["verdict"] = data.get("verdict")
            env.extra["through_revision"] = bool(data.get("through_revision"))
            for limit in data.get("limits") or []:
                env.limits.append(str(limit))
        self._record_external(
            "quality_diff",
            {**data, "reason": data.get("reason") or "сравнение выполнено"},
        )
        return env.to_dict()

    def op_route_question(self, question: str, entity: str = "") -> dict:
        """91. Маршрут вопроса: режим, ключи двух уровней и план операций.

        Зачем. У `search` есть режимы, у документного слоя — уровни; агент
        выбирает их сам, и выбор виден только по результату. Здесь выбор
        называется ДО вызова и объясняется: какое слово решило режим.

        Четыре режима: local (точечный вопрос: идентификатор или «где»),
        naive (литерал в кавычках или просьба о точном совпадении), global
        (устройство: «как устроено», «подсистема», длинный вопрос без
        идентификатора), hybrid (остальное).

        Замер 11.12.2026: на наборе RAGRAF (10 вопросов) режим маршрута дал
        @3 4 против 0 у auto и средний ранг 3,14 против 7,43; на CONBAT — @3 10
        против 7 и ранг 1,6 против 2,2; ни один вопрос не стал хуже.

        Операции НЕ выполняются: план называется. Каждая его операция
        проверяется здесь — план с несуществующей операцией был бы обещанием.
        """
        env = self.make_env("route_question")
        module, refusal = self._feature_module("route_question", "routing", "query-router")
        if refusal is not None:
            return refusal
        data = module.classify(question)
        if not data.get("ok"):
            env.found = False
            env.error = str(data.get("code") or "вопрос не разобран")
            return env.to_dict()
        missing = [name for name in data["plan"]
                   if not hasattr(self, f"op_{name}")]
        if missing:
            # Это дефект кода, а не ответа: план обязан состоять из операций
            # фасада. Отказ с именами лучше молчаливого обещания.
            env.found = False
            env.error = "план маршрута называет несуществующие операции: " + ", ".join(missing)
            return env.to_dict()
        env.result = {
            "mode": data["mode"],
            "search_mode": module.search_mode(data["mode"]),
            "keys": data["keys"],
            "plan": data["plan"],
            "reasons": data["reasons"],
            "confidence": data["confidence"],
            "docs": bool(data.get("docs")),
            "question_kind": data.get("question_kind") or "",
            "graph": dict(data.get("graph") or {}),
        }
        env.found = True
        env.extra["mode"] = data["mode"]
        env.extra["plan"] = list(data["plan"])
        env.limits.append("маршрут не выполняет операции: он называет режим и план")
        if data.get("docs"):
            env.limits.append("вопрос документный: к плану применимы doc_search и themes")
        # --- гейт графового канала (graph-justification-gate) -------------
        # Тип вопроса решён правилом в routing.graph_gate. На простом факте
        # графовый канал не зовётся: ответ — плоский гибридный поиск, а отказ
        # назван (`graph_skipped`, причина «single fact, chain length 0»). На
        # цепочке идёт обход рёбер (тот же `_bfs`, что у `callers`, с порогом
        # достоверности и доказательством шага) и называет длину пути и узлы.
        # Сводка по корпусу идёт каналом сообществ и карты, без обхода рёбер.
        kind = str(data.get("question_kind") or "")
        graph = dict(env.result.get("graph") or {})
        graph["walk"] = None
        if graph.get("decision") == "skipped":
            env.extra["graph_skipped"] = {
                "reason": str(graph.get("reason") or "single fact, chain length 0"),
                "kind": kind,
            }
        elif kind == "chain":
            direction = module.walk_direction(question)
            graph["direction"] = direction
            start = str(entity or "").strip()
            rev = self.current_rev()
            if not start:
                graph["walk"] = {"entity": "", "found": False,
                                 "reason": "entity не задан"}
                env.limits.append(
                    "обход графа не выполнен: для цепочки нужен стартовый узел (entity)")
            elif not rev:
                graph["walk"] = {"entity": start, "found": False,
                                 "reason": "индекс не собран"}
                env.limits.append("обход графа не выполнен: индекс не собран")
            else:
                rows_w = self._symbol_rows(rev, start, None, 3)
                if not rows_w:
                    graph["walk"] = {"entity": start, "found": False,
                                     "reason": f"символ не найден: {start}"}
                    env.limits.append(f"обход графа не выполнен: символ не найден: {start}")
                else:
                    root = rows_w[0]
                    budget = int(graph.get("hop_budget") or module.GRAPH_HOP_BUDGET)
                    steps = self._bfs(rev, [str(root["node_id"])], budget,
                                      reverse=(direction == "callers"), limit=60)
                    steps = [s for s in steps
                             if str(s.get("node_id")) != str(root["node_id"])]
                    nodes = [
                        {"fqn": str(s.get("fqn") or ""), "name": str(s.get("name") or ""),
                         "kind": str(s.get("kind") or ""), "path": str(s.get("path") or ""),
                         "level": int(s.get("level") or 0),
                         "edge_kind": str(s.get("edge_kind") or ""),
                         "provenance": str(s.get("provenance") or ""),
                         "confidence": s.get("confidence")}
                        for s in steps
                    ]
                    path_length = max(
                        (int(str(n["level"] or 0)) for n in nodes), default=0)
                    graph["walk"] = {
                        "entity": str(root.get("fqn") or start),
                        "found": True, "direction": direction,
                        "hop_budget": budget, "path_length": path_length,
                        "count": len(nodes), "nodes": nodes,
                    }
                    env.limits.append(
                        f"обход графа: {direction}, узлов {len(nodes)}, "
                        f"длина пути {path_length} (не больше {budget})")
        env.result["graph"] = graph
        return env.to_dict()

    def op_answer(self, question: str, mode: str = "auto", limit: int = 5,
                  max_passages: int = 8) -> dict:
        """90. Ответ модели по найденному контексту, с проверкой каждой ссылки.

        Зачем. `search` отдаёт список, `answer=true` — извлекательный текст из
        тех же хитов. Ни то, ни другое не отвечает на вопрос словами, и агент
        платит вторым вызовом модели, теряя provenance. Здесь контекст
        превращается в пассажи с адресами `путь:строка`, модель отвечает
        только по ним, а каждая её ссылка сверяется с выдачей.

        Faithfulness — проверка, а не обещание. Ответ без единой ссылки
        отвергается (`no_citations`), ссылка на адрес вне выдачи — тоже
        (`invented_citation`, со списком придуманных). Явное «в пассажах
        этого нет» — законный ответ без ссылки (`no_answer_in_context`).

        Без модели — отказ с кодом (`llm_unavailable`, `no_key`), а не
        исключение и не «пустой ответ». Возможность издания enterprise
        (`answer-generation`).
        """
        env = self.make_env("answer")
        module, refusal = self._feature_module("answer", "generate", "answer-generation")
        if refusal is not None:
            return refusal
        if not self.current_rev():
            return self._no_index(env)
        text_question = str(question or "").strip()
        if not text_question:
            env.found = False
            env.error = "пустой вопрос: нужен текст вопроса"
            return env.to_dict()
        # answer-cache-rev-bound: кэш ответа, ключ (op, args, rev_id,
        # code_fingerprint сборки); попадание — только на том же состоянии,
        # возвращается сохранённый конверт (отличается только поле cache).
        rev = self.current_rev()
        code_fp = ""
        try:
            from .mcp_server import build_fingerprint

            code_fp = build_fingerprint()
        except Exception:  # noqa: BLE001 — без отпечатка ключ всё равно свой
            code_fp = ""
        cache_key, cache_exact = module.answer_cache_key(
            text_question, mode=mode or "auto", limit=max(1, int(limit or 5)),
            max_passages=max(1, int(max_passages or 8)), rev_id=rev,
            code_fingerprint=code_fp)
        # Контроль избыточности контекста (redundancy-control-context): атрибут
        # фасада passage_dedup=False выключает его ТОЛЬКО для замера/проверки;
        # ключ кэша тогда отдельный, иначе замер вернул бы кэшированный ответ.
        dedup = getattr(self, "passage_dedup", None) is not False
        if not dedup:
            cache_key = cache_key + ":nodedup"
        cache_info: dict = {"hit": False, "key_rev": rev, "age_s": None,
                            "exact_only": bool(cache_exact)}
        env.extra["cache"] = cache_info
        cache_conn = getattr(self.control, "conn", None)
        cached = None
        if cache_conn is not None:
            try:
                cached = module.answer_cache_get(cache_conn, cache_key)
            except Exception:  # noqa: BLE001 — кэш вспомогательный
                cached = None
        if cached is not None:
            data = cached.get("response") or {}
            env.result = data.get("result")
            env.found = bool(data.get("found"))
            env.error = str(data.get("error") or "")
            env.limits = list(data.get("limits") or [])
            env.stale_warnings = list(data.get("stale_warnings") or [])
            env.provenance = str(data.get("provenance") or env.provenance)
            for name, value in data.items():
                if name not in module.ANSWER_CACHE_RESERVED:
                    env.extra[name] = value
            env.extra["cache"] = {
                "hit": True, "key_rev": str(cached.get("key_rev") or rev),
                "age_s": float(cached.get("age_s") or 0.0),
                "exact_only": bool(cache_exact)}
            return env.to_dict()
        found = self.op_search(text_question, limit=max(1, int(limit or 5)),
                               mode=mode or "auto")
        hits = [item for item in (found.get("result") or [])
                if isinstance(item, dict) and item.get("chunk_id")]
        # Вопрос на два источника (multi-hop-bridge-second-pass): при найденном
        # мосте (сущность + отношение в первом пассаже) второй поиск добавляет
        # недостающий документ; мостовой пассаж остаётся первым. Атрибут
        # `multihop_second_pass=False` выключает проход для замера.
        try:
            from . import multihop as multihop_mod

            if getattr(self, "multihop_second_pass", True) and hits:
                def _bridge_search(query_text: str, limit: int = 3):
                    return self.op_search(query_text, limit=limit, mode=mode or "auto")
                mh = multihop_mod.second_pass_search(
                    text_question, hits, _bridge_search,
                    k=max(2, min(5, int(limit or 5))))
                if mh.get("triggered"):
                    hits = mh["hits"]
                    env.extra["multihop"] = {
                        "triggered": True,
                        "queries": list(mh.get("queries") or []),
                        "added": len(mh.get("new_hits") or []),
                        "sufficient": bool(mh.get("sufficient")),
                        "source_recall": mh.get("source_recall_after"),
                    }
        except Exception as exc:  # noqa: BLE001 — второй проход не роняет ответ
            env.limits.append(f"второй поиск по мосту не выполнен: {type(exc).__name__}")
        rev = self.current_rev()
        texts = {str(hit["chunk_id"]): self.lexvec._chunk_text(rev, str(hit["chunk_id"]))
                 for hit in hits}
        selected = module.passages_from_hits(hits, texts)
        dropped: list[dict] = []
        if dedup:
            from . import redundancy as redundancy_mod

            try:
                vectors = redundancy_mod.load_vectors(
                    self.lexvec.conn,
                    [str(item.get("chunk_id") or "") for item in selected])
            except Exception:  # noqa: BLE001 — без векторов сработает запасной признак
                vectors = {}
            passages, dropped = redundancy_mod.select_distinct(
                selected, int(max_passages or 8), vectors)
            env.extra["redundancy"] = {
                "applied": True,
                "threshold": redundancy_mod.DUPLICATE_COSINE,
                "vectors": bool(vectors),
                "dropped": dropped,
            }
            if dropped:
                names = ", ".join(
                    f"{d.get('dup_of_path')} ← {d.get('path')} ({d.get('by')})"
                    for d in dropped[:3])
                env.limits.append(
                    f"контроль избыточности: снято пассажей-дубликатов {len(dropped)} "
                    f"(порог cos {redundancy_mod.DUPLICATE_COSINE}): {names}")
        else:
            passages = selected[:max(1, int(max_passages or 8))]
            env.extra["redundancy"] = {"applied": False, "dropped": []}
        env.extra["mode"] = str(mode or "auto")
        env.extra["passages"] = len(passages)
        env.extra["search_found"] = bool(found.get("found"))
        # Состав контекста, дошедшего до промпта (served-context-journal):
        # ранги и score ДО усечения на пассажи и судьба каждого хита. Ставится
        # до ранних отказов, чтобы и отказ без пассажей был виден в журнале.
        env.extra["served_context"] = module.context_trace(
            hits, selected, passages, module.build_prompt(text_question, passages),
            dropped)
        if not passages:
            env.found = False
            env.error = ("нет пассажей с текстом: цитировать нечего "
                         "(текст чанка не сохранён в этой ревизии)")
            env.extra["suggest"] = ["search без answer", "symbol или code по имени"]
            return env.to_dict()
        client = None
        state: dict = {}
        try:
            from . import llm as llm_mod

            client = llm_mod.LLMClient()
            state = client.status()
        except Exception as exc:  # noqa: BLE001 — без модели остаётся код причины
            state = {"configured": False, "code": type(exc).__name__,
                     "reason": str(exc)[:200]}
        result = module.answer(client, text_question, passages)
        env.result = {
            "answer": result.get("answer") or "",
            "text": result.get("text") or "",
            "citations": list(result.get("citations") or []),
            "invented": list(result.get("invented") or []),
            "absent": bool(result.get("absent")),
            "code": result.get("code") or "",
            "passages": [f"{item['path']}:{item.get('start_line')}" for item in passages],
            "model": result.get("model") or "",
            "prompt_chars": result.get("prompt_chars"),
            "validated": True,
        }
        env.extra["faithfulness"] = {"citations": len(result.get("citations") or []),
                                     "invented": len(result.get("invented") or [])}
        env.extra["llm"] = {"state": state.get("state"), "code": state.get("code"),
                            "model": state.get("model")}
        env.found = bool(result.get("ok"))
        if not env.found:
            env.error = f"{result.get('code')}: {result.get('reason')}".strip(": ")
            if result.get("invented"):
                env.limits.append("придуманные моделью адреса: " +
                                  ", ".join(result["invented"][:5]))
            return env.to_dict()
        if result.get("absent"):
            env.limits.append("модель ответила, что в пассажах ответа нет: "
                              "это результат, а не сбой")
        env.limits.append(
            f"цитаты сверены с выдачей: {len(result.get('citations') or [])} подтверждено, "
            "придуманных 0; ревизия индекса в конверте")
        # В кэш — только принятый ответ (ok и found); отказ не кэшируется.
        if env.found and isinstance(env.result, dict) and env.result.get("answer"):
            if cache_conn is not None:
                stored = env.to_dict()
                stored.pop("cache", None)
                try:
                    ok_put = module.answer_cache_put(
                        cache_conn, cache_key, rev_id=rev,
                        code_fingerprint=code_fp, response=stored)
                except Exception:  # noqa: BLE001 — кэш не ломает ответ
                    ok_put = False
                if not ok_put:
                    cache_info["error"] = "запись в кэш не удалась"
            else:
                cache_info["error"] = "нет соединения состояния: кэш не записан"
            env.extra["cache"] = cache_info
        return env.to_dict()

    def op_communities(self, mode: str = "paths", level: int = 0, limit: int = 20,
                       min_size: int = 0, llm: bool = False) -> dict:
        """89. Иерархия сообществ: подсистемы по раскладке или по связям файлов.

        Зачем. `repo_map` показывает размеры каталогов, `callers` — связи одного
        символа, `pagerank` — важность. Вопрос «на какие подсистемы это
        распадается и что в них» оставался без ответа. Здесь уровни: нижний —
        мелкие группы, верхний — укрупнённые блоки, и отчёт на каждое сообщество.

        Два режима, и их нельзя путать:
          `paths` — группа = каталог (уровень = сколько сегментов пути отрезано).
                    Работает на любом корпусе и ничего не выдумывает.
          `graph` — кластеры по связям файлов (детерминированное распространение
                    меток). Отказывает, если доказанных межфайловых рёбер мало:
                    кластер на почти пустом графе был бы вымыслом.

        Каждое ребро отчёта названо: `proven` — оба конца символы с путями;
        `derived` — заглушка, имя которой однозначно совпало с символом одного
        файла. Ничьё имя не используется, сводка говорит об этом прямо.

        `llm=True` просит заголовок и сводку моделью; негодный ответ отвергается
        с причиной, и возвращается детерминированная сводка.
        """
        env = self.make_env("communities")
        module, refusal = self._feature_module("communities", "communities",
                                              "community-hierarchy")
        if refusal is not None:
            return refusal
        if not self.current_rev():
            return self._no_index(env)
        mode = str(mode or "paths")
        if mode not in ("paths", "graph"):
            env.found = False
            env.error = f"режим {mode!r} не поддерживается: paths или graph"
            return env.to_dict()
        try:
            data = module.build(self.graph, self.current_rev(), levels=3,
                                min_size=int(min_size or 1), mode=mode)
        except Exception as exc:  # noqa: BLE001 — причина названа, не трассировка
            env.found = False
            env.error = f"иерархия не построена: {type(exc).__name__}: {exc}"
            return env.to_dict()
        if not data.get("ok"):
            env.found = False
            env.error = str(data.get("detail") or data.get("reason") or "иерархия пуста")
            env.result = {key: value for key, value in data.items() if key != "levels"}
            env.extra["suggest"] = ["communities с mode=paths", "repo_map"]
            return env.to_dict()
        levels = data.get("levels") or []
        index = max(0, min(int(level or 0), len(levels) - 1))
        chosen = levels[index] if levels else {"items": [], "communities": 0}
        items = list(chosen.get("items") or [])[:max(1, int(limit or 20))]
        if llm and items:
            from . import llm as llm_mod

            client = None
            try:
                client = llm_mod.LLMClient()
            except Exception:  # noqa: BLE001 — без модели остаётся детерминированная сводка
                client = None
            reasons: list[str] = []
            for item in items:
                if client is None:
                    reasons.append("llm_unavailable: клиент не создан")
                    break
                extra, reason = module.describe_with_llm(client, item)
                if extra:
                    item.update(extra)
                    item["summary_source"] = "llm"
                else:
                    item["summary_source"] = "deterministic"
                    reasons.append(reason)
            if reasons:
                env.limits.append("сводка моделью: " + "; ".join(
                    dict.fromkeys(reasons))[:300])
        env.result = {
            "mode": data.get("mode"), "level": index,
            "levels": [{"level": item["level"], "communities": item["communities"],
                        "files": item["files"]} for item in levels],
            "communities": len(items), "items": items,
            "files": data.get("files"), "digest": data.get("digest"),
            "cross_file": data.get("cross_file"),
            "truncated": chosen.get("truncated", 0),
        }
        env.found = bool(items)
        if not env.found:
            env.error = "на этом уровне нет сообществ с заданным min_size"
            return env.to_dict()
        cross = data.get("cross_file") or {}
        env.extra["proven_edges"] = cross.get("proven")
        env.extra["derived_edges"] = cross.get("derived")
        if cross.get("proven") is not None:
            env.limits.append(
                f"межфайловых связей: доказанных {cross.get('proven')}, "
                f"выведенных по имени {cross.get('derived')}, ничьих {cross.get('ambiguous')}")
        if data.get("mode") == "graph":
            env.limits.append("кластеры посчитаны по выведенным связям: см. cross_file")
        return env.to_dict()

    def _global_intent(self, query: str) -> bool:
        """Глобальный ли вопрос — по правилам маршрута (routing.classify).

        Модуль `routing.py` закрытый: в Community-сборке его нет. Здесь это
        необязательный сигнал — нет модуля, значит обогащения нет, а поиск
        остаётся прежним (импорт ленивый, ошибка не роняет вызов).
        """
        try:
            import importlib

            routing_mod = importlib.import_module(".routing", __package__)
            data = routing_mod.classify(query)
        except Exception:  # noqa: BLE001 — маршрут не имеет права ронять поиск
            return False
        return bool(data.get("ok") and data.get("mode") == "global")

    def _global_community_reports(self, query: str, limit: int = 3) -> dict:
        """Отчёты сообществ верхнего уровня под глобальный вопрос (срез 1).

        Замер 20.12.2026: глобальный вопрос маршрут ведёт в план
        repo_map → communities → search, а отчёты читались только явным
        вызовом. Здесь тот же выбор `communities` (режим paths, уровень 2 из
        трёх) приложен к ответу поиска: топ-`limit` сообществ по совпадению
        слов вопроса с отчётом (без модели), затем по размеру. Сборка кэшируется
        на фасаде по ревизии — платим ~260 мс один раз на ревизию.

        Возможность `community-hierarchy` — enterprise: без неё возвращается
        `available=false` с причиной, а не тихая подмена.
        """
        from . import edition as edition_mod

        denial = edition_mod.feature_denial("community-hierarchy")
        if denial:
            return {"available": False, "reason": denial}
        rev = self.current_rev()
        if not rev:
            return {"available": False, "reason": "индекса нет"}
        try:
            from . import communities as communities_mod
        except ImportError as exc:  # noqa: BLE001 — сборка без модуля
            return {"available": False,
                    "reason": f"модуля communities.py нет в этой сборке ({exc.name})"}
        cache = getattr(self, "_communities_cache", None)
        if not isinstance(cache, dict) or cache.get("rev") != rev:
            cache = {"rev": rev, "data": None}
            self._communities_cache = cache
        data = cache.get("data")
        if data is None:
            try:
                data = communities_mod.build(self.graph, rev, levels=3, min_size=1,
                                             mode="paths")
            except Exception as exc:  # noqa: BLE001 — причина названа
                return {"available": False,
                        "reason": f"иерархия не построена: {type(exc).__name__}: {exc}"}
            cache["data"] = data
        if not data.get("ok"):
            return {"available": False,
                    "reason": str(data.get("detail") or data.get("reason") or "иерархия пуста")}
        levels = data.get("levels") or []
        if not levels:
            return {"available": False, "reason": "уровней нет"}
        index = min(2, len(levels) - 1)
        items = list(levels[index].get("items") or [])
        extra_words: list[str] = []
        try:
            added, _hits = self._glossary().expand(query)
            extra_words = list(added)
        except Exception:  # noqa: BLE001 — словарь не повод не прикладывать отчёты
            extra_words = []
        picked, matched = communities_mod.rank_reports(items, query, limit=limit,
                                                       extra_words=extra_words)
        compact: list[dict[str, Any]] = []
        for item in picked:
            compact.append({
                "community_id": item.get("community_id"),
                "level": item.get("level"),
                "title": item.get("title"),
                "files": item.get("files"),
                "summary": item.get("summary"),
                "basis": item.get("basis"),
                "top": item.get("top"),
                "matched_tokens": item.get("matched_tokens") or [],
                "matched_members": item.get("matched_members", 0),
                "findings": item.get("findings") or [],
                "members_sample": list(item.get("members") or [])[:5],
            })
        return {
            "available": True,
            "mode": data.get("mode"),
            "level": index,
            "levels": len(levels),
            "communities": len(items),
            "digest": data.get("digest"),
            "matched_tokens": matched,
            "items": compact,
        }

    def op_bench_run(self, path: str = "", k: int = 5, limit: int = 0,
                     include_context: bool = False, baseline: str = "",
                     split: str = "dev", seed: int = 0,
                     read_position: int = 1) -> dict:
        """88. Оценочный прогон: размеченный набор вопросов против текущего индекса.

        Зачем операция, а не ещё один разовый инструмент. «Поиск стал лучше» —
        утверждение о числе. Разовые замеры знали ровно одну меру каждый и жили
        вне контракта ответа: у них не было ни ревизии в конверте, ни отказа по
        изданию. Здесь тот же путь, что у агента: вопросы набора идут через
        операции чтения ЭТОГО фасада, а вердикты считает судья без модели.

        Что измеряется — и что нет. Вердикты относятся к ПОИСКУ: попал ли в
        выдачу файл, сам узел или строка определения, найдены ли доказанные
        вызыватели, достаточен ли извлечённый контекст. Ответа модели здесь
        нет, и «промах» означает «выдача не содержит эталона», а не «ответ
        неверен». Вопрос без вердикта (`unknown`: операция отказала, символа
        нет в индексе) в знаменатель не входит — иначе сломанный прогон читался
        бы как плохой поиск.

        Эталон строгий. Если записанная строка определения уехала, попадание по
        строке не засчитывается, а расхождение видно: `truth` у строки и
        `truth_drift` в сводке. Набор, который молча следует за индексом,
        измерял бы индекс сам по себе.

        Набор по умолчанию — `bench/eval.yaml` в корне корпуса (схема описана в
        `src/ragraf/bench.py`); другой набор — именем в `path`. `k` — сколько
        хитов выдачи смотрит судья, `limit` — сколько вопросов прогонять (0 —
        все), `include_context` — вернуть текст извлечённых чанков (дорого по
        размеру ответа; нужно инструментам прогона, а не агенту).

        Доверие к числу: `split` — какие вопросы исполнять: `dev` (по умолчанию;
        вопросы с `split: holdout` не используются при настройке), `holdout` или
        `all` (явно всё). `baseline` — путь к JSON прошлого прогона: в ответе
        появляется `bootstrap` — парный percentile bootstrap разницы баллов
        (hit=1, partial=0.5, miss=0) по ВОПРОСАМ (повторы усредняются), 95 %
        интервал, `significant` и `same_set` по SHA-256 набора. `seed` — зерно
        bootstrap (0 — константа BOOTSTRAP_SEED). В ответе всегда есть
        `set.sha256`, `set.holdout_sha256`, `set.splits`, `config.rev`,
        `config.split`, `config.seed` и сырые `rows` — по ним прогон
        воспроизводится и сравнивается с другим.

        Возможность издания enterprise (`bench-harness`): без действующей
        лицензии операция отвечает отказом с причиной.
        """
        env = self.make_env("bench_run")
        bench, refusal = self._feature_module("bench_run", "bench", "bench-harness")
        if refusal is not None:
            return refusal
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        split = str(split or "dev")
        if split not in bench.SPLIT_SELECTIONS:
            env.found = False
            env.error = f"split={split!r}, ожидается одно из {list(bench.SPLIT_SELECTIONS)}"
            return env.to_dict()
        target = Path(path) if path else Path(self.cfg.root) / bench.SET_NAME
        if not target.is_file():
            env.found = False
            env.error = f"набор вопросов не найден: {util.to_posix(str(target))}"
            env.extra["suggest"] = ["bench_run с путём к набору в path", "quality_suite"]
            return env.to_dict()
        data, problems = bench.load_set(target)
        if problems:
            # Схема закрытая: набор с лишним ключом или без эталона не
            # «прочитается как получится» — иначе часть вопросов мерилась бы
            # без цели, и сводка называла бы это поиском.
            shown = "; ".join(problems[:20])
            if len(problems) > 20:
                shown += f"; … всего {len(problems)}"
            env.found = False
            env.error = f"набор вопросов не прошёл схему: {shown}"
            env.result = {"problems": problems}
            return env.to_dict()
        all_questions = list(data.get("questions") or [])
        total = len(all_questions)
        questions = [q for q in all_questions
                     if split == "all" or str(q.get("split") or "dev") == split]
        selected = len(questions)
        if int(limit or 0) > 0:
            questions = questions[:int(limit)]
        try:
            result = bench.run(self, questions, k=k,
                               include_context=bool(include_context),
                               root=self.cfg.root, split="all",
                               read_position=int(read_position or 1))
        except Exception as exc:  # noqa: BLE001 — причина названа, не трассировка
            result = {"ok": False,
                      "reason": f"прогон не выполнен: {type(exc).__name__}: {exc}"}
        result["set"] = {
            "path": util.to_posix(str(target)), "schema": data.get("schema"),
            "fixed_at": data.get("fixed_at"), "source": data.get("source"),
            "total": total, "selected": selected,
            "sha256": bench.set_sha256(data),
            "holdout_sha256": bench.holdout_sha256(data),
            "splits": bench.split_counts(data),
        }
        result["config"] = {
            "rev": rev, "k": k, "limit": int(limit or 0),
            "include_context": bool(include_context), "split": split,
            "seed": int(seed or bench.BOOTSTRAP_SEED),
            "read_position": int(read_position or 1),
        }
        if str(baseline or ""):
            try:
                base_path = Path(str(baseline))
                base_raw = _json.loads(base_path.read_text(encoding="utf-8"))
                base_data = (base_raw.get("result")
                             if isinstance(base_raw, dict)
                             and isinstance(base_raw.get("result"), dict) else base_raw)
                if not isinstance(base_data, dict) or "rows" not in base_data:
                    raise ValueError("в JSON нет результата прогона (rows)")
                result["bootstrap"] = bench.compare_runs(
                    result, base_data, seed=int(seed or bench.BOOTSTRAP_SEED),
                    split=split)
            except Exception as exc:  # noqa: BLE001 — причина названа
                result["bootstrap"] = {
                    "error": f"baseline не прочитан: {type(exc).__name__}: {exc}"}
        env.result = result
        env.found = bool(result.get("ok")) and bool(questions)
        if not env.found:
            env.error = str(result.get("reason") or "в наборе нет вопросов")
            return env.to_dict()
        summary = result.get("summary") or {}
        env.extra["measures"] = "retrieval"
        env.extra["model_free"] = True
        if len(questions) < selected:
            env.limits.append(
                f"прогнано {len(questions)} из {selected} вопросов (limit)")
        if split != "all":
            env.limits.append(
                f"split={split}: исполнено {selected} из {total} вопросов набора; "
                "вопросы holdout не используются при настройке")
        boot = result.get("bootstrap") if isinstance(result, dict) else None
        if isinstance(boot, dict) and boot.get("error"):
            env.limits.append(f"bootstrap: {boot['error']}")
        if isinstance(boot, dict) and boot.get("same_set") is False:
            env.limits.append(
                "bootstrap: SHA-256 набора baseline и текущего различаются — "
                "разница мер смешивает смену набора и смену поиска")
        if summary.get("unknown"):
            env.limits.append(
                f"вопросов без вердикта: {summary['unknown']} — в долю попаданий "
                "они не входят")
        if summary.get("truth_drift"):
            env.limits.append(
                f"эталон разошёлся с файлами корпуса: {summary['truth_drift']} — "
                "обновите набор, иначе мера относится к прошлому состоянию")
        return env.to_dict()

    def op_quality_pair(self, from_run: int = 0, to_run: int = 0,
                        reruns: dict | str | None = None) -> dict:
        """50. Парный прогон: те же фиксированные кейсы, два прогона, вердикт по кейсам.

        Зачем отдельная операция, а не ветка `quality_diff`. `quality_diff`
        сравнивает ПОКАЗАТЕЛИ ИНДЕКСА и намеренно не выносит вердикт между
        ревизиями: правка кода законно меняет числа (см. docstring выше). Здесь
        вопрос другой и вердикт обязателен: «тот же набор вопросов отвечается
        хуже или лучше». Поэтому рядом живут два ответа, и различие названо в
        самом ответе полем `differs_from_quality_diff`, а не только в документах.

        Блокирующее правило: если хотя бы один ранее проходивший кейс упал, общий
        вердикт НЕ может быть «не хуже». Среднее скрыло бы ровно тот случай, ради
        которого парный прогон и делается.

        Ничего не пишется: прогоны уже записаны `quality_suite`, здесь только
        чтение журнала и сравнение блоков `cases`.

        Классификация флипа: `reruns` — словарь `{case_id: [статусы повторов]}`
        или `{case_id: {"statuses": [...], "owner": "..."}}` (JSON-строка тоже
        принимается). Каждый перевёрнутый кейс получает `classification`:
        `<3` повторов — `needs_reruns` (блок), все `fail` — `regression`
        (`action=fix`), ровно один `fail` из >=3 — `flaky` (`block=false`,
        `debt=true`, `quarantine_allowed=true`, нужен владелец), 2+ не все —
        `mixed` (блок и ещё прогоны). Без `reruns` поведение прежнее: `worse`
        и блок; если все регрессии классифицированы `flaky` — вердикт `flaky`.
        """
        env = self.make_env("quality_pair", provenance="journal")
        quality_mod, refusal = self._feature_module(
            "quality_pair", "quality_loop", "quality-loop")
        if refusal is not None:
            return refusal
        parsed_reruns = None
        if reruns not in (None, ""):
            if isinstance(reruns, str):
                try:
                    parsed_reruns = _json.loads(reruns)
                except Exception as exc:  # noqa: BLE001 — причина названа
                    env.found = False
                    env.error = f"reruns не JSON: {type(exc).__name__}: {exc}"
                    return env.to_dict()
            else:
                parsed_reruns = reruns
            if not isinstance(parsed_reruns, dict):
                env.found = False
                env.error = ("reruns должен быть объектом "
                             "{case_id: статусы_или_{statuses, owner}}")
                return env.to_dict()
        try:
            data = quality_mod.pair_runs(
                quality_mod.Sources.from_facade(self),
                from_run=int(from_run or 0),
                to_run=int(to_run or 0),
                reruns=parsed_reruns,
            )
        except quality_mod.QualityRefusal as exc:
            data = {"ok": False, "reason": str(exc)}
        except Exception as exc:  # noqa: BLE001 — причина названа
            data = {"ok": False,
                    "reason": f"сравнение не выполнено: {type(exc).__name__}: {exc}"}
        env.result = data
        env.found = bool(data.get("ok"))
        if not env.found:
            env.error = f"QualityPairRefusal: {data.get('reason') or 'сравнение не выполнено'}"
            env.extra["suggest"] = ["quality_suite", "quality_diff"]
        else:
            env.extra["verdict"] = data.get("verdict")
            env.extra["pair_basis"] = data.get("pair_basis")
            env.extra["regressions"] = list(data.get("regressions") or [])
            env.extra["same_state"] = bool(data.get("same_state"))
            env.extra["blocked"] = bool(data.get("blocked"))
            env.extra["quarantine_allowed"] = list(data.get("quarantine_allowed") or [])
        self._record_external(
            "quality_pair",
            {**data, "reason": data.get("reason") or "сравнение выполнено"},
        )
        return env.to_dict()

    def op_quality_prune(self, keep: int | None = None, dry_run: bool = True,
                         confirm: bool = False) -> dict:
        """49. Прореживание журнала прогонов качества: копия, подтверждение, номера.

        Почему отдельная операция, а не автоматическая ротация. Предел
        `QUALITY_RUN_SOFT_LIMIT` объявлен давно, но удаление старых прогонов —
        необратимая операция, и решать её должен человек: автоматическая
        ротация стирала бы ровно то доказательство, которым обосновывают
        «стало хуже». Здесь по умолчанию — сухой прогон, без `confirm`
        удаления нет вовсе, а до удаления снимается копия журнала.

        Что удаляется и что нет. Только строки `quality_run` по явным номерам.
        Соседние таблицы журнала — история расхождений, ревизии, журнал
        событий — не трогаются: прореживание прогонов качества не имеет права
        уносить историю проекта.

        Умолчание `keep`. Если `keep` не передан, число берётся из предела
        журнала (`quality.prune_keep_default`, доля 1/25 от
        `QUALITY_RUN_SOFT_LIMIT`), а не из второго независимого числа: иначе
        предел и умолчание прореживания жили бы порознь, и приведение журнала
        «под предел» перестало бы это делать.
        """
        env = self.make_env("quality_prune", provenance="journal")
        quality_mod, refusal = self._feature_module("quality_prune", "quality_loop", "quality-loop")
        if refusal is not None:
            return refusal
        try:
            data = quality_mod.prune(
                quality_mod.Sources.from_facade(self),
                keep=None if keep is None else int(keep),
                dry_run=bool(dry_run),
                confirm=bool(confirm),
            )
        except quality_mod.QualityRefusal as exc:
            data = {"ok": False, "reason": str(exc)}
        except Exception as exc:  # noqa: BLE001 — причина названа
            data = {"ok": False,
                    "reason": f"прореживание не выполнено: {type(exc).__name__}: {exc}"}
        env.result = data
        env.found = bool(data.get("ok"))
        if not env.found:
            env.error = f"QualityPruneRefusal: {data.get('reason') or 'прореживание не выполнено'}"
            env.extra["suggest"] = ["quality_suite", "quality_diff", "index_status"]
        else:
            env.extra["dry_run"] = bool(data.get("dry_run"))
            env.extra["deleted"] = int(data.get("deleted") or 0)
            env.extra["would_delete"] = int(data.get("would_delete") or 0)
            # Предел журнала называется и на сухом прогоне: иначе «сколько
            # записей выше предела» считалось бы вручную по двум числам.
            for key in ("soft_limit", "keep_default", "excess"):
                if data.get(key) is not None:
                    env.extra[key] = int(data[key])
            env.extra["over_limit"] = bool(data.get("over_limit"))
            if data.get("backup"):
                env.extra["backup"] = str(data["backup"])
            for limit in data.get("limits") or []:
                env.limits.append(str(limit))
            if data.get("dry_run"):
                env.limits.append("сухой прогон: ничего не удалено, подтверждение не требовалось")
        self._record_external(
            "quality_prune",
            {**data, "reason": data.get("reason") or "прореживание журнала прогонов"},
        )
        return env.to_dict()

    # ---------------- инварианты: append-only набор (издание Pro) ----------------
    #
    # Почему отдельная возможность, а не продолжение `contract-pin`. Пин подписи
    # отвечает «не изменилось ли ОБЪЯВЛЕНИЕ операции»; инвариант отвечает «держится
    # ли СВОЙСТВО системы». Хеш описания ловит переименование параметра, но не
    # ловит удаление ограничения в другом файле: описание операции при этом цело,
    # а правило, на которое опирался клиент, исчезло. Общего у них только слово
    # «пин», и складывать два разных предмета в один набор значило бы потерять
    # различие между «контракт не менялся» и «свойство держится».

    def _invariant_store(self, module):
        """Хранилище набора: только контрольная база корпуса."""
        return module.InvariantStore(self.control, root=str(self.cfg.root))

    def _invariant_corpus_paths(self) -> dict[str, int]:
        """Пути корпуса для адреса происхождения — тем же сканером, что индекс.

        Секретоносные файлы и служебные каталоги сюда не попадают: адрес
        происхождения не может быть путём, который проект запрещает открывать.
        Число строк берётся у одного файла, когда он назван, — читать весь
        корпус ради проверки адреса не нужно.
        """
        from . import corpus as corpus_mod

        scanned = corpus_mod.scan(self.cfg, digest=False)
        return {util.to_posix(item.path): 0 for item in scanned.files}

    def _invariant_anchor(self, module, anchor: str, *, require_line: bool) -> str:
        """Проверить адрес происхождения; вернуть причину отказа или пустую строку."""
        paths = self._invariant_corpus_paths()
        root = Path(str(self.cfg.root))

        def _lines(relative: str) -> int:
            candidate = (root / relative).resolve()
            try:
                candidate.relative_to(root.resolve())
            except ValueError:
                return 0
            with candidate.open("rb") as handle:
                return sum(1 for _ in handle)

        return module.anchor_problem(anchor, paths, _lines, require_line=require_line)

    def _invariant_fresh(self, reindex: bool):
        """Свежесть для проб; после пересбора хранилища переоткрываются.

        Почему переоткрытие, а не только сброс кэша номера. Переиндексация
        заменяет файлы хранилищ (`graph.sqlite`), и соединение, открытое ДО неё,
        продолжает читать прежний файл: `rev.json` уже называет новую ревизию, а
        граф в руках фасада отвечает старой. Замер здесь: после пересбора проба
        видела ревизию `rev-0001` при активной `rev-0003` — то есть инвариант
        «связь есть» объявлялся нарушенным не потому, что связь исчезла, а
        потому, что её не было видно. Ложное нарушение хуже пропуска: оно
        откатывает здоровую мутацию.
        """
        from . import watch as watch_mod

        fresh = watch_mod.check(self.cfg, auto_reindex=bool(reindex), force=True,
                                use_cache=False)
        if fresh.reindexed:
            self._reopen_stores()
            self._rev_cache = None
        self._freshness = fresh.to_dict()
        return fresh

    def _invariant_reindex(self) -> dict:
        """Пересобрать индекс тем же путём, что все остальные (с записью прогона)."""
        return self._invariant_fresh(True).to_dict()

    def _invariant_sources(self, module, *, reindex: bool = False):
        """Состояние для проб: контрольная сумма, ревизия и чтение графа.

        Свежесть проверяется ПРИНУДИТЕЛЬНО (force): сразу после мутации кэш
        двадцатисекундной давности мог бы сказать «свежо» о состоянии, которого
        уже нет. Пересбор — только по явному требованию: проверка набора не
        имеет права молча переиндексировать чужой корпус.
        """
        fresh = self._invariant_fresh(bool(reindex))
        rev = self.current_rev() or ""
        graph = self.graph

        def _nodes(name: str, path: str = "", limit: int = 20) -> list[dict]:
            """Узлы по полному имени или по имени (плюс путь, если назван).

            Узлы-заглушки отбрасываются: индекс создаёт их для цели, которой в
            корпусе нет (`python:bar` без файла и строки). Заглушка удовлетворила
            бы инвариант «символ существует» после удаления символа — то есть
            ровно тот случай, ради которого набор и проверяется. Факт без
            `path:line` здесь не факт.
            """
            sql = ("SELECT node_id, name, fqn, path, start_line FROM node"
                   " WHERE rev_id = ? AND (fqn = ? OR name = ?)"
                   " AND path IS NOT NULL AND path <> ''")
            params: list[Any] = [rev, name, name]
            if path:
                sql += " AND path = ?"
                params.append(util.to_posix(path))
            sql += " ORDER BY path ASC, start_line ASC LIMIT ?"
            params.append(limit)
            try:
                rows = graph.execute(sql, tuple(params)).fetchall()
            except Exception:  # noqa: BLE001 — граф может быть без нужной ревизии
                return []
            return [{"node_id": str(row["node_id"]), "name": str(row["name"] or ""),
                     "fqn": str(row["fqn"] or ""), "path": str(row["path"] or ""),
                     "line": int(row["start_line"] or 0)} for row in rows]

        def symbol_hits(name: str, path: str = "") -> list[dict]:
            return _nodes(name, path)

        def edge_hits(src: str, dst: str, kind: str) -> list[dict]:
            """Рёбра `источник → приёмник`: направление то же, что у `facade._bfs`.

            Развёрнутое направление здесь дало бы «связь есть» там, где её нет, —
            ровно та ошибка, из-за которой матрица смежности уже ломала PageRank.

            `kind="calls"` означает ЛЮБОЙ вызов (доказанный, вывод или встроенный),
            потому что в корпусе без Joern доказанных вызовов не бывает вовсе, и
            инвариант «foo вызывает bar» не должен падать от смены словаря. Вид
            доказательства остаётся в улике: `provenance=derived` видно клиенту,
            и выдать вывод за утверждение он не может.
            """
            kinds = (("calls", "calls_heuristic", "calls_builtin") if kind == "calls"
                     else (kind,))
            left = _nodes(src)
            right = _nodes(dst)
            if not left or not right:
                return []
            left_ids = [item["node_id"] for item in left]
            right_ids = [item["node_id"] for item in right]
            marks_l = ",".join("?" for _ in left_ids)
            marks_r = ",".join("?" for _ in right_ids)
            marks_k = ",".join("?" for _ in kinds)
            sql = ("SELECT src, dst, kind, provenance, evidence_path, evidence_line"
                   " FROM edge WHERE rev_id = ?"
                   f" AND kind IN ({marks_k})"
                   f" AND src IN ({marks_l}) AND dst IN ({marks_r})"
                   " ORDER BY evidence_path ASC, evidence_line ASC LIMIT 20")
            try:
                rows = graph.execute(sql, tuple([rev] + list(kinds) + left_ids + right_ids)).fetchall()
            except Exception:  # noqa: BLE001 — без рёбер ответ «не найдено», а не падение
                return []
            return [{"path": str(row["evidence_path"] or ""),
                     "line": int(row["evidence_line"] or 0),
                     "kind": str(row["kind"] or ""),
                     "provenance": str(row["provenance"] or "")} for row in rows]

        return module.Sources(
            root=str(self.cfg.root),
            rev_id=rev,
            stale=bool(fresh.stale),
            checksum_indexed=str(fresh.expected_hash or ""),
            checksum_current=str(fresh.corpus_hash or ""),
            capability=self.capability(),
            files=int(fresh.files_now or 0),
            symbol_hits=symbol_hits,
            edge_hits=edge_hits,
            note=str(fresh.note or ""),
        )

    def _invariant_refusal(self, env, module, exc) -> dict:
        """Отказ слоя инвариантов тем же конвертом, что отказ издания."""
        env.found = False
        env.error = f"InvariantRefusal: {exc.message}"
        env.extra["refused"] = {
            "code": exc.code,
            "reason": exc.message,
            **exc.detail,
        }
        return env.to_dict()

    def op_invariant_pin(self, key: str = "", statement: str = "",
                         probe: dict | str | None = None, source: str = "",
                         anchor: str = "", reason: str = "", agent: str = "") -> dict:
        """82. Записать инвариант: утверждение, проба, происхождение.

        Что это отвечает. «Что обязано держаться в этом проекте и чем это
        доказано» — до сих пор ответ жил абзацами доктрины и проверками чекера,
        то есть текстом, который нельзя перепроверить набором. Здесь ограничение
        становится фактом: у него есть ключ, утверждение, машинная проба и адрес
        происхождения `путь:строка`, который обязан существовать в корпусе.

        Почему проба обязательна и почему она из закрытого списка. Инвариант без
        пробы — обещание: его нельзя ни подтвердить, ни опровергнуть. Проба вне
        списка означала бы произвольный код в наборе; пять видов покрывают
        состояние индекса, символ, связь, объявленную проверку проекта и честное
        «не проверяется» с причиной.

        Набор append-only: второй пин на тот же ключ отвергается, правка записи
        невозможна на уровне базы. Снятие — два действия (`release`, затем
        `unpin`), и это не формальность: одно действие стирало бы различие между
        «ограничение убрали» и «ограничение потеряли».
        """
        env = self.make_env("invariant_pin", provenance="state")
        module, refusal = self._feature_module("invariant_pin", "invariants", "invariant-pin")
        if refusal is not None:
            return refusal
        if isinstance(probe, str):
            try:
                probe = _json.loads(probe)
            except _json.JSONDecodeError as exc:
                env.found = False
                env.error = f"InvariantRefusal: проба не разобрана как JSON: {exc}"
                return env.to_dict()
        try:
            problem = self._invariant_anchor(module, anchor, require_line=True)
            if problem:
                raise module.InvariantError("anchor_not_found", problem, {"anchor": anchor})
            data = self._invariant_store(module).pin(
                key=key, statement=statement, probe=probe or {}, source=source,
                anchor=anchor, reason=reason, actor=agent,
            )
        except module.InvariantError as exc:
            return self._invariant_refusal(env, module, exc)
        env.result = data
        env.found = True
        env.extra["key"] = data["key"]
        env.extra["status"] = data["status"]
        env.limits.append("набор append-only: запись не правится, снятие — две части (release, unpin)")
        return env.to_dict()

    def op_invariant_release(self, key: str = "", reason: str = "",
                             anchor: str = "", agent: str = "") -> dict:
        """83. Первая часть снятия: ограничение убрано из системы.

        Пока стоит только она, пин остаётся в наборе и продолжает проверяться.
        Это и есть различие, ради которого частей две: «решили убрать» и «убрали»
        — разные факты, и второй нельзя вывести из первого.

        Место удаления принимается как путь (строка необязательна): удалённой
        строки в файле уже нет, и требовать её существования значило бы требовать
        доказательства, которого не бывает.
        """
        env = self.make_env("invariant_release", provenance="state")
        module, refusal = self._feature_module("invariant_release", "invariants", "invariant-pin")
        if refusal is not None:
            return refusal
        try:
            problem = self._invariant_anchor(module, anchor, require_line=False)
            if problem:
                raise module.InvariantError("anchor_not_found", problem, {"anchor": anchor})
            data = self._invariant_store(module).release(
                key, reason=reason, evidence=anchor, actor=agent,
            )
        except module.InvariantError as exc:
            return self._invariant_refusal(env, module, exc)
        env.result = data
        env.found = True
        env.extra["status"] = data["status"]
        return env.to_dict()

    def op_invariant_unpin(self, key: str = "", mode: str = "release",
                           reason: str = "", reindex: bool = False,
                           agent: str = "") -> dict:
        """84. Вторая часть снятия: убрать из набора — только когда ограничения нет.

        Проверка перед снятием исполняет пробу записи по текущему состоянию.
        Три исхода, и они не смешиваются:

          * проба держится → отказ `constraint_present`: снять пин, не тронув
            систему, значит молча потерять ограничение;
          * проба нарушена → снятие разрешено (ограничения больше нет);
          * вердикта нет (устаревший индекс, проба `manual`) → отказ
            `unverifiable_constraint`: недоказанное отсутствие не разрешает снять.

        `mode=retire` — для утверждения, которое никогда не было настоящим: оно
        остаётся в журнале отозванным. Это не лазейка: retire записывает ДРУГОЙ
        факт («это не инвариант»), а не «ограничение убрано», и журнал его хранит.
        """
        env = self.make_env("invariant_unpin", provenance="state")
        module, refusal = self._feature_module("invariant_unpin", "invariants", "invariant-pin")
        if refusal is not None:
            return refusal
        try:
            store = self._invariant_store(module)
            row = store.by_key(key)
            if row is None:
                raise module.InvariantError("not_found", "инварианта с таким ключом нет",
                                            {"key": key})
            holds: bool | None = None
            if mode == "release":
                if row["kind"] == "manual":
                    holds = None
                else:
                    sources = self._invariant_sources(module, reindex=bool(reindex))
                    outcome = module.run_probe(row["probe"], sources)
                    if outcome.get("verdict") == "hold":
                        holds = True
                    elif outcome.get("verdict") == "broken":
                        holds = False
                    else:
                        holds = None
            data = store.unpin(key, mode=mode, reason=reason,
                               constraint_holds=holds, actor=agent)
        except module.InvariantError as exc:
            return self._invariant_refusal(env, module, exc)
        env.result = data
        env.found = True
        env.extra["status"] = data["status"]
        env.limits.append("запись остаётся в журнале: снятие не удаляет историю")
        return env.to_dict()

    def op_invariant_list(self, include_retired: bool = False) -> dict:
        """85. Что в наборе: активные, снятые, отозванные и последний вердикт.

        Пробы здесь НЕ исполняются: список — чтение реестра, а не проверка. Так
        два действия не смешиваются: «что объявлено» и «что держится сейчас».
        """
        env = self.make_env("invariant_list", provenance="state")
        module, refusal = self._feature_module("invariant_list", "invariants", "invariant-pin")
        if refusal is not None:
            return refusal
        try:
            store = self._invariant_store(module)
            rows = store.all()
            last = store.last_verdicts()
        except module.InvariantError as exc:
            return self._invariant_refusal(env, module, exc)
        active = [row for row in rows if row["status"] == "pinned"]
        rest = [row for row in rows if row["status"] != "pinned"]
        def _pack(row: dict) -> dict:
            out = dict(row)
            verdict = last.get(row["key"]) or {}
            out["last_verdict"] = str(verdict.get("verdict") or "")
            out["last_run"] = int(verdict.get("run_id") or 0)
            out["last_detail"] = str(verdict.get("detail") or "")
            return out
        data = {
            "active": [_pack(row) for row in active],
            "removed": [_pack(row) for row in rest] if include_retired else [],
            "active_total": len(active),
            "removed_total": len(rest),
            "runs": store.runs(5),
            "open_mutation": store.open_mutation(),
            "source_kind": "invariant",
        }
        env.result = data
        env.found = bool(active or rest)
        env.extra["active_total"] = len(active)
        env.extra["removed_total"] = len(rest)
        if not rows:
            env.limits.append("набор пуст: ни одно ограничение не объявлено")
        return env.to_dict()

    def op_invariant_verify(self, reindex: bool = False, record: bool = True) -> dict:
        """86. Перепроверить ВЕСЬ набор по текущему состоянию.

        Почему не «проверить изменённое». Список изменённых файлов отвечает на
        вопрос «что я трогал», а не «что теперь неверно». Пятая правка ломает
        ограничение в файле, которого она не касалась; проверка по диффу его не
        осмотрит и отрапортует успех. Поэтому набор читается целиком, и каждая
        проба заново смотрит на состояние.

        Вердикты: `hold` — весь набор держится; `partial` — часть записей не
        проверена (устаревший индекс, проба manual), и выдавать это за успех
        нельзя; `broken` — есть нарушение; `empty` — набор пуст, и `hold` тут
        был бы ложью.

        `reindex=true` пересобирает индекс перед проверкой (с записью прогона в
        реестр) и только тогда: молча переиндексировать корпус проверка не имеет
        права.
        """
        env = self.make_env("invariant_verify", provenance="state")
        module, refusal = self._feature_module("invariant_verify", "invariants", "invariant-pin")
        if refusal is not None:
            return refusal
        try:
            sources = self._invariant_sources(module, reindex=bool(reindex))
            data = module.verify(self._invariant_store(module), sources,
                                 record=bool(record))
        except module.InvariantError as exc:
            return self._invariant_refusal(env, module, exc)
        env.result = data
        env.found = True
        env.extra["verdict"] = data["verdict"]
        env.extra["broken_keys"] = data.get("broken_keys") or []
        env.extra["digest"] = data.get("digest")
        if data["verdict"] == "partial":
            env.limits.append("часть набора не проверена: вердикт partial, не hold")
        if data["verdict"] == "empty":
            env.limits.append("набор пуст: удерживать нечего")
        return env.to_dict()

    def op_invariant_mutation(self, action: str = "begin", mutation_id: str = "",
                              paths: list[str] | None = None, note: str = "",
                              reindex: bool = True, on_violation: str = "rollback",
                              agent: str = "") -> dict:
        """87. Мутация под охраной набора: снимок области, проверка, откат всей области.

        Зачем. Между «правка прошла» и «система цела» стоит проверка, а между
        «проверка нашла нарушение» и «система снова цела» — откат. Чинить
        найденное место на месте нельзя: починка оставляет состояние, которого
        никто не проверял, и следующая правка опирается на неизвестное.

        Область объявляется вызывающим (`paths`, шаблоны по POSIX-пути). Файлы
        области снимаются ДО правки в `.ragraf/mutations/<id>/`, то есть вне
        корпуса: снимок не двигает контрольную сумму. Файлы, изменённые вне
        области, называются в ответе — их копии нет, и обещать их возврат было
        бы ложью.

        `commit` проверяет набор (при `reindex=true` — после пересбора индекса:
        иначе пробы читали бы прошлое) и при нарушении возвращает ВСЮ область.
        `on_violation=accept` существует для осознанно принятого нарушения: без
        него инструмент пришлось бы обходить.
        """
        env = self.make_env("invariant_mutation", provenance="state")
        module, refusal = self._feature_module("invariant_mutation", "invariants", "invariant-pin")
        if refusal is not None:
            return refusal
        action = str(action or "begin")
        if action not in module.MUTATION_ACTIONS:
            env.found = False
            env.error = (f"InvariantRefusal: действие {action!r} вне списка "
                         f"({', '.join(module.MUTATION_ACTIONS)})")
            return env.to_dict()
        if on_violation not in module.ON_VIOLATION:
            env.found = False
            env.error = (f"InvariantRefusal: on_violation {on_violation!r} вне списка "
                         f"({', '.join(module.ON_VIOLATION)})")
            return env.to_dict()
        from . import corpus as corpus_mod

        store = None
        try:
            store = self._invariant_store(module)
            if action == "list":
                data = {"mutations": store.mutations(20), "source_kind": "invariant_mutation"}
                env.result = data
                env.found = bool(data["mutations"])
                return env.to_dict()
            if action == "begin":
                patterns = [str(item) for item in (paths or []) if str(item).strip()]
                if not patterns:
                    raise module.InvariantError(
                        "scope_required",
                        "мутация без объявленной области не откатывается: назовите paths",
                    )
                scanned = corpus_mod.scan(self.cfg, digest=True)
                by_path = {util.to_posix(item.path): item for item in scanned.files}
                scope = module.match_scope(list(by_path), patterns)
                # Пустое совпадение не отказ: мутация может ДОБАВИТЬ первый файл
                # области, и откат обязан убрать его. Но ответ называет число
                # снятых файлов: опечатка в шаблоне видна, а не скрыта.
                files = [by_path[path] for path in scope]
                # Манифест хранит отпечаток ВСЕГО корпуса: иначе файлы вне
                # области выглядели бы «добавленными» и попадали бы в отчёт
                # как чужие правки. Копия снимается только с области.
                manifest = module.mutation_manifest(
                    [{"path": item.path, "sha256": item.sha256, "bytes": item.bytes}
                     for item in scanned.files], patterns)
                started = store.add_mutation(scope=patterns, manifest=manifest,
                                             note=note, actor=agent)
                try:
                    saved = module.snapshot_files(
                        str(self.cfg.root), started["mutation_id"],
                        [{"path": item.path, "sha256": item.sha256, "bytes": item.bytes}
                         for item in files])
                except module.InvariantError as exc:
                    store.close_mutation(started["mutation_id"], status="failed",
                                         detail={"reason": exc.message, "code": exc.code})
                    module.cleanup_snapshot(str(self.cfg.root), started["mutation_id"])
                    raise
                started.update({"files": len(saved),
                                "bytes": int(sum(v["bytes"] for v in saved.values())),
                                "patterns": patterns,
                                "matched": len(scope)})
                env.result = started
                env.found = True
                env.extra["mutation_id"] = started["mutation_id"]
                env.limits.append("снимок области: файлы вне области не откатываются "
                                  "и называются при commit")
                if not scope:
                    env.limits.append("область не совпала ни с одним существующим файлом: "
                                      "откат затронет только добавленные")
                return env.to_dict()
            row = store.mutation(mutation_id)
            if row is None:
                raise module.InvariantError("not_found", "мутации с таким id нет",
                                            {"mutation_id": mutation_id})
            if row["status"] != "open":
                raise module.InvariantError(
                    "not_open", f"мутация в состоянии {row['status']}: действие неприменимо",
                    {"mutation_id": mutation_id, "status": row["status"]})
            scanned = corpus_mod.scan(self.cfg, digest=True)
            after = {util.to_posix(item.path): item.sha256 for item in scanned.files}
            before = dict((row.get("manifest") or {}).get("before") or {})
            patterns = list((row.get("manifest") or {}).get("scope") or row.get("scope") or [])
            if action == "abort":
                restored = module.restore_files(str(self.cfg.root), mutation_id,
                                                row.get("manifest") or {}, before, after,
                                                patterns)
                fresh = self._invariant_reindex() if reindex else None
                store.close_mutation(mutation_id, status="aborted",
                                     detail={"restore": restored,
                                             "reindexed": bool(fresh)})
                module.cleanup_snapshot(str(self.cfg.root), mutation_id)
                data = {"mutation_id": mutation_id, "status": "aborted",
                        "restore": restored,
                        "reindexed": bool(fresh),
                        "reindex_rev": (fresh or {}).get("reindex_rev") or "",
                        "source_kind": "invariant_mutation"}
                env.result = data
                env.found = True
                env.extra["status"] = "aborted"
                return env.to_dict()
            # commit: пересобрать (если велено), проверить набор, при нарушении — откат.
            sources = self._invariant_sources(module, reindex=bool(reindex))
            run = module.verify(store, sources, record=True)
            restore = None
            status = "accepted"
            if run["verdict"] == "broken" and on_violation == "rollback":
                # Переснять состояние ПОСЛЕ проверки: за время проверки в дерево
                # могла прийти другая правка, и откатывать надо то, что видно.
                fresh_scan = corpus_mod.scan(self.cfg, digest=True)
                now_map = {util.to_posix(item.path): item.sha256 for item in fresh_scan.files}
                restore = module.restore_files(str(self.cfg.root), mutation_id,
                                               row.get("manifest") or {}, before, now_map,
                                               patterns)
                after_reindex = None
                if reindex:
                    # Индекс описывает откаченное состояние только после пересбора:
                    # иначе следующий агент прочитал бы мутацию, которой уже нет.
                    after_reindex = self._invariant_reindex()
                status = "rolled_back" if restore.get("complete") else "partial_rollback"
                detail = {"verdict": run["verdict"], "broken_keys": run["broken_keys"],
                          "restore": restore, "run_id": run["run_id"],
                          "reindexed_after": bool(after_reindex),
                          "reindex_rev": (after_reindex or {}).get("reindex_rev") or ""}
            else:
                detail = {"verdict": run["verdict"], "broken_keys": run["broken_keys"],
                          "run_id": run["run_id"], "accepted_on_violation":
                          bool(run["verdict"] == "broken")}
            store.close_mutation(mutation_id, status=status, detail=detail,
                                 run_id=int(run["run_id"] or 0))
            module.cleanup_snapshot(str(self.cfg.root), mutation_id)
            data = {"mutation_id": mutation_id, "status": status,
                    "verdict": run["verdict"], "broken_keys": run["broken_keys"],
                    "unverified_keys": run["unverified_keys"],
                    "restore": restore, "digest": run["digest"],
                    "run_id": run["run_id"], "source_kind": "invariant_mutation"}
            env.result = data
            env.found = True
            env.extra["status"] = status
            env.extra["verdict"] = run["verdict"]
            env.extra["rolled_back"] = status in ("rolled_back", "partial_rollback")
            if status == "partial_rollback":
                env.limits.append("откат неполный: названы файлы вне области и проблемы снимка")
            if run["verdict"] == "partial":
                env.limits.append("вердикт partial: часть набора не проверена, откат не выполнялся")
            return env.to_dict()
        except module.InvariantError as exc:
            return self._invariant_refusal(env, module, exc)

    # ---------------- общий индекс команды (издание Pro) ----------------
    #
    # Почему операции есть в фасаде, хотя служба живёт отдельным процессом.
    # Единица возможности в базовой линии изданий — ОПЕРАЦИЯ фасада; объявить
    # возможность без операций нельзя (данные этого не допускают), а «объявлено,
    # но не позвать» было бы обещанием без проверки. Сам сервер — процесс
    # (`python -m ragraf.shared_index serve`), а не операция: он не возвращает
    # ответ и живёт до остановки.
    #
    # В сборке Community модуля `shared_index.py` нет вовсе (закрытая часть
    # издания), поэтому здесь стоит `_feature_module`: клиент получает отказ с
    # причиной «модуля нет в этой сборке», а не ModuleNotFoundError с трассировкой.

    def op_shared_index_status(self) -> dict:
        """Состояние публикации корпуса: открыт ли он для чтения и кто допущен.

        Читает только таблицы `pro_share` и `pro_share_acl` собственного корпуса.
        Ни один путь этой машины наружу не уходит: ответ — имена, даты и адрес
        привязки, а не файлы.
        """
        env = self.make_env("shared_index_status", provenance="config")
        shared, refusal = self._feature_module(
            "shared_index_status", "shared_index", "общий индекс команды"
        )
        if refusal is not None:
            return refusal
        try:
            data = shared.status_report(self.cfg)
            env.result = data
            env.found = True
            env.extra["published"] = bool(data.get("published"))
            env.extra["acl_count"] = len(data.get("acl") or [])
            env.extra["allowed_operations"] = list(data.get("operations") or [])
        except Exception as exc:  # noqa: BLE001 — причина названа, а не спрятана
            env.found = False
            env.error = f"SharedIndexError: {type(exc).__name__}: {exc}"
        return env.to_dict()

    def op_shared_index_publish(self, action: str = "open", label: str = "",
                                port: int = 0, note: str = "") -> dict:
        """Открыть/закрыть публикацию корпуса или изменить допуск клиента.

        `action`: `open` | `close` | `grant` | `revoke`. Действия разделены
        намеренно: «выдать допуск» и «открыть индекс наружу» — разные решения
        владельца, и одно не должно следовать из другого.

        Порт по умолчанию берётся из модуля: 0 здесь означает «как объявлено»,
        а не «любой свободный». Привязка по умолчанию — loopback; выход в сеть
        требует явного флага у сервера (`--allow-network`), а не значения в
        состоянии публикации.
        """
        if not isinstance(port, int) or port < 0 or port > 65535:
            raise ValueError(f"port={port!r}: ожидается число 0..65535")
        env = self.make_env("shared_index_publish", provenance="config")
        shared, refusal = self._feature_module(
            "shared_index_publish", "shared_index", "общий индекс команды"
        )
        if refusal is not None:
            return refusal
        try:
            data = shared.publish(
                self.cfg, action=str(action or "open"), label=str(label or ""),
                port=int(port) or shared.DEFAULT_PORT, note=str(note or ""),
                by=f"facade:{self.agent or self.tool}",
            )
            env.result = data
            env.found = bool(data.get("published"))
            env.extra["published"] = bool(data.get("published"))
            env.extra["acl_count"] = len(data.get("acl") or [])
            if not env.found:
                env.limits.append(
                    "корпус закрыт: удалённые запросы получат отказ с причиной"
                )
        except Exception as exc:  # noqa: BLE001 — причина названа
            env.found = False
            env.error = f"SharedIndexRefusal: {type(exc).__name__}: {exc}"
        return env.to_dict()

    def op_shared_index_query(self, operation: str, params: dict | None = None,
                              url: str = "", timeout: float = 30.0) -> dict:
        """Задать вопрос опубликованному индексу по адресу.

        Токен доступа берётся ТОЛЬКО из переменной окружения
        `RAGRAF_SHARE_TOKEN`: параметр операции попадает в журнал обращений
        (дайджест первичного аргумента), и секрет там оказаться не должен.

        Свежесть удалённого индекса приходит в `result.freshness` и повторяется
        в `extra.remote`: клиент обязан видеть, что ответ получен о состоянии
        кода на машине владельца, а не о своей.
        """
        if not str(url or "").strip():
            raise ValueError("url: адрес опубликованного индекса обязателен")
        if not isinstance(params, dict) and params is not None:
            raise ValueError(f"params={type(params).__name__}: ожидается объект")
        env = self.make_env("shared_index_query", provenance="remote-index")
        shared, refusal = self._feature_module(
            "shared_index_query", "shared_index", "общий индекс команды"
        )
        if refusal is not None:
            return refusal
        # Локальная свежесть сохраняется отдельно: в конверте остаётся свежесть
        # УДАЛЁННОГО индекса (о ней и спросили), а своя не подменяется и не
        # выдаётся за чужую.
        local_freshness = self._freshness
        token = str(os.environ.get("RAGRAF_SHARE_TOKEN", "") or "").strip()
        if not token:
            env.found = False
            env.error = (
                "SharedIndexRefused: токен доступа не передан. Он читается из "
                "переменной окружения RAGRAF_SHARE_TOKEN и не принимается "
                "параметром операции: параметр попадает в журнал обращений"
            )
            env.extra["refused"] = {
                "kind": "auth",
                "reason": "токен доступа не передан",
                "variable": "RAGRAF_SHARE_TOKEN",
            }
            return env.to_dict()
        try:
            client = shared.ShareClient(str(url), token, timeout=float(timeout))
            data = client.call(str(operation), dict(params or {}))
            env.result = data
            env.found = not bool(data.get("error"))
            if data.get("error"):
                env.error = str(data["error"])
            remote = data.get("freshness")
            env.extra["remote"] = {
                "index_rev": data.get("index_rev"),
                "capability": data.get("capability"),
                "freshness": remote if isinstance(remote, dict) else None,
                "url": str(url),
            }
            # Внешняя свежесть ставится в поле freshness конверта, а локальная
            # называется рядом: две разные машины не должны сливаться в одно поле.
            env.extra["local_freshness"] = local_freshness
            if isinstance(remote, dict):
                env.freshness = remote
            for limit in data.get("limits") or []:
                env.limits.append(f"удалённый индекс: {limit}")
        except Exception as exc:  # noqa: BLE001 — причина названа
            env.found = False
            env.error = f"SharedIndexError: {type(exc).__name__}: {exc}"
        return env.to_dict()

    # ---------------- брокер секретов (уровень лицензии pro) ----------------
    #
    # Почему брокер живёт в фасаде, а не рядом с `vault_ops`. Гейт издания в этом
    # файле ОДИН (`_install_edition_gate`) и оборачивает методы `op_*`. Живи
    # брокер в `vault_ops` (как `secret_*`), проверку издания пришлось бы писать
    # второй раз, и первая же новая операция её бы забыла.
    #
    # Значение секрета проходит через ответ операции и НЕ попадает ни в журнал
    # обращений (там числа и хэш первичного аргумента), ни в журнал доступа (там
    # `ok` и причина). Это проверяется тестом, а не обещанием.

    def _broker_actor(self):
        """Участник операции брокера: имя клиента, вид и канал.

        Имя не выдумывается: если клиент себя не назвал, остаётся `unknown`, и это
        видно в журнале доступа — ровно как у хранилища секретов.
        """
        from . import vault as vault_mod

        label = str(getattr(self, "agent", "") or "").strip()
        via = "mcp" if label else "cli"
        return vault_mod.actor_from_env(via, label=label,
                                        client=str(getattr(self, "tool", "") or ""))

    def _broker_failed(self, env: Envelope, operation: str, exc: BaseException) -> dict:
        """Отказ брокера конвертом проекта: результат, ошибка и раздел `refused`.

        Отказ не исключение, а ответ: клиент получает код причины (`bad_ttl`,
        `lease_used`, `not_owner`), по которому отличает одно «нельзя» от
        другого, и запись в журнале доступа. Иначе агент видел бы одинаковое
        «не получилось» и шёл обходить.
        """
        code = str(getattr(exc, "code", "") or "broker_refusal")
        message = str(getattr(exc, "message", "") or exc)
        detail = dict(getattr(exc, "detail", {}) or {})
        env.result = {"state": "refused", "code": code, "reason": message, **detail}
        env.found = False
        env.error = f"BrokerRefusal: {message}"
        env.extra["refused"] = {
            "reason": message,
            "code": code,
            "operation": operation,
            "feature": "secret-broker",
            "edition": self.edition_state().effective,
            "suggest": ("что заведено в хранилище: ragraf_secret_list; что "
                        "запланировано: broker_rotate mode=status"),
        }
        self._record_external(operation, {"ok": False, "reason": message,
                                          "state": "refused"})
        return env.to_dict()

    def op_broker_issue(self, secret: str = "", agent: str = "",
                        ttl_minutes: int = 0, reason: str = "",
                        reveal: bool = True) -> dict:
        """Выдача секрета по запросу: аренда со сроком, распорядителем и причиной.

        Два случая и один вид аренды:

          * **себе** — нужен действующий доступ в хранилище; значение отдаётся
            сразу, если `reveal` истинно;
          * **другому агенту** — нужен статус распорядителя (автор записи или
            администратор). Значение при этом не возвращается: его получит
            названный агент своим вызовом.

        Погашение одноразовое, и это не вежливость клиента: повторный вызов по
        уже погашенной аренде получает `lease_used`, после смены значения —
        `lease_stale`, после истечения срока — `lease_expired`.

        `ttl_minutes=0` означает «как настроено» (`broker_default_ttl_minutes`),
        а не «бессрочно»: предел задан `broker_max_ttl_minutes`.
        """
        env = self.make_env("broker_issue", provenance="secrets")
        broker_mod, refusal = self._feature_module(
            "broker_issue", "broker", "secret-broker")
        if refusal is not None:
            return refusal
        try:
            data = broker_mod.issue(
                actor=self._broker_actor(),
                secret=str(secret or ""),
                agent=str(agent or ""),
                ttl_minutes=int(ttl_minutes or 0),
                reason=str(reason or ""),
                reveal=bool(reveal),
            )
        except broker_mod.BrokerError as exc:
            return self._broker_failed(env, "broker_issue", exc)
        except Exception as exc:  # noqa: BLE001 — причина названа, а не спрятана
            env.found = False
            env.error = f"BrokerError: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = bool(data.get("lease"))
        lease = data.get("lease") or {}
        env.extra["lease_id"] = str(lease.get("id") or "")
        env.extra["lease_state"] = str(lease.get("state") or "")
        env.extra["redeemed"] = bool(data.get("redeemed"))
        if data.get("redeemed"):
            env.extra["value_revealed"] = True
            env.limits.append(
                "значение выдано один раз: повтор вернёт lease_used, смена "
                "значения — lease_stale, истечение срока — lease_expired")
        self._record_external("broker_issue", {
            "ok": True,
            "reason": f"lease={env.extra['lease_state']}",
            "state": "ok",
        })
        return env.to_dict()

    def op_broker_rotate(self, secret: str = "", mode: str = "status",
                         every_days: int = 0, value: str = "",
                         reason: str = "") -> dict:
        """Плановая смена значения: `status` | `plan` | `run`.

        * `status` — что запланировано, что просрочено, сколько аренд действует.
          Ничего не пишет и считает по записям, доступным вызывающему: список
          чужих имён — уже сведение.
        * `plan` — задать срок смены для записи (автор записи или администратор).
        * `run` — сменить значение сейчас: новое значение берётся из `value` либо
          генерируется. Версия поднимается, ВСЕ аренды записи отзываются, а
          ответ значение не возвращает: его отдаёт погашение аренды.

        Порядок в `run` назван явно: сначала меняется значение, потом отзываются
        аренды. Обратный порядок оставил бы окно «аренда отозвана, значение
        старое». Обрыв между шагами безопасен: аренда помнит версию и откажет
        `lease_stale` вместо выдачи нового значения по старому разрешению.
        """
        env = self.make_env("broker_rotate", provenance="secrets")
        broker_mod, refusal = self._feature_module(
            "broker_rotate", "broker", "secret-broker")
        if refusal is not None:
            return refusal
        try:
            data = broker_mod.rotate(
                actor=self._broker_actor(),
                secret=str(secret or ""),
                mode=str(mode or "status"),
                every_days=int(every_days or 0),
                value=str(value or ""),
                reason=str(reason or ""),
            )
        except broker_mod.BrokerError as exc:
            return self._broker_failed(env, "broker_rotate", exc)
        except Exception as exc:  # noqa: BLE001 — причина названа, а не спрятана
            env.found = False
            env.error = f"BrokerError: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["mode"] = str(data.get("mode") or "")
        if env.extra["mode"] == "status":
            env.extra["overdue"] = list(data.get("overdue") or [])
            env.extra["planned"] = int(data.get("planned") or 0)
        else:
            env.extra["revoked_leases"] = int(data.get("revoked_leases") or 0)
        self._record_external("broker_rotate", {
            "ok": True,
            "reason": f"mode={env.extra['mode']}",
            "state": "ok",
        })
        return env.to_dict()

    # ---------------- обмен навыками (возможности skills-mcp и skill-exchange) ----------------
    #
    # Зачем отдельный слой. Каталог (`skills-catalog`) отвечает «что есть в
    # навыках проекта» и умеет читать своё. Обмен отвечает на другой вопрос:
    # «что есть у ВСЕХ моих клиентов и как перенести набор целиком, не потеряв
    # ни файла». Механика — `skillregistry.py` (источники), `skillpack.py`
    # (манифест), `skillx.py` (бандл), `harnesses.py` (запись в клиента).
    #
    # Границы: чтение источников ничего не меняет; экспорт не пишется в корпус
    # мимо `.ragraf/`; импорт не трогает чужие ключи конфигурации и делает
    # резервную копию каждого файла.

    def _skill_registry(self, extra: str = ""):
        """Реестр навыков корпуса и объявленных харнессов.

        `extra` — каталог, названный явно (через запятую): путь из аргумента,
        а не из объявления, и в отчёте он так и называется.
        """
        from . import skillregistry

        dirs = [item.strip() for item in str(extra or "").split(",") if item.strip()]
        return skillregistry.registry_from_config(self.cfg, extra_dirs=dirs)

    def _skillx_refusal(self, env, operation: str, feature: str, code: str,
                        reason: str, detail: dict | None = None) -> dict:
        """Конверт отказа обмена: код, причина, возможность (как у каталога)."""
        env.found = False
        env.error = f"SkillExchangeError: {code}: {reason}"
        env.extra["refused"] = {
            "reason": reason,
            "operation": operation,
            "feature": feature,
            "code": code,
            **(detail or {}),
        }
        return env.to_dict()

    def _skill_scanner(self):
        """Поиск значений хранилища в текстах навыка: имя записи, не значение.

        Хранилище недоступно — `None`, и вызывающий обязан назвать это
        предупреждением `secret_scan_unavailable`: молчаливый пропуск проверки
        хуже самой проверки.
        """
        from . import secretscan
        from . import vault as vault_mod

        try:
            store = vault_mod.Vault()
            values, _skipped, _health = secretscan.collect_values(store)
        except Exception:  # noqa: BLE001 — нет ключа/библиотеки — это причина
            return None
        if not values:
            return None
        pattern = secretscan.leak_pattern(values)

        def scan(text: str) -> tuple[str, str]:
            if not secretscan.scan_text(pattern, text):
                return "", ""
            for name, value in values.items():
                if value and value in text:
                    return name, "value_found"
            return "<unknown>", "value_found"

        return scan

    def op_skill_sources(self, extra: str = "") -> dict:
        """Источники навыков: корпус, харнессы, явный каталог — с причинами.

        Ответ говорит не только «сколько навыков», но и «почему источника нет»:
        `no_dir`, `empty`, `bad_name`, `name_mismatch`. Иначе агент видит пустой
        список и делает вывод «навыков нет» там, где их не нашли.
        """
        env = self.make_env("skill_sources")

        try:
            data = self._skill_registry(extra).catalog()
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"реестр навыков недоступен: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data["sources"]
        env.found = bool(data["sources"])
        env.extra["source"] = "skills"
        env.extra["schema"] = data["schema"]
        env.extra["total_sources"] = data["total_sources"]
        env.extra["available_sources"] = data["available_sources"]
        env.extra["total_skills"] = data["total_skills"]
        env.extra["publishable_skills"] = data["publishable_skills"]
        env.extra["note"] = data["note"]
        return env.to_dict()

    def op_skill_entry(self, uri: str = "") -> dict:
        """Запись навыка по SEP-2640: URI, frontmatter, файлы с хэшами."""
        env = self.make_env("skill_entry")
        from . import skillregistry

        try:
            data = self._skill_registry().entry(uri)
        except skillregistry.RegistryError as exc:
            return self._skillx_refusal(env, "skill_entry", "skills-mcp",
                                        exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"реестр навыков недоступен: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "skills"
        env.extra["skill"] = data.get("uri", "")
        return env.to_dict()

    def op_skill_export(self, bundle: str = "", source: str = "",
                        skills: str = "", instructions: str = "",
                        out: str = "", agent_id: str = "",
                        agent_name: str = "", agent_body: str = "",
                        extra: str = "", http_catalog: bool = False,
                        base_url: str = "") -> dict:
        """Собрать бандл навыков для переноса в другой харнесс.

        `bundle` — имя набора; `source` и `skills` — что именно берём (через
        запятую). В бандл входят только существующие навыки; выбор назван в
        ответе, чтобы «перенёс всё» можно было проверить списком.
        """
        env = self.make_env("skill_export")
        from . import skillpack, skillx

        root = self.cfg.root
        scanner = self._skill_scanner()
        agent = {
            "id": agent_id or skillpack.slug(bundle or ""),
            "name": agent_name or bundle or "",
            "description": agent_name or bundle or "",
            "mode": "primary",
            "permissions": {"skill": "allow", "edit": "ask", "bash": "ask"},
            "body": agent_body,
        }
        try:
            registry = self._skill_registry(extra)
            result = skillx.export_bundle(
                root, bundle, registry,
                sources=[s for s in str(source or "").split(",") if s.strip()],
                skills=[s for s in str(skills or "").split(",") if s.strip()],
                instructions=instructions or None,
                agent=agent if (agent_id or agent_name or agent_body) else None,
                out=out or None, scanner=scanner,
                index_rev=self.current_rev() or "",
                version=__version__,
            )
        except skillx.SkillxError as exc:
            return self._skillx_refusal(env, "skill_export", "skill-exchange",
                                        exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"экспорт бандла не выполнен: {type(exc).__name__}: {exc}"
            return env.to_dict()
        manifest = result["manifest"]
        env.result = {
            "bundle": result["bundle"],
            "name": manifest["name"],
            "content_digest": manifest["content_digest"],
            "skills": [{"name": item["name"], "source": item["source"],
                        "files": len(item["files"]), "bytes": item["bytes"]}
                       for item in manifest["skills"]],
            "totals": manifest["totals"],
        }
        if http_catalog:
            # Каталог пишется рядом с бандлом и живёт отдельно от него: клиент
            # со `skills.urls` догоняет изменения сам, без повторного импорта.
            from . import skillhttp

            try:
                env.result["catalog"] = skillhttp.write_catalog(
                    result["bundle"], base_url=base_url)
            except skillhttp.HttpError as exc:
                return self._skillx_refusal(env, "skill_export", "skill-exchange",
                                            exc.code, exc.message, exc.detail)
        env.found = True
        env.extra["source"] = "bundle"
        warnings = list(manifest.get("warnings") or [])
        if scanner is None:
            warnings.append({"code": "secret_scan_unavailable",
                             "note": "хранилище секретов недоступно: "
                                      "тексты не сверялись"})
        env.extra["warnings"] = warnings
        return env.to_dict()

    def op_skill_import(self, bundle: str = "", to: str = "",
                        materialize: bool = False, on_conflict: str = "skip",
                        project: bool = False, with_agent: bool = True,
                        dry_run: bool = True) -> dict:
        """Перенести бандл в харнесс: план (по умолчанию) или запись.

        Умолчание `dry_run=True` — не осторожность ради осторожности: импорт
        пишет файлы и правит чужую конфигурацию, и цена ошибки не в откате, а
        в том, что агент работает не с тем набором. Явное `dry_run=False` —
        осознанное «пиши».
        """
        env = self.make_env("skill_import")
        from . import harnesses, skillx

        target = str(to or "").strip()
        if not target:
            return self._skillx_refusal(env, "skill_import", "skill-exchange",
                                        "no_target",
                                        "не назван харнесс: укажите --to <slug>",
                                        {"known": sorted(harnesses.load(
                                            self.cfg.root))})
        try:
            result = skillx.import_bundle(
                self.cfg.root, bundle, target,
                materialize=bool(materialize),
                on_conflict=str(on_conflict or "skip"),
                project=bool(project), with_agent=bool(with_agent),
                dry_run=bool(dry_run),
            )
        except skillx.SkillxError as exc:
            return self._skillx_refusal(env, "skill_import", "skill-exchange",
                                        exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"импорт бандла не выполнен: {type(exc).__name__}: {exc}"
            return env.to_dict()
        plan_data = result["plan"]
        env.result = {
            "dry_run": result["dry_run"],
            "harness": plan_data["harness"]["id"],
            "shape": plan_data["shape"],
            "agent_id": plan_data["agent_id"],
            "root": plan_data["root"],
            "config": plan_data["config"],
            "counts": plan_data["counts"],
            "skipped": plan_data["skipped"],
            "manual": plan_data["manual"],
            "restart_required": plan_data["restart_required"],
            "verify": {"ok": result["verify"]["ok"],
                       "checked_files": result["verify"]["checked_files"],
                       "digest_ok": result["verify"]["digest_ok"]},
            "operation_id": (result.get("applied") or {}).get("operation_id", ""),
            "written": len((result.get("applied") or {}).get("written") or []),
        }
        env.found = True
        env.extra["source"] = "bundle"
        if result.get("applied"):
            env.extra["errors"] = result["applied"].get("errors") or []
        return env.to_dict()

    def op_skill_verify(self, bundle: str = "") -> dict:
        """Сверить бандл с манифестом: файлы, хэши, размеры, отпечаток."""
        env = self.make_env("skill_verify")
        from . import skillx

        try:
            data = skillx.verify_bundle(bundle)
        except skillx.SkillxError as exc:
            return self._skillx_refusal(env, "skill_verify", "skill-exchange",
                                        exc.code, exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"сверка бандла не выполнена: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = bool(data["ok"])
        env.extra["source"] = "bundle"
        return env.to_dict()

    def op_skill_sign(self, bundle: str = "", key: str = "") -> dict:
        """Подписать бандл ключом Ed25519 (уровень enterprise).

        Ключа нет — отказ `signing_unavailable`, а не «подписи нет, но
        выглядит как подписано». Проверка подписи живёт в `skill_verify`:
        подписанный бандл, у которого поехал байт, не пройдёт сверку и не
        будет импортирован.
        """
        env = self.make_env("skill_sign")
        from . import signing, skillx

        try:
            data = skillx.sign_bundle(bundle, key or None)
        except skillx.SkillxError as exc:
            return self._skillx_refusal(env, "skill_sign", "skill-attestation",
                                        exc.code, exc.message, exc.detail)
        except signing.SigningUnavailable as exc:
            return self._skillx_refusal(env, "skill_sign", "skill-attestation",
                                        "signing_unavailable", str(exc),
                                        {"bundle": str(bundle)})
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"подпись бандла не выполнена: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "bundle"
        return env.to_dict()

    def close(self) -> None:
        self.graph.close()
        self.lexvec.close()
        self.control.close()

    #: Виды связей, которые показывает карточка сущности.
    _CARD_KINDS = ("calls", "calls_heuristic", "instantiates", "extends",
                   "implements", "overrides", "references")

    def op_entity_card(self, name: str, limit: int = 20) -> dict:
        """Карточка сущности: кто она, кто над ней, кто под ней, кто её использует.

        ЗАЧЕМ. Ответ на вопрос «что это и с чем связано» сейчас собирается
        ШЕСТЬЮ вызовами (`symbol`, `callers`, `callees`, `references`,
        `impact`, чтение файла), и каждый возвращает свою половину картины:
        `symbol` не говорит, кто вызывает, `callers` — какое это поле, а
        `references` смешивает вызовы с обращениями к данным. Замер
        30.11.2026 (`_ab/COMPARE.md`): агент платил за это 4 641 токен и всё
        равно шёл читать файл.

        ЧТО ВОЗВРАЩАЕТСЯ
          * `identity` — вид, имя, полное имя, файл:строка, модификаторы,
            возвращаемый тип, параметры, описание, сводка потока управления;
          * `above` — тип-владелец, базы и интерфейсы, переопределяемые члены;
          * `below` — члены типа (для типа), наследники, переопределения;
          * `uses` — исходящие вызовы, создание объектов, обращения к полям с
            видом доступа (`read`/`write`), использованные типы;
          * `used_by` — входящие вызовы и обращения;
          * `counts` — числа по каждой части и доля доказанных связей.

        ЧЕСТНОСТЬ. Каждая связь несёт `provenance` и `confidence`; если связь
        получена по имени, а не по типу, это сказано в `note`. Карточка НЕ
        склеивает доказанное с выведенным: у них разные поля.

        НЕОДНОЗНАЧНОСТЬ. Если имя определено в нескольких файлах, ответ
        называет их списком `candidates` и работает по первому (канон выше
        копии). Молчаливый выбор одного из десяти — дефект: замер 14.10.2026
        на `cross_check` дал «связей 0» именно так.
        """
        env = self.make_env("entity_card")
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        raw = (name or "").strip()
        if not raw:
            env.found = False
            env.error = "не задано имя сущности"
            return env.to_dict()

        rows = self._symbol_rows(rev, raw, None, max(int(limit), 10))
        # `Пространство.Тип.Член` и `Тип.Член`: fqn в графе имеет вид
        # `путь:Имя`, поэтому полное имя ищется по свойствам узла.
        if not rows and "." in raw:
            member = raw.rsplit(".", 1)[-1]
            cand = self._symbol_rows(rev, member, None, max(int(limit), 10))
            owner_hint = raw.rsplit(".", 1)[0].rsplit(".", 1)[-1]
            narrowed = []
            for row in cand:
                props = row.get("props")
                try:
                    props = util.loads(props) if isinstance(props, str) else (props or {})
                except Exception:  # noqa: BLE001 — битые свойства не повод падать
                    props = {}
                qname = str(props.get("qname") or "")
                if qname.endswith(f".{member}") and owner_hint in qname:
                    narrowed.append(row)
            rows = narrowed or cand
        if not rows:
            env.found = False
            env.result = {"name": raw, "candidates": []}
            env.extra["suggest"] = ["symbol", "search"]
            return env.to_dict()

        seen: set[tuple[str, int]] = set()
        candidates = []
        for row in rows:
            key = (str(row.get("path") or ""), int(row.get("start_line") or 0))
            if key in seen:
                continue
            seen.add(key)
            candidates.append({
                "kind": row.get("kind"), "name": row.get("name"),
                "path": row.get("path"), "start_line": row.get("start_line"),
            })
        target = rows[0]
        node_id = str(target.get("node_id"))
        props = target.get("props")
        try:
            props = util.loads(props) if isinstance(props, str) else (props or {})
        except Exception:  # noqa: BLE001
            props = {}

        identity = {
            "kind": target.get("kind"),
            "name": target.get("name"),
            "qname": props.get("qname") or target.get("fqn"),
            "path": target.get("path"),
            "start_line": target.get("start_line"),
            "end_line": target.get("end_line"),
            "signature": target.get("signature"),
            "modifiers": props.get("modifiers") or [],
            "ret": props.get("ret"),
            "params": props.get("params") or [],
            "doc": props.get("doc"),
            "cf": props.get("cf"),
            "throws": props.get("throws") or [],
        }

        def _edge_rows(direction: str, kinds: tuple[str, ...]) -> list:
            marks = ",".join("?" for _ in kinds)
            if direction == "out":
                sql = ("SELECT e.kind AS kind, e.provenance AS provenance,"
                       " e.confidence AS confidence, e.evidence_path AS evidence_path,"
                       " e.evidence_line AS evidence_line, e.props AS props,"
                       " n.kind AS nkind, n.name AS nname, n.fqn AS nfqn,"
                       " n.path AS npath, n.start_line AS nline"
                       " FROM edge e LEFT JOIN node n"
                       " ON n.rev_id = e.rev_id AND n.node_id = e.dst"
                       " WHERE e.rev_id = ? AND e.src = ?"
                       f" AND e.kind IN ({marks})")
            else:
                sql = ("SELECT e.kind AS kind, e.provenance AS provenance,"
                       " e.confidence AS confidence, e.evidence_path AS evidence_path,"
                       " e.evidence_line AS evidence_line, e.props AS props,"
                       " n.kind AS nkind, n.name AS nname, n.fqn AS nfqn,"
                       " n.path AS npath, n.start_line AS nline"
                       " FROM edge e LEFT JOIN node n"
                       " ON n.rev_id = e.rev_id AND n.node_id = e.src"
                       " WHERE e.rev_id = ? AND e.dst = ?"
                       f" AND e.kind IN ({marks})")
            return self.graph.execute(sql, (rev, node_id, *kinds)).fetchall()

        def _brief(row: dict) -> dict:
            try:
                ep = util.loads(row["props"]) if row["props"] else {}
            except Exception:  # noqa: BLE001
                ep = {}
            item = {
                "kind": row["kind"], "name": row["nname"],
                "node_kind": row["nkind"], "path": row["npath"],
                "line": row["nline"],
                "provenance": row["provenance"],
                "confidence": round(float(row["confidence"] or 0), 2),
                "at": (f"{row['evidence_path']}:{row['evidence_line']}"
                       if row["evidence_path"] else ""),
            }
            for key in ("access", "via", "callee", "slot", "type"):
                if ep.get(key):
                    item[key] = ep[key]
            return item

        out_rows = [_brief(r) for r in _edge_rows("out", self._CARD_KINDS)]
        in_rows = [_brief(r) for r in _edge_rows("in", self._CARD_KINDS)]

        above = {
            "owner": props.get("owner"),
            "bases": [r for r in out_rows if r["kind"] in ("extends", "implements")],
            "overrides": [r for r in out_rows if r["kind"] == "overrides"],
        }
        below = {
            "members": [r for r in out_rows
                        if r["kind"] == "contains"],
            "derived": [r for r in in_rows if r["kind"] in ("extends", "implements")],
            "overridden_by": [r for r in in_rows if r["kind"] == "overrides"],
        }
        # Содержимое типа берётся отдельным запросом: `contains` не входит в
        # список видов карточки (он про структуру, а не про связи), но без
        # него на вопрос «кто под ней» ответа нет.
        if str(target.get("kind")) in ("class", "interface", "struct", "enum"):
            members = self.graph.execute(
                "SELECT n.kind AS nkind, n.name AS nname, n.path AS npath,"
                " n.start_line AS nline FROM edge e JOIN node n"
                " ON n.rev_id = e.rev_id AND n.node_id = e.dst"
                " WHERE e.rev_id = ? AND e.src = ? AND e.kind = 'contains'"
                " ORDER BY n.start_line LIMIT ?",
                (rev, node_id, int(limit)),
            ).fetchall()
            below["members"] = [
                {"kind": "contains", "name": r["nname"], "node_kind": r["nkind"],
                 "path": r["npath"], "line": r["nline"]}
                for r in members
            ]
        uses = {
            "calls": [r for r in out_rows if r["kind"] in ("calls", "calls_heuristic")],
            "instantiates": [r for r in out_rows if r["kind"] == "instantiates"],
            "fields": [r for r in out_rows
                       if r["kind"] == "references" and r.get("access")],
            "types": [r for r in out_rows
                      if r["kind"] == "references" and r.get("via") == "type"],
        }
        used_by = {
            "callers": [r for r in in_rows if r["kind"] in ("calls", "calls_heuristic")],
            "instantiated_by": [r for r in in_rows if r["kind"] == "instantiates"],
            "fields": [r for r in in_rows
                       if r["kind"] == "references" and r.get("access")],
            "references": [r for r in in_rows
                           if r["kind"] == "references" and not r.get("access")],
        }
        all_edges = out_rows + in_rows
        stated = sum(1 for r in all_edges if r.get("provenance") == "stated")
        derived = len(all_edges) - stated
        result = {
            "name": raw,
            "identity": identity,
            "above": above,
            "below": below,
            "uses": uses,
            "used_by": used_by,
            "counts": {
                "out": len(out_rows), "in": len(in_rows),
                "calls": len(uses["calls"]), "callers": len(used_by["callers"]),
                "members": len(below["members"]),
                "fields_read": sum(1 for r in uses["fields"]
                                   if r.get("access") == "read"),
                "fields_written": sum(1 for r in uses["fields"]
                                      if r.get("access") == "write"),
                "stated": stated, "derived": derived,
            },
            "candidates": candidates if len(candidates) > 1 else [],
        }
        notes: list[str] = []
        if len(candidates) > 1:
            notes.append(
                f"имя «{raw}» определено в {len(candidates)} местах — карточка "
                f"построена по первому ({target.get('path')}:{target.get('start_line')}); "
                f"уточните полным именем или путём")
        if derived and not stated:
            notes.append("все связи — вывод по имени, не доказательство (CPG нет)")
        result["note"] = notes
        env.result = result
        env.found = True
        env.extra["counts"] = result["counts"]
        self.attach_stale(env, [str(identity.get("path") or "")])
        return env.to_dict()

    def op_recheck(self, paths: str = "", claims: str = "") -> dict:
        """Recheck перед записью: живой ФАЙЛ против активной ревизии индекса.

        Зачем. Проверка записи против запроса подтверждает запись, но если сам
        запрос построен на устаревшем снимке, она подтверждает устаревшее — и
        выглядит двойной проверкой. Здесь перед действием читается файл с диска
        (sha256 байтов, без кэша) и сравнивается с `file.sha256` активной
        ревизии; заявки `путь:строка|иголка` проверяются по живому тексту.

        `paths` — пути через запятую или с новой строки. `claims` — заявки по
        строке: `путь:строка` или `путь:строка|иголка` (иголка сравнивается
        без учёта регистра). Вердикты пути: fresh | stale | missing |
        not_indexed | unreadable. Заявки: ok | stale_source | line_missing |
        needle_absent | missing | not_indexed | unreadable | bad_claim.
        `verified=true` только если все пути fresh и все заявки ok; при stale
        заявка НЕ подтверждается даже при совпавшей игле. Операция ничего не
        пишет и не переиндексирует: совет — ensure или reindex, затем
        перечитать источник. Возможность издания enterprise (`recheck-source`).
        """
        env = self.make_env("recheck")
        module, refusal = self._feature_module("recheck", "recheck", "recheck-source")
        if refusal is not None:
            return refusal
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        path_list = module.parse_paths(paths)
        claim_list = module.parse_claims(claims)
        if not path_list and not claim_list:
            env.found = False
            env.error = ("пусто: нужны paths (через запятую или строки) или claims "
                         "(путь:строка или путь:строка|иголка)")
            return env.to_dict()
        indexed = {str(row["path"]): str(row["sha256"] or "")
                   for row in self.graph.execute(
                       "SELECT path, sha256 FROM file WHERE rev_id = ?", (rev,))}
        try:
            data = module.check(Path(self.cfg.root), indexed, path_list, claim_list)
        except Exception as exc:  # noqa: BLE001 — причина названа, не трассировка
            env.found = False
            env.error = f"recheck не выполнен: {type(exc).__name__}: {exc}"
            return env.to_dict()
        data["rev"] = rev
        env.result = data
        env.found = True
        env.extra["verified"] = bool(data.get("verified"))
        if not data.get("verified"):
            stale = list(data.get("not_fresh") or [])
            bad_claims = [row["raw"] for row in data.get("claims") or []
                          if row.get("verdict") != "ok"]
            env.limits.append(
                "не подтверждено: " + ", ".join((stale + bad_claims)[:10]) +
                "; сначала ensure или reindex, затем перечитайте источник и постройте запрос заново")
        return env.to_dict()

    def op_fact_asof(self, at: str = "", namespace: str = "", subject: str = "",
                     predicate: str = "", limit: int = 50,
                     scope_id: str = "", cross_scope: str = "") -> dict:
        """Что было верно на момент `at`: версии, чей интервал его накрывал.

        Модель та же, что у документного слоя (`doc_asof`): интервал действия
        полуоткрытый `[valid_from, valid_to)`, NULL в конце — действует сейчас.
        Возвращаются и активная строка, и история: значение могло быть заменено
        позже, но тогда оно было правдой. `deleted_later` — версия забыта ПОСЛЕ
        `at`, `superseded_later` — заменена ПОСЛЕ `at`. Момент — число эпохи или
        дата `ГГГГ-ММ-ДД` (начало тех же суток UTC).
        """
        env = self.make_env("fact_asof")
        facts_mod, refusal = self._facts_store("fact_asof")
        if facts_mod is None:
            return refusal
        if not str(at or "").strip():
            return self._facts_refusal(
                env, "fact_asof", "bad_date",
                "не назван момент: нужно число эпохи или ГГГГ-ММ-ДД", {"at": ""})
        try:
            data = self._facts_fact_store(facts_mod).asof(
                at=at, namespace=namespace, subject=subject,
                predicate=predicate, limit=limit, scope_id=scope_id,
                cross_scope=cross_scope)
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_asof", exc.code, exc.message,
                                       exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data["facts"]
        env.found = bool(data["facts"])
        env.extra["source"] = "fact"
        env.extra["at"] = data["at"]
        env.extra["total"] = data["total"]
        return env.to_dict()

    def op_fact_timeline(self, fact_id: str = "", namespace: str = "",
                         subject: str = "", predicate: str = "",
                         limit: int = 200, scope_id: str = "",
                         cross_scope: str = "") -> dict:
        """Интервалы жизни факта и причины закрытия каждого — без догадок.

        Активная версия — интервал с `valid_to = None`; `action` говорит, чем
        закрыта прежняя: `replaced` или `forgotten`, и в `reason` — причина,
        названная при записи. Фильтр — по `fact_id` либо по ключу
        `namespace`/`subject`/`predicate`.
        """
        env = self.make_env("fact_timeline")
        facts_mod, refusal = self._facts_store("fact_timeline")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).timeline(
                fact_id=fact_id, namespace=namespace, subject=subject,
                predicate=predicate, limit=limit, scope_id=scope_id,
                cross_scope=cross_scope)
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_timeline", exc.code, exc.message,
                                       exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data["intervals"]
        env.found = bool(data["intervals"])
        env.extra["source"] = "fact"
        env.extra["total"] = data["total"]
        return env.to_dict()

    def op_fact_supersede(self, fact_id: str = "", value: str = "",
                          reason: str = "", valid_to: str = "",
                          confidence: float | None = None,
                          ttl_days: int | None = None,
                          expected_version: int | None = None,
                          importance: int | None = None,
                          scope_id: str = "", cross_scope: str = "") -> dict:
        """Явная замена факта С ПРИЧИНОЙ и датой окончания действия.

        Отличие от `fact_replace`: пустой `reason` — отказ `reason_required`
        («почему изменилось» — часть знания), а `valid_to` (ГГГГ-ММ-ДД или
        число эпохи) закрывает интервал НОВОГО значения. В истории прежней
        версии остаётся `reason` и ссылка `superseded_by = "{id}:v{версия}"`.
        """
        env = self.make_env("fact_supersede")
        facts_mod, refusal = self._facts_store("fact_supersede")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).supersede(
                fact_id=fact_id, value=value, reason=reason,
                valid_to=(valid_to or None), confidence=confidence,
                ttl_days=ttl_days, expected_version=expected_version,
                importance=importance, scope_id=scope_id,
                cross_scope=cross_scope,
            )
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_supersede", exc.code,
                                       exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "fact"
        return env.to_dict()

    def op_fact_contradictions(self, namespace: str = "", subject: str = "",
                               min_confidence: float = 0.8,
                               limit: int = 200, scope_id: str = "",
                               cross_scope: str = "") -> dict:
        """Отчёт противоречий: пары фактов одного субъекта с близкими
        предикатами, разными значениями и высокой уверенностью.

        «Активный» — не забытый; истёкший по сроку виден: TTL скрывает факт от
        выдачи, но не делает знание непротиворечивым. Пара — только при близких
        предикатах («цена» и «цена за штуку»); «цвет» и «размер» — разные
        свойства, а не противоречие. Каждая пара несёт провенанс обоих фактов.
        """
        env = self.make_env("fact_contradictions")
        facts_mod, refusal = self._facts_store("fact_contradictions")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).contradictions(
                namespace=namespace, subject=subject,
                min_confidence=min_confidence, limit=limit,
                scope_id=scope_id, cross_scope=cross_scope,
            )
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_contradictions", exc.code,
                                       exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data["pairs"]
        env.found = bool(data["pairs"])
        env.extra["source"] = "fact"
        env.extra["total"] = data["total"]
        env.extra["min_confidence"] = data["min_confidence"]
        if not data["pairs"]:
            env.extra["note"] = "противоречий не найдено: это ответ, а не ошибка"
        return env.to_dict()

    def op_fact_export(self, namespace: str = "", subject: str = "",
                       fact_id: str = "", scope_id: str = "",
                       cross_scope: str = "") -> dict:
        """Экспорт фактов: все версии и источники (идея fact-export-erase).

        Возвращает JSON-совместимый срез: `facts` (строки `fact`, включая
        забытые с `is_deleted=1`) и `history` (все строки `fact_history`) с
        провенансом, интервалами действия, `reason` и `superseded_by`.
        Фильтры `fact_id`, `subject`, `namespace`; пусто — весь корпус.
        Читающая операция: ничего не пишет. Пустой результат — ответ, не ошибка.
        """
        env = self.make_env("fact_export")
        facts_mod, refusal = self._facts_store("fact_export")
        if facts_mod is None:
            return refusal
        try:
            data = self._facts_fact_store(facts_mod).export(
                namespace=namespace, subject=subject, fact_id=fact_id,
                scope_id=scope_id, cross_scope=cross_scope)
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_export", exc.code,
                                       exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = bool(data["total_facts"] or data["total_history"])
        env.extra["source"] = "fact"
        return env.to_dict()

    def op_fact_erase(self, fact_id: str = "", subject: str = "",
                      namespace: str = "", reason: str = "",
                      confirm: bool = False, by: str = "",
                      scope_id: str = "", cross_scope: str = "") -> dict:
        """Физическое стирание фактов с подтверждением, бэкапом и аудитом.

        Необратимо: нужна причина (`reason_required`), область (`fact_id`,
        `subject` или `namespace`; пустой вызов — `scope_required`) и явное
        `confirm=True`; без него — отказ `confirmation_required` с
        предварительным счётом (ничего не удаляется). Бэкап стираемых строк —
        `<root>/.ragraf/backups/facts-erase-*.json` (неудача отменяет стирание:
        `backup_failed`); аудит — заметка `task=fact_erase`; проверка остатков
        FTS в ответе (`residual_fts`). `forget` остаётся мягким.
        """
        env = self.make_env("fact_erase")
        facts_mod, refusal = self._facts_store("fact_erase")
        if facts_mod is None:
            return refusal
        if getattr(self.control, "readonly", False):
            env.found = False
            env.error = "хранилище только для чтения: стирание невозможно"
            return env.to_dict()
        try:
            data = self._facts_fact_store(facts_mod).erase(
                fact_id=fact_id, subject=subject, namespace=namespace,
                reason=reason, confirm=bool(confirm),
                by=(by or self.agent or ""), scope_id=scope_id,
                cross_scope=cross_scope)
        except facts_mod.FactError as exc:
            return self._facts_refusal(env, "fact_erase", exc.code,
                                       exc.message, exc.detail)
        except Exception as exc:  # noqa: BLE001
            env.found = False
            env.error = f"память фактов недоступна: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.found = True
        env.extra["source"] = "fact"
        if data.get("audit_error"):
            env.limits.append(
                "аудит стирания не записан: " + str(data["audit_error"]))
        return env.to_dict()

    def op_answer_rubric(self, rubric: str = "", answers: str = "",
                         live: bool = False, limit: int = 5) -> dict:
        """Оценка ОТВЕТА по рубрике — отдельно от retrieval-вердиктов bench.

        Зачем. Вердикт поиска и качество ответа расходятся: при Recall@5=1,000
        ответ может не содержать обязанного факта или сослаться не туда. Здесь
        судья без модели: поведение (ответ / отказ / уточнение), покрытие
        обязательных фактов, точность цитат (`citations` против `invented`),
        допустимость источников и минимум цитат. Сводка — доля прошедших
        рубрику, покрытие фактов, точность и покрытие цитат, верные и ложные
        отказы.

        Входы. `answers` — файл сохранённых генераций (без модели, повторимо);
        `live` — вызвать `answer` по каждому сценарию (нужна настроенная
        модель; без неё сценарий в `unavailable`, а не в провале). Рубрика по
        умолчанию — `<корень>/bench/answer_rubric.yaml`.

        Возможность издания enterprise (`answer-generation`).
        """
        env = self.make_env("answer_rubric")
        module, refusal = self._feature_module("answer_rubric", "generate",
                                               "answer-generation")
        if refusal is not None:
            return refusal
        target = Path(rubric) if rubric else Path(self.cfg.root) / module.RUBRIC_DEFAULT
        if not target.is_file():
            env.found = False
            env.error = f"рубрика не найдена: {util.to_posix(str(target))}"
            env.extra["suggest"] = ["answer_rubric с путём к рубрике в rubric"]
            return env.to_dict()
        rubric_data, problems = module.load_rubric(target)
        if problems:
            env.found = False
            env.error = "рубрика не прошла схему: " + "; ".join(problems[:20])
            env.result = {"problems": problems}
            return env.to_dict()
        answers_data: dict = {"schema": 1, "answers": []}
        if answers:
            ans_path = Path(answers)
            if not ans_path.is_absolute() and not ans_path.is_file():
                candidate = Path(self.cfg.root) / answers
                if candidate.is_file():
                    ans_path = candidate
            answers_data, problems = module.load_answers(ans_path)
            if problems:
                env.found = False
                env.error = "ответы не прошли схему: " + "; ".join(problems[:20])
                env.result = {"problems": problems}
                return env.to_dict()
        elif live:
            records = []
            for scenario in rubric_data["scenarios"]:
                res = self.op_answer(scenario["question"], mode="auto", limit=limit)
                result = res.get("result") if isinstance(res.get("result"), dict) else {}
                code = str(result.get("code") or "")
                if not result and res.get("error"):
                    code = str(res.get("error")).split(":", 1)[0]
                records.append({
                    "id": scenario["id"],
                    "text": str(result.get("text") or result.get("answer") or ""),
                    "citations": list(result.get("citations") or []),
                    "invented": list(result.get("invented") or []),
                    "absent": bool(result.get("absent")),
                    "code": code,
                })
            answers_data = {"schema": 1, "answers": records}
        else:
            env.found = False
            env.error = ("нечего оценивать: укажите answers (файл сохранённых "
                         "ответов) или live=true (вызов answer по сценариям)")
            env.extra["suggest"] = ["answer_rubric с answers", "answer_rubric с live=true"]
            return env.to_dict()
        data = module.run_rubric(rubric_data, answers_data)
        env.result = data
        env.found = True
        env.extra["scenarios"] = int(data["summary"]["scenarios"])
        env.extra["passed"] = int(data["summary"]["passed"])
        env.extra["fixed_at"] = data["fixed_at"]
        env.limits.append(
            "рубрика оценивает текст ответа и его ссылки, а не истинность "
            "рассуждения; словоформы не нормализуются")
        return env.to_dict()

    def op_answer_validator_regressions(self, rubric: str = "",
                                        generations: str = "") -> dict:
        """Валидатор ответа включён/выключен на ОДНИХ сохранённых генерациях.

        Зачем. Faithfulness-гейт не бесплатен: отвергая ссылку вне выдачи или
        ответ без ссылок, он может отклонить и правильный ответ. Здесь видна
        ЦЕНА числом: исправления (сырой провал → с валидатором прошло),
        регрессии (сырой проход → валидатор отверг), ложные отказы валидатора,
        точность и покрытие цитат до и после — раздельно.

        Входы: `rubric` — та же рубрика, что у `answer_rubric` (по умолчанию
        `bench/answer_rubric.yaml`); `generations` — файл сырых генераций:
        текст модели и пассажи контекста (без них нельзя отличить
        подтверждённую ссылку от придуманной). Модель не нужна.

        Возможность издания enterprise (`answer-generation`).
        """
        env = self.make_env("answer_validator_regressions")
        module, refusal = self._feature_module(
            "answer_validator_regressions", "generate", "answer-generation")
        if refusal is not None:
            return refusal
        target = Path(rubric) if rubric else Path(self.cfg.root) / module.RUBRIC_DEFAULT
        if not target.is_file():
            env.found = False
            env.error = f"рубрика не найдена: {util.to_posix(str(target))}"
            env.extra["suggest"] = ["answer_validator_regressions с путём к рубрике"]
            return env.to_dict()
        rubric_data, problems = module.load_rubric(target)
        if problems:
            env.found = False
            env.error = "рубрика не прошла схему: " + "; ".join(problems[:20])
            env.result = {"problems": problems}
            return env.to_dict()
        if not str(generations or "").strip():
            env.found = False
            env.error = "нужен файл сохранённых генераций: generations"
            env.extra["suggest"] = ["answer_rubric с answers", "answer с живой моделью"]
            return env.to_dict()
        gen_path = Path(generations)
        if not gen_path.is_absolute() and not gen_path.is_file():
            candidate = Path(self.cfg.root) / generations
            if candidate.is_file():
                gen_path = candidate
        gen_data, problems = module.load_generations(gen_path)
        if problems:
            env.found = False
            env.error = "генерации не прошли схему: " + "; ".join(problems[:20])
            env.result = {"problems": problems}
            return env.to_dict()
        data = module.validator_compare(rubric_data, gen_data)
        env.result = data
        env.found = True
        summary = data["summary"]
        env.extra["scenarios"] = int(summary["scenarios"])
        env.extra["passed_off"] = int(summary["passed_off"])
        env.extra["passed_on"] = int(summary["passed_on"])
        env.extra["corrections"] = int(summary["corrections"])
        env.extra["regressions"] = int(summary["regressions"])
        env.limits.append(
            "сравнение идёт на сохранённых генерациях, без повторной генерации; "
            "точность цитат с валидатором считается только по выданным ответам")
        return env.to_dict()

    def _graph_coverage(self, rev: str) -> dict:
        """Покрытие графа кода активной ревизии; без модуля — unknown с причиной."""
        try:
            from . import graph_coverage
        except ImportError as exc:
            return {"known": False,
                    "reason": "покрытие не посчитано: модуля graph_coverage.py "
                              f"нет в этой сборке ({type(exc).__name__})"}
        return graph_coverage.compute(self.graph, rev)

    def _attach_coverage(self, env, rev: str) -> None:
        """Поле `coverage` стоит в ответе и при пустом результате, и без графа."""
        env.extra["coverage"] = self._graph_coverage(rev)

    def op_graph_coverage(self) -> dict:
        """Покрытие графа кода: предел доказательства назван числом.

        Зачем. Ответ на основе графа (кто вызывает, что затронет изменение) звучит
        уверенно и тогда, когда граф знает только часть целей: ребро в внешнюю
        заглушку — это вызов по имени БЕЗ определения в корпусе. Здесь числом
        названо: сколько извлечённых сущностей, сколько внешних заглушек, из
        рёбер вызова — сколько разрешено, сколько ведёт во внешнее или в
        отсутствующий узел, доля разрешённых и примеры неразрешённых имён.

        Поле `coverage` с той же формой стоит в ответах `callers`, `callees` и
        `impact`; когда посчитать нельзя — `known: false` с причиной, а не
        пустота. Считаются рёбра вызова; документный граф и схема БД — другие
        слои. Возможность издания enterprise (`graph-coverage`).
        """
        env = self.make_env("graph_coverage")
        module, refusal = self._feature_module(
            "graph_coverage", "graph_coverage", "graph-coverage")
        if refusal is not None:
            return refusal
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        data = module.compute(self.graph, rev)
        env.result = data
        env.found = bool(data.get("known"))
        env.extra["coverage"] = data
        if not env.found:
            env.error = str(data.get("reason") or "покрытие не посчитано")
        return env.to_dict()

    def _embedding_state(self) -> dict:
        """Паспорт сборки эмбеддера и последняя проба дрейфа (из control.sqlite).

        Читается живьём: проба пишет в `control.sqlite.meta`, а снимок статуса
        признаётся годным по mtime хранилищ графа и лексики — без живого чтения
        вердикт пробы не был бы виден до переиндексации.
        """
        try:
            from . import embeddrift
        except ImportError:
            return {"known": False, "reason": "модуля embeddrift.py нет в этой сборке"}
        manifest = embeddrift.read_meta(self.control.conn, embeddrift.MANIFEST_KEY)
        probe_data = embeddrift.read_meta(self.control.conn, embeddrift.PROBE_KEY)
        rev = self.current_rev() or ""
        fresh = bool(probe_data) and str(probe_data.get("rev") or "") == rev
        state = str(probe_data.get("verdict") or "")
        if not probe_data:
            vector_state = "unknown"
        elif not fresh:
            vector_state = "stale"
        elif state == "drift":
            vector_state = "degraded"
        elif state == "ok":
            vector_state = "ok"
        else:
            vector_state = "unknown"
        out = {
            "known": bool(manifest) or bool(probe_data),
            "manifest": manifest,
            "probe": probe_data,
            "probe_fresh": fresh,
            "vector_state": vector_state,
        }
        if bool(getattr(self.cfg.embedding, "gguf_enabled", False)):
            try:
                from . import ggufembed, ggufmanifest

                gguf = {
                    "enabled": True,
                    "model": str(getattr(self.embedder, "model_name", "")),
                    "available": bool(self.embedder.status().available),
                    "error": str(getattr(self.embedder, "gguf_error", "") or ""),
                    "manifest": dict(getattr(self.embedder, "gguf_manifest", {}) or {}),
                    "fingerprint": "",
                    "runtime": ggufembed.runtime_info(),
                }
                if gguf["manifest"]:
                    gguf["fingerprint"] = ggufmanifest.fingerprint(gguf["manifest"])
                out["gguf"] = gguf
            except Exception as exc:  # noqa: BLE001 — статус не должен падать
                out["gguf"] = {"enabled": True, "error": f"{type(exc).__name__}: {exc}"}
        return out

    def op_embedding_drift(self, sample: int = 50, seed: int = 0,
                           threshold: float | None = None) -> dict:
        """Дрейф индекса и сборки эмбеддера: выборка чанков, пересчёт, косинус.

        Зачем. Индекс хранит векторы прошлой сборки модели: размерность та же,
        поиск «что-то находит», а ответы тихо хуже. Проба берёт случайные чанки
        активной ревизии, пересчитывает их текст текущей моделью, считает
        минимальный косинус против сохранённого вектора и выносит вердикт:
        `ok` (минимум не ниже порога), `drift` (векторный слой помечен
        `degraded` — нужна переиндексация), `empty`/`unavailable` — с причиной.
        Паспорт сборки (модель, версия, SHA-256 артефакта, pooling, окно,
        backend) и вердикт пишутся в `control.sqlite.meta`. Возможность изданий
        enterprise (`embedding-drift`).
        """
        env = self.make_env("embedding_drift")
        module, refusal = self._feature_module(
            "embedding_drift", "embeddrift", "embedding-drift")
        if refusal is not None:
            return refusal
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        try:
            sample_n = int(sample)
            seed_n = int(seed)
        except (TypeError, ValueError):
            env.found = False
            env.error = "sample и seed — целые числа"
            return env.to_dict()
        if not 1 <= sample_n <= module.SAMPLE_MAX:
            env.found = False
            env.error = f"sample={sample}: нужно 1..{module.SAMPLE_MAX}"
            return env.to_dict()
        thr = module.DRIFT_THRESHOLD if threshold is None else float(threshold)
        if not 0.0 < thr <= 1.0:
            env.found = False
            env.error = f"threshold={thr}: нужно 0 < threshold <= 1"
            return env.to_dict()
        manifest = module.fingerprint(self.cfg, self.embedder)
        # `vec_meta.model_version` раньше оставался NULL: проба знает SHA-256
        # артефакта и проставляет короткую версию сборки для своей ревизии.
        if manifest.get("model_version"):
            try:
                self.lexvec.conn.execute(
                    "UPDATE vec_meta SET model_version = ? WHERE model = ? AND"
                    " rev_id = ? AND (model_version IS NULL OR model_version = '')",
                    (manifest["model_version"], manifest["model"], rev))
                self.lexvec.conn.commit()
            except Exception:  # noqa: BLE001 — запись версии не предмет пробы
                env.limits.append(
                    "vec_meta.model_version не обновлён: запись версии недоступна")
        result = module.probe(self.lexvec.conn, self.embedder, rev,
                              manifest["model"], sample_n, seed_n, thr)
        module.save_manifest(self.control.conn, manifest)
        module.save_probe(self.control.conn, result, self.embedder)
        env.result = {"manifest": manifest, "probe": result}
        verdict = str(result.get("verdict") or "")
        env.found = verdict in ("ok", "drift")
        if verdict == "drift":
            env.extra["vector_state"] = "degraded"
            env.limits.append(str(result.get("reason") or "векторный слой дрейфует"))
        elif verdict in ("empty", "unavailable"):
            env.error = str(result.get("reason") or "проба не состоялась")
        return env.to_dict()

    def op_embedder_manifest(self, manifest: str = "", save: bool = False) -> dict:
        """Контракт GGUF/llama.cpp эмбеддера: манифест, отпечаток, совместимость.

        Манифест артефакта (`ggufmanifest.validate`): SHA-256 GGUF и отдельной
        projection head, сборка llama.cpp, токенизатор, special tokens,
        роль-метки [Q]/[D], pooling (запрос/документ), проекция, окно,
        размерность, квант. Манифест передаётся JSON-строкой или путём к файлу;
        пусто — читается сохранённый в `control.sqlite.meta` (`gguf_manifest`).
        Валидный манифест получает отпечаток (sha256 канонической записи);
        с сохранённым сравнивается `compatible()`: расхождение сборок —
        отказ смешивать (в `limits`), а не тихие чужие векторы. `save=True`
        сохраняет манифест. Возможность изданий enterprise (`gguf-embedder`).
        """
        env = self.make_env("embedder_manifest")
        module, refusal = self._feature_module(
            "embedder_manifest", "ggufmanifest", "gguf-embedder")
        if refusal is not None:
            return refusal
        stored = module.read_meta(self.control.conn)
        raw = str(manifest or "").strip()
        if not raw:
            if stored:
                problems = module.validate(stored)
                env.result = {
                    "manifest": stored,
                    "fingerprint": module.fingerprint(stored),
                    "valid": not problems,
                    "problems": problems,
                    "stored": True,
                }
                env.found = not problems
                if problems:
                    env.error = "сохранённый манифест нарушает контракт: " + "; ".join(problems[:6])
            else:
                env.found = False
                env.error = ("манифест не передан и не сохранён: укажите "
                             "--manifest <файл|JSON-строка>")
            return env.to_dict()
        data, why = module.load_manifest(raw)
        if data is None:
            env.found = False
            env.error = why
            return env.to_dict()
        problems = module.validate(data)
        env.result = {"manifest": data, "valid": not problems, "problems": problems}
        if problems:
            env.found = False
            env.error = "манифест не прошёл контракт: " + "; ".join(problems[:6])
            return env.to_dict()
        fp = module.fingerprint(data)
        env.result["fingerprint"] = fp
        env.result["stored_fingerprint"] = module.fingerprint(stored) if stored else ""
        if stored:
            compat = module.compatible(stored, data)
            env.result["compatibility"] = compat
            if not compat.get("compatible"):
                env.limits.append(module.refusal(compat))
        if save:
            module.save_meta(self.control.conn, data)
            env.result["saved"] = True
        env.found = True
        return env.to_dict()

    def op_embedding_contract(self, action: str = "check",
                              threshold: float | None = None) -> dict:
        """Контракт вывода эмбеддера: pooling, роль-метки, окно, эталон.

        На контрольном наборе проверяется: размерность, норма (0.99..1.01),
        детерминизм (cos двух вызовов), роль-метки [Q]/[D] как обычный текст
        (контракт: НЕ добавлять метки), окно 4000 символов (длинный текст и
        он же, обрезанный до окна, дают один вектор). Эталон (округлённые
        векторы + sha256) хранится в `control.sqlite.meta` (`embedding_contract`):
        `check` сверяет косинус с эталоном (`ok`/`changed`/`no_baseline`),
        `record` перезаписывает эталон. Возможность изданий enterprise
        (`embedding-contract`).
        """
        env = self.make_env("embedding_contract")
        module, refusal = self._feature_module(
            "embedding_contract", "embedcontract", "embedding-contract")
        if refusal is not None:
            return refusal
        act = str(action or "check").strip().lower()
        if act not in ("check", "record"):
            env.found = False
            env.error = f"action={action!r}: допустимо check или record"
            return env.to_dict()
        thr: float | None = None
        if threshold is not None:
            try:
                thr = float(threshold)
            except (TypeError, ValueError):
                env.found = False
                env.error = "threshold — число"
                return env.to_dict()
            if not 0.0 < thr <= 1.0:
                env.found = False
                env.error = f"threshold={thr}: нужно 0 < threshold <= 1"
                return env.to_dict()
        try:
            report = module.build_report(
                self.embedder, int(self.cfg.embedding.dim),
                str(self.embedder.model_name))
        except Exception as exc:  # noqa: BLE001 — недоступность модели это вердикт
            env.found = False
            env.error = f"эмбеддер недоступен: {type(exc).__name__}: {exc}"
            return env.to_dict()
        baseline = module.read_meta(self.control.conn)
        comparison = module.compare(report, baseline, thr)
        env.result = {
            "contract": report["contract"],
            "checks": report["checks"],
            "probe_hash": report["probe_hash"],
            "baseline": comparison,
        }
        verdict = str(comparison.get("verdict") or "")
        env.found = verdict in ("ok", "no_baseline") or act == "record"
        if act == "record":
            module.save_meta(self.control.conn, module.baseline_record(report))
            env.result["recorded"] = True
        if verdict == "changed":
            env.limits.append(
                "контракт вывода эмбеддера разошёлся: min cos "
                f"{comparison.get('min_cosine')} ниже порога {comparison.get('threshold')} — "
                "проверьте pooling/префиксы; после проверки перезапишите эталон: action=record")
        elif verdict == "no_baseline" and act != "record":
            env.limits.append("эталон контракта не записан: выполните action=record, "
                              "чтобы следующие проверки сравнивали косинус с ним")
        return env.to_dict()

    def op_ranking(self, seeds: str = "", limit: int = 20,
                   reverse: bool = False, damping: float = 0.85,
                   iterations: int = 30) -> dict:
        """PageRank и персональный PageRank по графу кода: с чего начать чтение.

        Зачем. PageRank по графу вызовов считался только внутри repo_map ради
        карты; наружу ни он, ни персональный вариант не выходили. Вопрос «с чего
        начать чтение этого узла» и приоритет для impact решается PPR: масса
        важности стартует с названных символов (`seeds` — имена/fqn через
        запятую) и расходится по связям. Без семян — глобальный PageRank.

        Направление: `reverse=false` — по исходящим связям (кого вызывает
        семя), `reverse=true` — по входящим (кто вызывает семя). Оценки
        нормированы на единицу и сравнимы внутри одной ревизии; порядок топа
        детерминирован (оценка убыв., при равенстве — node_id). Движок —
        torch, при его отсутствии чистый Python; какой сработал — в `status`.

        Границы: граф кода (вызовы, иерархия, импорты); документный граф и
        связи схемы БД — другие слои. Ранжирование поиска не затрагивается.
        Возможность издания enterprise (`graph-ranking`).
        """
        env = self.make_env("ranking")
        module, refusal = self._feature_module(
            "ranking", "graph_rank", "graph-ranking")
        if refusal is not None:
            return refusal
        rev = self.current_rev()
        if not rev:
            return self._no_index(env)
        try:
            damping_value = float(damping)
            iterations_value = int(iterations)
            limit_value = int(limit)
        except (TypeError, ValueError):
            env.found = False
            env.error = "damping, iterations и limit — числа"
            return env.to_dict()
        if not 0.0 < damping_value < 1.0:
            env.found = False
            env.error = f"damping={damping_value}: нужно 0 < damping < 1"
            return env.to_dict()
        if not 1 <= iterations_value <= module.MAX_ITERATIONS:
            env.found = False
            env.error = (f"iterations={iterations_value}: нужно 1.."
                         f"{module.MAX_ITERATIONS}")
            return env.to_dict()
        if not 1 <= limit_value <= module.MAX_LIMIT:
            env.found = False
            env.error = f"limit={limit_value}: нужно 1..{module.MAX_LIMIT}"
            return env.to_dict()
        tokens = [part for part in str(seeds or "").replace(",", " ").split()
                  if part]
        resolved: list[dict] = []
        unresolved: list[str] = []
        for token in tokens:
            rows = self._symbol_rows(rev, token, None, 3)
            if not rows:
                unresolved.append(token)
                continue
            resolved.append({"input": token, "node_id": str(rows[0]["node_id"]),
                             "fqn": str(rows[0]["fqn"])})
        if tokens and not resolved:
            env.found = False
            env.error = "семена не найдены в графе: " + ", ".join(unresolved[:10])
            env.extra["unresolved_seeds"] = unresolved
            env.extra["suggest"] = ["symbol", "search", "repo_map"]
            return env.to_dict()
        data = module.rank(
            self.graph, rev, [item["node_id"] for item in resolved],
            limit=limit_value, damping=damping_value,
            iterations=iterations_value, reverse=bool(reverse))
        ranked = data.get("ranked") or []
        items: list[dict] = []
        if ranked:
            marks = ",".join("?" for _ in ranked)
            rows = self.graph.execute(
                "SELECT node_id, fqn, kind, path, start_line FROM node"
                f" WHERE rev_id = ? AND node_id IN ({marks})",
                (rev, *[item["node_id"] for item in ranked])).fetchall()
            by_id = {str(row["node_id"]): row for row in rows}
            for item in ranked:
                row = by_id.get(str(item["node_id"]))
                if row is None:
                    continue
                items.append({
                    "rank": int(item["rank"]),
                    "node_id": str(item["node_id"]),
                    "fqn": str(row["fqn"] or ""),
                    "kind": str(row["kind"] or ""),
                    "path": str(row["path"] or ""),
                    "start_line": int(row["start_line"] or 0),
                    "score": float(item["score"]),
                })
        data.pop("ranked", None)
        data["seeds"] = resolved
        data["unresolved_seeds"] = unresolved
        data["items"] = items
        data["item_count"] = len(items)
        env.result = data
        env.found = bool(items)
        env.extra["method"] = data.get("method") or ""
        env.extra["backend"] = (data.get("status") or {}).get("backend") or ""
        env.limits.append(
            "PPR по графу кода (вызовы, иерархия, импорты); документный граф и "
            "связи схемы БД — другие слои; оценки сравнимы внутри одной ревизии")
        return env.to_dict()
