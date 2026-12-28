"""Операция `ensure`: привести RAGRAF в соответствие проекту, из которого идёт запрос.

Зачем это нужно. До сих пор корпус выбирался вручную: агенту предписывалось
самому найти нужный конфиг, проверить свежесть и решить, нужна ли
переиндексация. На практике это значит, что при первом обращении к новому
проекту RAGRAF не использовался вовсе, а у известного проекта факты могли
отставать от кода, пока агент не вспомнит о проверке.

`ensure` сводит это к одной операции с одним аргументом — каталогом проекта:

    ragraf.py ensure <каталог>          # найти корпус по каталогу
    ragraf.py ensure <каталог> --json

Порядок действий:

1. по каталогу находится зарегистрированный корпус (сравнение путей идёт через
   `catalog._norm`, то есть с учётом коротких 8.3-путей Windows);
2. если корпус есть — сверяются контрольные суммы, и при расхождении индекс
   актуализируется тем же сторожем, что работает при обычных операциях;
3. если корпуса нет — он создаётся (`init_corpus.create_config`), заводится
   в реестр и индексируется полностью.

Защита от засорения реестра. Создание корпуса для произвольного каталога
опасно: агент может запросить домашний каталог или корень диска, и в реестре
появятся бессмысленные разработки на десятки тысяч файлов. Поэтому создание
разрешено только для каталога, который выглядит как проект: есть маркеры
разработки (`.git`, `.hg`, `.svn`, файлы сборки) либо файлы кода, и при этом
каталог не является домашним, системным или корнем диска. Отказ — не ошибка,
а честный ответ `status="not_a_project"` с причиной.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import store
from .catalog import Catalog, _norm

# Имена каталогов, которые не являются проектом, когда так назван сам каталог.
# Здесь НЕТ `users`: проекты живут внутри профиля пользователя, и запрет по
# части пути отклонял бы любой из них. Отдельно и строго ниже проверяются
# ровно домашний каталог и корень диска.
_FORBIDDEN_LEAF_NAMES = frozenset(
    {
        "windows",
        "program files",
        "program files (x86)",
        "programdata",
        "appdata",
        "temp",
        "tmp",
        "system32",
        "node_modules",
        "vendor",
        "site-packages",
    }
)

# Части пути, при которых корпус не создаётся никогда: зависимости и системные
# каталоги. Это не «имя самого проекта», а место, где проекта быть не может.
_FORBIDDEN_PATH_PARTS = frozenset(
    {
        "windows",
        "program files",
        "program files (x86)",
        "programdata",
        "node_modules",
        "vendor",
        "site-packages",
        "system32",
    }
)

# Маркеры того, что каталог — корень разработки.
_PROJECT_MARKERS = (
    ".git",
    ".hg",
    ".svn",
    ".gitignore",
    "composer.json",
    "package.json",
    "pyproject.toml",
)

# --- поиск маркеров в подкаталогах -------------------------------------------
# Замер 13.10.2026: `ensure(BWO)` отвечал `not_a_project`, хотя это
# 38 627 файлов, а маркеры разработки лежат на глубине 1 от корня
# (`php\composer.json`, `lib\composer.json`, `test\package.json`). В самом
# каталоге маркеров нет — так выглядит «обёртка вокруг нескольких проектов»,
# и проверка по одному уровню отметала её целиком.
#
# Глубина 3 покрывает обёртки вида `<корень>/<группа>/<проект>` и оставляет
# запас в два уровня к измеренному случаю (там хватило одного). Глубже
# начинается уже содержимое самого проекта: маркер на глубине 4 — это признак
# корня разработки ВНУТРИ проекта, и заводить корпус от общей папки нельзя.
_MARKER_SEARCH_MAX_DEPTH = 3

# Предел числа осмотренных каталогов за один вызов. Обход обязан оставаться
# доказательно дешёвым: `ensure` вызывается первым шагом работы агента, а
# каталог вроде `<полигон>` содержит сотни тысяч файлов. 400 взято с большим
# запасом к измеренному случаю (маркеры BWO находятся среди первых десятков
# каталогов уровня 1) и ограничивает худший случай долями секунды. Предел не
# молчаливый: при его исчерпании причина отказа называет это прямо, а не
# выдаёт «маркеров нет» за проверенный факт.
_MARKER_SEARCH_MAX_DIRS = 400

# Каталоги, в которые обход не заходит сверх `DEFAULT_EXCLUDES`. Перечислено
# только то, чего в базовом списке НЕТ: установленные пакеты Python и история
# версий (в `DEFAULT_EXCLUDES` есть `**/.git/**`, но не `.hg`/`.svn`).
# Дублировать имена, уже лежащие в `DEFAULT_EXCLUDES` (`.ragraf`, `.git`,
# `.venv`, `node_modules`, `vendor`), нельзя: два списка разошлись бы молча.
_MARKER_SEARCH_EXTRA_EXCLUDES = ("site-packages", ".hg", ".svn")


@dataclass
class EnsureOutcome:
    """Итог операции `ensure`. Поля читаются и человеком, и агентом."""

    status: str
    """`actual` | `reindexed` | `created` | `partial` | `not_a_project` | `error`."""

    root: str = ""
    category: str = ""
    config: str = ""
    rev_id: str = ""
    files: int = 0
    seconds: float = 0.0
    reason: str = ""
    reindex_mode: str = ""
    reindex_seconds: float = 0.0
    # Разбор: предупреждение и причины. Замер 03.12.2026: ensure отвечал «успех»
    # при 710 неразобранных файлах из 958, и тонкий индекс выглядел нормой.
    parse_warning: str = ""
    parse_reasons: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    # Сверка учёта с фактическим индексом (registry-index-consistency).
    catalog_status: str = ""
    catalog_problems: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "root": self.root,
            "category": self.category,
            "config": self.config,
            "rev_id": self.rev_id,
            "files": self.files,
            "seconds": round(self.seconds, 3),
            "reason": self.reason,
            "reindex_mode": self.reindex_mode,
            "reindex_seconds": round(self.reindex_seconds, 3),
            "parse_warning": self.parse_warning,
            "parse_reasons": list(self.parse_reasons),
            "catalog_status": self.catalog_status,
            "catalog_problems": list(self.catalog_problems),
            "notes": list(self.notes),
        }


@dataclass
class _MarkerScan:
    """Итог поиска маркеров проекта в подкаталогах."""

    hits: list[str] = field(default_factory=list)
    """Найденные маркеры в проверяемом виде: `путь/от/корня (глубина N)`."""

    dirs_visited: int = 0
    dirs_unreadable: int = 0
    limit_hit: bool = False
    """True — обход прерван пределом: «маркеров нет» в этом случае НЕ доказано."""


def _scan_markers_below(root: Path) -> _MarkerScan:
    """Найти маркеры проекта в подкаталогах `root`, не глубже предела.

    Обход идёт в ширину и детерминирован (соседи сортируются по имени), поэтому
    один и тот же каталог даёт один и тот же ответ, а причина отказа
    воспроизводима. Вложенные каталоги отсекаются общим помощником
    `util.prune_dir` по `DEFAULT_EXCLUDES` — тем же, что и в скане корпуса
    (`corpus.scan`): второй реализации сопоставления шаблонов в проекте быть
    не должно.
    """
    from . import util
    from .config import DEFAULT_EXCLUDES

    patterns = list(DEFAULT_EXCLUDES) + [
        f"**/{name}/**" for name in _MARKER_SEARCH_EXTRA_EXCLUDES
    ]
    scan = _MarkerScan()
    # Очередь обхода: (каталог, путь относительно корня, глубина). Корень — 0.
    queue: list[tuple[Path, str, int]] = [(root, "", 0)]
    while queue:
        if scan.dirs_visited >= _MARKER_SEARCH_MAX_DIRS:
            scan.limit_hit = True
            break
        directory, rel, depth = queue.pop(0)
        scan.dirs_visited += 1
        try:
            with os.scandir(directory) as listing:
                items = sorted(listing, key=lambda item: item.name)
        except OSError:
            # Нет прав доступа или каталог исчез между шагами. Это не «маркеров
            # нет»: несмотренные каталоги честно называются в причине отказа.
            scan.dirs_unreadable += 1
            continue

        child_dirs: list[tuple[Path, str, int]] = []
        for item in items:
            child_rel = f"{rel}/{item.name}" if rel else item.name
            try:
                is_dir = item.is_dir()
            except OSError:
                is_dir = False
            if depth and item.name in _PROJECT_MARKERS:
                # Глубина = число каталогов ниже корня, в которых лежит маркер:
                # `php/composer.json` найден на глубине 1 (замер BWO). Маркеры
                # самого корня (глубина 0) вызывающий уже проверил отдельно —
                # здесь они не дублируются.
                scan.hits.append(f"{child_rel} (глубина {depth})")
            if not is_dir:
                continue
            if util.prune_dir(child_rel, patterns):
                continue
            # Маркер, лежащий внутри каталога глубины d, сам имеет глубину d,
            # поэтому раскрываются каталоги до `_MARKER_SEARCH_MAX_DEPTH` включительно.
            if depth < _MARKER_SEARCH_MAX_DEPTH:
                child_dirs.append((Path(item.path), child_rel, depth + 1))

        if scan.hits:
            # Достаточно одного каталога с маркерами (в детерминированном
            # порядке обхода): названного основания хватает для решения, а
            # ответ не должен зависеть от того, сколько ещё успели осмотреть.
            break
        queue.extend(child_dirs)

    return scan


def looks_like_project(root: Path) -> tuple[bool, str]:
    """Ответить, можно ли заводить корпус для этого каталога.

    Возвращает (разрешено, причина). Причина приводится и при разрешении:
    агент должен видеть, на каком основании принято решение.

    Маркеры ищутся сначала в самом каталоге, затем — в подкаталогах до
    `_MARKER_SEARCH_MAX_DEPTH` уровней: корень разработки часто лежит на один-два
    уровня ниже (измерено на `BWO`, см. константы выше).
    Поиск ограничен по числу каталогов и не заходит в зависимости, поэтому
    запреты ниже (домашний каталог, корень диска, служебные имена) остаются
    быстрым отказом: они проверяются ДО обхода. При исчерпании предела причина
    говорит об этом прямо, а не выдаёт «маркеров нет» за проверенный факт.
    """
    text = str(root)
    norm = _norm(text)

    if not root.exists():
        return False, "каталог не существует"
    if not root.is_dir():
        return False, "путь не является каталогом"

    home = Path.home()
    if norm == _norm(home):
        return False, "домашний каталог целиком: это не проект"

    # Корень диска: у него нет родителя, равного самому себе.
    if root.parent == root:
        return False, "корень диска: это не проект"

    # Имя самого каталога: `.../temp` — не проект, но `.../temp/myproj`
    # уже может быть им, поэтому проверяется только последний сегмент.
    if root.name.strip().lower() in _FORBIDDEN_LEAF_NAMES:
        return False, f"каталог назван служебно ({root.name}): это не проект"

    parts = {part.lower() for part in root.parts if part.strip("\\/")}
    blocked = parts & _FORBIDDEN_PATH_PARTS
    if blocked:
        return False, f"путь содержит служебный каталог: {', '.join(sorted(blocked))}"

    markers = [name for name in _PROJECT_MARKERS if (root / name).exists()]
    if markers:
        return True, f"найдены маркеры проекта: {', '.join(markers)}"

    # Быстрый путь закончился: только здесь начинается обход вглубь.
    scan = _scan_markers_below(root)
    if scan.hits:
        return True, ("найдены маркеры проекта в подкаталогах: "
                      + ", ".join(scan.hits))

    tail = ""
    if scan.dirs_unreadable:
        tail = (f"; каталогов без доступа: {scan.dirs_unreadable} — "
                "их содержимое не осмотрено")

    if scan.limit_hit:
        return False, (
            f"нет маркеров проекта ни в корне, ни на глубине до "
            f"{_MARKER_SEARCH_MAX_DEPTH}; обход прерван по пределу "
            f"({_MARKER_SEARCH_MAX_DIRS} каталогов), поэтому наличие маркеров "
            f"глубже НЕ проверено: корпус не создаётся{tail}"
        )

    return False, (
        "нет ни одного маркера проекта "
        f"({', '.join(_PROJECT_MARKERS)}) ни в корне, ни на глубине до "
        f"{_MARKER_SEARCH_MAX_DEPTH}: корпус не создаётся{tail}"
    )



def _sealed_bytes(cfg: Any) -> float:
    """Объём хранилищ, которые держат ЗАПЕЧАТАННЫЕ ревизии, в мегабайтах.

    Разделение нужно для честного числа после `partial`: каталог индекса — это и рабочий
    индекс, и мусор прерванного прогона. Объём файлов по ревизиям SQLite не отдаёт,
    поэтому доля оценивается как «хранилище минус свободные страницы» по запечатанным
    ревизиям: так число не выдумано и не выдаёт весь каталог за мусор.
    """
    total = 0.0
    for db in (cfg.graph_db, cfg.lexvec_db):
        if not db.is_file():
            continue
        try:
            conn = store.connect(db, readonly=True)
            try:
                used = conn.execute("PRAGMA page_count").fetchone()[0]
                free = conn.execute("PRAGMA freelist_count").fetchone()[0]
                page = conn.execute("PRAGMA page_size").fetchone()[0]
            finally:
                conn.close()
        except Exception:
            total += db.stat().st_size
            continue
        total += max(0, used - free) * page
    return round(total / (1024 * 1024), 1)


def _unsealed_bytes(root: Path) -> float:
    """Сколько занимает каталог индекса корпуса, в мегабайтах.

    Нужен только для честного сообщения после `partial`: без числа «незакреплённые
    данные» звучит как мелочь, а это сотни мегабайт (замер 23.11.2026: 204,9 МБ).
    """
    index_dir = root / ".ragraf" / "index"
    if not index_dir.is_dir():
        return 0.0
    total = 0
    for path in index_dir.rglob("*"):
        try:
            if path.is_file():
                total += path.stat().st_size
        except OSError:
            continue
    return round(total / (1024 * 1024), 1)


def ensure(root: Path, *, create: bool = True, index: bool = True,
           force_reindex: bool = False, budget_seconds: float | None = None,
           max_files: int | None = None, with_vectors: bool = True) -> EnsureOutcome:
    """Привести корпус проекта в актуальное состояние.

    Параметры:
      * `create` — разрешено ли заводить новый корпус;
      * `index` — разрешена ли индексация (при False только состояние);
      * `force_reindex` — проверять свежесть минуя кэш, сразу после правок;
      * `budget_seconds` — предел времени на прогон (по умолчанию из конфига
        корпуса, `index.budget_seconds`): при исчерпании прогон прерывается до
        закрепления ревизии, а статус ответа — `partial`;
      * `max_files` — предел числа файлов корпуса (по умолчанию
        `index.max_files`): больше — отказ с числами и подсказкой про exclude;
      * `with_vectors` — строить ли векторный слой. `False` важен на чистой
        установке без доступа к HuggingFace: замер 01.11.2026 — первая
        индексация повисла на загрузке модели без единой строки в выводе.
        Лексический поиск работает и без векторов, поэтому это не «урезанный
        режим», а честный выбор.

    Операция НИКОГДА не поднимает исключение наружу: любой сбой возвращается
    как `status="error"` с причиной. Смысл в том, что `ensure` вызывается
    первым шагом работы агента, и его падение обрывало бы всю задачу.
    """
    start = time.time()
    root = Path(root)

    try:
        resolved = root.resolve()
    except OSError as exc:
        return EnsureOutcome(status="error", root=str(root),
                             reason=f"не удалось разобрать путь: {exc}")

    try:
        catalog = Catalog()
    except Exception as exc:  # noqa: BLE001 — реестр недоступен не должен ронять задачу
        return EnsureOutcome(status="error", root=str(resolved),
                             reason=f"реестр недоступен: {type(exc).__name__}: {exc}")

    category = catalog.category_for_root(resolved)

    if category:
        outcome = _ensure_existing(catalog, category, resolved, start,
                                   index=index, force_reindex=force_reindex,
                                   budget_seconds=budget_seconds, max_files=max_files,
                                   with_vectors=with_vectors)
    else:
        outcome = _ensure_new(catalog, resolved, start, create=create, index=index,
                              budget_seconds=budget_seconds, max_files=max_files,
                              with_vectors=with_vectors)
    _check_registry_consistency(outcome, catalog)
    _forget_gate_freshness(outcome)
    return outcome


def registry_problems(category: str, cfg) -> list[str]:
    """Расхождение записи реестра с фактической ревизией графа.

    Сверяются rev_id, corpus_hash, file_count, node_count, edge_count,
    capability последней завершённой ревизии (state='ready', ORDER BY rev_id
    DESC) с записью реестра. Пусто — учёт совпадает или сверять нечего.
    """
    from . import store
    from .catalog import Catalog

    entry = Catalog().get(category)
    if entry is None:
        return ["запись реестра отсутствует"]
    try:
        conn = store.connect(cfg.graph_db, readonly=True)
        try:
            row = conn.execute(
                "SELECT rev_id, corpus_hash, file_count, node_count, edge_count,"
                " capability FROM rev WHERE state = 'ready'"
                " ORDER BY rev_id DESC LIMIT 1").fetchone()
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 — причина называется
        return [f"граф индекса не читается: {type(exc).__name__}: {exc}"]
    if row is None:
        return ["в графе нет завершённой ревизии"]
    pairs = (
        ("rev_id", str(entry.rev_id or ""), str(row["rev_id"] or "")),
        ("file_count", int(entry.file_count or 0), int(row["file_count"] or 0)),
        ("node_count", int(entry.node_count or 0), int(row["node_count"] or 0)),
        ("edge_count", int(entry.edge_count or 0), int(row["edge_count"] or 0)),
        ("capability", str(entry.capability or ""), str(row["capability"] or "")),
        ("corpus_hash", str(entry.corpus_hash or ""), str(row["corpus_hash"] or "")),
    )
    return [f"{name}: реестр {have!r} ≠ индекс {want!r}"
            for name, have, want in pairs if have != want]


def _check_registry_consistency(outcome: EnsureOutcome, catalog) -> None:
    """Выставить catalog_status/status по сверке учёта с индексом.

    Индексация не отменяется: сверка идёт после прогона и только меняет
    видимый статус (catalog_mismatch) и пишет пометку в реестр.
    """
    # Свежий экземпляр реестра: внешний catalog создан до регистрации нового
    # корпуса и его кэш записей не видит только что заведённую разработку.
    from .catalog import Catalog

    catalog = Catalog()
    if outcome.status in ("error", "not_a_project", "catalog_mismatch"):
        return
    indexed = outcome.status in ("actual", "reindexed", "partial") or (
        outcome.status == "created" and bool(outcome.rev_id))
    if not indexed or not outcome.config:
        return
    category = str(outcome.category or "")
    if not category and outcome.root:
        try:
            candidate = Path(outcome.root)
            category = str(catalog.category_for_root(candidate) or "")
            if not category:
                category = str(catalog.category_for_root(candidate.resolve()) or "")
        except Exception:  # noqa: BLE001 — сверка не роняет ensure
            category = ""
    if not category:
        return
    if not outcome.category:
        outcome.category = category
    from .config import load as load_config

    try:
        cfg = load_config(outcome.config)
    except Exception as exc:  # noqa: BLE001 — сверка не имеет права ронять ensure
        outcome.notes.append(f"сверка реестра не выполнена: {type(exc).__name__}")
        return
    problems = registry_problems(str(category), cfg)
    outcome.catalog_problems = list(problems)
    outcome.catalog_status = "catalog_mismatch" if problems else "ok"
    entry = catalog.get(category)
    if problems:
        base = str(outcome.reason or "")
        outcome.status = "catalog_mismatch"
        outcome.reason = ((base + " | ") if base else "") + (
            "учёт разошёлся с индексом: " + "; ".join(problems[:4]))
        outcome.notes.append("catalog_mismatch: " + "; ".join(problems))
        if entry is not None:
            try:
                entry.catalog_status = "catalog_mismatch"
                entry.catalog_note = "; ".join(problems[:4])
                catalog.put(entry)
            except Exception as exc:  # noqa: BLE001 — учёт не отменяет индекс
                outcome.notes.append(
                    f"catalog_mismatch не записан в реестр: {type(exc).__name__}")
    elif entry is not None and str(getattr(entry, "catalog_status", "") or "") != "ok":
        try:
            entry.catalog_status = "ok"
            entry.catalog_note = ""
            catalog.put(entry)
        except Exception as exc:  # noqa: BLE001
            outcome.notes.append(f"статус учёта не сброшен: {type(exc).__name__}")



def _forget_gate_freshness(outcome: EnsureOutcome) -> None:
    """Снять запомненную гейтом свежесть корпуса после пересборки.

    Зачем. `gate.corpus_freshness` запоминает `fresh=False` и возвращает его до
    24 часов, не перепроверяя («отставший корпус не стареет: он остаётся
    отставшим, пока его не пересоберут»), а явный сброс кэша существовал
    (`GateState.forget_freshness`), но после `ensure` никем не вызывался.
    Замер 03.11.2026: CLI `ensure` дал ревизию rev-0008, а PreToolUse продолжал
    называть индекс отставшим — в режиме `deny` это отклоняло бы файловый поиск
    до суток после успешной пересборки. После сброса следующий вызов гейта
    сверяет отпечаток заново и видит уже пересобранный корпус.

    Ошибка кэша гейта не должна ломать `ensure`: индексация уже состоялась,
    ответ о ней важнее побочной записи.
    """
    try:
        if str(getattr(outcome, "status", "")) == "error":
            return
        root = str(getattr(outcome, "root", "") or "")
        if not root:
            return
        from . import gate as gate_mod

        gate_mod.state().forget_freshness(root)
    except Exception:  # noqa: BLE001 — побочный кэш не роняет основную операцию
        return


def _entry_config_path(entry, root: Path) -> tuple[Path | None, list[str]]:
    """YAML корпуса для записи реестра: сам entry.config, иначе поиск по имени.

    Битая запись реестра (config = каталог, пусто или путь, которого нет) не
    должна ронять `ensure <каталог>`: ConfigError «каталог, а не файл
    конфигурации» из `load_config(entry.config)` измерен в прогоне B
    MD.Viewer.Windows (23.12.2026). Ищем YAML в каталоге конфигураций по
    имени корня, имени разработки и проекта и принимаем кандидата, только
    если его `root` совпадает с корнем записи. Возвращает (путь или None,
    список проверенных кандидатов — он идёт в причину отказа).
    """
    from . import paths
    from .config import load as load_config
    from .init_corpus import _slug

    tried: list[str] = []
    raw = str(getattr(entry, "config", "") or "").strip()
    if raw:
        candidate = Path(raw)
        if candidate.is_file():
            return candidate, tried
        tried.append(raw)
    cfg_dir = paths.config_dir()
    names: list[str] = []
    for name in (root.name, str(getattr(entry, "category", "") or ""),
                 str(getattr(entry, "project", "") or "")):
        name = name.strip()
        if not name:
            continue
        for candidate_name in (f"{name}.yaml", f"{_slug(name)}.yaml"):
            if candidate_name not in names:
                names.append(candidate_name)
    target = root
    try:
        target = root.resolve()
    except OSError:
        pass
    for candidate_name in names:
        candidate = cfg_dir / candidate_name
        tried.append(str(candidate))
        if not candidate.is_file():
            continue
        try:
            probe = load_config(candidate)
            same = Path(probe.root).resolve() == target
        except Exception:  # noqa: BLE001 — непрочитанный кандидат не подходит
            continue
        if same:
            return candidate, tried
    return None, tried


def _ensure_existing(catalog: Catalog, category: str, root: Path, start: float, *,
                     index: bool, force_reindex: bool,
                     budget_seconds: float | None = None,
                     max_files: int | None = None,
                     with_vectors: bool = True) -> EnsureOutcome:
    """Корпус известен: сверить сумму и при расхождении переиндексировать."""
    entry = catalog.get(category)
    if entry is None:
        return EnsureOutcome(status="error", root=str(root), category=category,
                             reason="запись реестра исчезла между обращениями")

    outcome = EnsureOutcome(
        status="actual", root=str(root), category=category,
        config=str(entry.config), rev_id=entry.rev_id, files=entry.file_count,
    )

    from .config import load as load_config

    config_path, tried = _entry_config_path(entry, root)
    if config_path is None:
        # Каталог (или пусто/нет файла) в config — битая запись реестра.
        # ensure не падает ConfigError: ошибка названа и подсказан выход.
        raw_config = str(entry.config or "").strip()
        if not raw_config:
            kind = "пусто"
        elif Path(raw_config).is_dir():
            kind = "каталог, а не файл конфигурации"
        else:
            kind = "файла нет"
        outcome.status = "error"
        outcome.reason = (
            f"запись реестра битая: config = {raw_config!r} ({kind}); "
            f"корпус {entry.category}; подходящий YAML не найден (проверено: "
            f"{', '.join(tried) or 'нет кандидатов'}). Укажите конфиг явно: "
            f"python tools/ragraf.py -p config/<имя>.yaml register"
        )
        outcome.seconds = time.time() - start
        return outcome
    try:
        cfg = load_config(config_path)
    except Exception as exc:  # noqa: BLE001
        outcome.status = "error"
        outcome.reason = f"конфиг корпуса не читается: {type(exc).__name__}: {exc}"
        outcome.seconds = time.time() - start
        return outcome
    raw_config = str(entry.config or "").strip()
    if not raw_config or Path(raw_config).resolve() != config_path.resolve():
        # Запись реестра починена: config указывал на каталог/пусто/чужой путь.
        outcome.config = str(config_path)
        try:
            catalog.register(category, cfg, config_path)
            outcome.notes.append(
                f"запись реестра починена: config = {config_path} "
                f"(было: {raw_config or 'пусто'})")
        except Exception as exc:  # noqa: BLE001 — починка не отменяет работу
            outcome.notes.append(f"реестр не починен: {type(exc).__name__}: {exc}")

    from . import watch as watch_mod

    gap = watch_mod.storage_gap(cfg, str(entry.rev_id or ""))
    if not index:
        if gap:
            outcome.status = "error"
            outcome.reason = (f"индекс отсутствует: {gap}; выполните ensure без "
                              "--no-index или команду index")
            outcome.seconds = time.time() - start
            return outcome
        outcome.notes.append("индексация отключена: проверена только запись реестра")
        outcome.seconds = time.time() - start
        return outcome

    # Предел объёма: слишком крупный корпус не индексируется молча — отказ с числами.
    limit = max_files if max_files is not None else cfg.index.max_files
    known_files = int(entry.file_count or 0)
    if limit and known_files > limit:
        outcome.status = "error"
        outcome.reason = (
            f"корпус слишком крупный для индексации: файлов {known_files} при пределе "
            f"{limit}. Добавьте exclude в конфиг корпуса или поднимите index.max_files."
        )
        outcome.seconds = time.time() - start
        return outcome

    fresh = watch_mod.check(cfg, category, auto_reindex=True,
                            force=force_reindex, use_cache=not force_reindex,
                            with_vectors=with_vectors,
                            budget_seconds=budget_seconds)

    outcome.rev_id = fresh.rev_id or entry.rev_id
    outcome.files = fresh.files_now or entry.file_count
    outcome.reindex_mode = fresh.reindex_mode or ""
    if fresh.inlets_changed:
        # Какой вход корпуса разошёлся с активной ревизией: код или документы.
        # Нужно для ответа «что изменилось» без чтения журнала расхождений.
        outcome.notes.append(
            "изменились входы корпуса: " + ", ".join(fresh.inlets_changed))
    if gap:
        outcome.notes.append(f"индекса не было: {gap}")

    if fresh.reindexed:
        outcome.status = "reindexed"
        # Результат прогона проверяется по реестру. Замер 2026-10-14 на BWO: прогон
        # зарегистрировал ревизию rev-0002, а file_count/node_count/edge_count остались
        # нулями — то есть фактов нет, а ответ говорил «пересобран». Молчать об этом
        # нельзя: агент получил бы «индекс актуален» и пустые ответы.
        reread = None
        try:
            from .catalog import Catalog as _Catalog
            reread = _Catalog().get(category)
        except Exception:  # noqa: BLE001 — проверка не должна ломать ответ
            reread = None
        if reread is not None and int(getattr(reread, "file_count", 0) or 0) == 0:
            outcome.status = "partial"
            outcome.reason = (
                "индексация зарегистрировала ревизию, но факты не собраны (в реестре "
                "файлов 0): смотрите stage_timing и index_status"
            )
            outcome.notes.append("индекс остался пустым — фактам верить нельзя")
        outcome.reindex_seconds = fresh.reindex_seconds
        outcome.rev_id = fresh.reindex_rev or outcome.rev_id
        outcome.reason = f"индекс отставал ({fresh.reindex_mode}) и был пересобран"
    elif fresh.stale:
        # Расхождение есть, но накопление ниже порога. Так и сообщаем: молча
        # выдать устаревшие факты за текущие — именно тот дефект, ради которого
        # сторож и заведён.
        outcome.reason = fresh.note or "расхождение ниже порога переиндексации"
        outcome.notes.append("факты могут соответствовать предыдущей ревизии кода")
    else:
        outcome.reason = "сумма корпуса совпадает с проиндексированной"

    outcome.seconds = time.time() - start
    _note_repeated_names(cfg, outcome)
    _attach_parse_health(cfg, outcome)
    return outcome


def _attach_parse_health(cfg, outcome) -> None:
    """Назвать долю неразобранных файлов и причину — или не мешать ответу.

    Замер 03.12.2026 на свежей установке: `ensure` ответил «индекс собран» при
    710 неразобранных файлах из 958 (74 %). Причина лежала в `file.parse_note`,
    а `coverage.files_failed` видно было только отдельным запросом, поэтому
    тонкий индекс выглядел нормой. `index_warning` пуст, когда провал ниже
    порога: единичный файл без прав на чтение — не событие.
    """
    if not outcome.rev_id:
        return
    conn = None
    try:
        from . import store
        from .indexer import parse_health

        conn = store.connect(cfg.graph_db, readonly=True)
        cov = {str(row[0]): row[1] for row in conn.execute(
            "SELECT metric, value FROM coverage WHERE rev_id = ?",
            (outcome.rev_id,))}
        health = parse_health(conn, outcome.rev_id, cov)
    except Exception as exc:  # noqa: BLE001 — подсказка не имеет права рушить ensure
        outcome.notes.append(f"разбор не проверен: {type(exc).__name__}")
        return
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
    outcome.parse_warning = str(health.get("warning") or "")
    outcome.parse_reasons = list(health.get("reasons") or [])


def _note_repeated_names(cfg, outcome) -> None:
    """Назвать долю путей-копий в корпусе (W2).

    Замер 30.11.2026: 211 путей из 889 были копиями, и это выяснилось только
    ручным разбором выдачи. Здесь число называется само — до того, как агент
    потратит вызов. Выше 10 % — предупреждение с примерами имён: по одному
    признаку копию от канона не отличить, но «корпус засорён» — уже действие
    (исключить каталог или задать `canon:` в конфиге).

    Ошибка сканирования не лишает ответа: ensure обязан ответить и тогда,
    когда доля не посчиталась.
    """
    try:
        from . import corpus as corpus_mod

        scanned = corpus_mod.scan(cfg, digest=False)
        share = scanned.repeated_name_share()
    except Exception as exc:  # noqa: BLE001 — подсказка не имеет права рушить ensure
        outcome.notes.append(f"доля путей-копий не посчитана: {type(exc).__name__}")
        return
    if not share.get("files"):
        return
    top = ", ".join(f"{item['name']}×{item['copies']}" for item in share.get("top") or [])
    percent = share["share"] * 100
    by_dir = ", ".join(f"{d['dir']}×{d['files']}"
                       for d in share.get("by_dir") or [] if d.get("files"))
    line = (f"путей с повторяющимся именем файла: {share['repeated']} из "
            f"{share['files']} ({percent:.1f} %)" + (f", чаще всего: {top}" if top else "")
            + (f"; источники: {by_dir}" if by_dir else ""))
    outcome.notes.append(line)
    if percent > 10.0:
        outcome.notes.append(
            "ВНИМАНИЕ: больше 10 % путей — копии: выдача поиска будет тонуть в них. "
            "Исключите служебные каталоги (exclude) или задайте `canon:` в конфиге "
            "корпуса, чтобы канон шёл выше копии; `artifacts/` (выход сборки) "
            "исключается базовым списком с 24.12.2026")


def _ensure_new(catalog: Catalog, root: Path, start: float, *, create: bool,
                index: bool, budget_seconds: float | None = None,
                max_files: int | None = None, with_vectors: bool = True) -> EnsureOutcome:
    """Корпуса нет: завести его, если каталог похож на проект."""
    allowed, why = looks_like_project(root)
    if not allowed:
        return EnsureOutcome(status="not_a_project", root=str(root), reason=why)

    if not create:
        return EnsureOutcome(status="not_a_project", root=str(root),
                             reason=f"{why}; создание корпуса отключено")

    from . import init_corpus
    from .config import load as load_config

    try:
        config_path, scan = init_corpus.create_config(root)
    except FileExistsError as exc:
        # Конфиг уже есть, но корпуса с таким корнем в реестре нет: это
        # расхождение реестра и диска. Берём существующий конфиг как есть —
        # перезапись затёрла бы ручные правки в нём.
        config_path = Path(str(exc).split(": ", 1)[-1].split(";", 1)[0])
        if not config_path.exists():
            return EnsureOutcome(
                status="error", root=str(root),
                reason=f"конфиг существует, но не читается: {config_path}")
        scan = None
    except ValueError as exc:
        return EnsureOutcome(status="not_a_project", root=str(root), reason=str(exc))
    except Exception as exc:  # noqa: BLE001
        return EnsureOutcome(
            status="error", root=str(root),
            reason=f"не удалось создать конфигурацию: {type(exc).__name__}: {exc}")

    outcome = EnsureOutcome(status="created", root=str(root),
                            config=str(config_path), reason=why)
    if scan is not None:
        outcome.files = scan.total_files
        outcome.notes.append(
            f"языки: {', '.join(sorted(scan.languages)) or 'не определены'}")

    if not index:
        outcome.notes.append("индексация отключена: корпус заведён без фактов")
        outcome.seconds = time.time() - start
        return outcome

    try:
        cfg = load_config(config_path)
    except Exception as exc:  # noqa: BLE001
        outcome.status = "error"
        outcome.reason = f"созданный конфиг не читается: {type(exc).__name__}: {exc}"
        outcome.seconds = time.time() - start
        return outcome

    try:
        from .watch import register_project

        register_project(cfg, config_path)
    except Exception as exc:  # noqa: BLE001 — учёт не должен отменять индексацию
        outcome.notes.append(f"реестр не обновлён: {type(exc).__name__}")

    # Предел объёма проверяется ДО прогона: отказ приходит за секунды, а не после
    # многоминутной индексации (замер BWO: дерево 38 675 файлов, корпус 5601 файл).
    limit = max_files if max_files is not None else cfg.index.max_files
    if limit and outcome.files and outcome.files > limit:
        outcome.status = "error"
        outcome.reason = (
            f"корпус слишком крупный для индексации: файлов {outcome.files} при пределе "
            f"{limit}. Добавьте exclude в конфиг корпуса или поднимите index.max_files."
        )
        outcome.seconds = time.time() - start
        return outcome

    from . import inlets as inlets_mod
    from .catalog import Catalog
    from .indexer import Indexer
    from .watch import category_for

    budget = budget_seconds if budget_seconds is not None else cfg.index.budget_seconds
    # Замки ПО ВХОДАМ: `ensure` — такой же путь, запускающий индексатор, как
    # `index` и `reindex`, и заводит корпус целиком (оба входа). Без них два
    # одновременных заведения одного корпуса писали бы одну ревизию вдвоём
    # (замер 06.11.2026 на двух `index`).
    catalog = Catalog()
    with catalog.corpus_lock(category_for(cfg), inlets=inlets_mod.INLETS) as got:
        if not got:
            outcome.status = "error"
            outcome.reason = ("индексация этого корпуса уже идёт другим процессом: "
                              "повторите позже, прежний индекс не тронут")
            outcome.seconds = time.time() - start
            return outcome
        idx = Indexer(cfg, heartbeat=lambda: catalog.touch_corpus_locks(
            category_for(cfg), inlets_mod.INLETS))
        try:
            report = idx.run(budget_seconds=budget, with_vectors=bool(with_vectors))
        except Exception as exc:  # noqa: BLE001
            outcome.status = "error"
            outcome.reason = (
                f"индексация нового корпуса не удалась: {type(exc).__name__}: {exc}")
            outcome.seconds = time.time() - start
            return outcome
        finally:
            try:
                idx.close()
            except Exception:  # noqa: BLE001
                pass

    data = report.to_dict()
    outcome.rev_id = data.get("rev_id", "")
    outcome.files = data.get("files", outcome.files)
    if data.get("budget_exceeded"):
        # Бюджет исчерпан: ревизия не закреплена, прежний индекс рабочий. Это не
        # ошибка кода, поэтому статус отдельный, а причина берётся из отчёта.
        outcome.status = "partial"
        jumps = [str(n) for n in data.get("notes", []) if "бюджет" in str(n)]
        outcome.reason = jumps[-1] if jumps else "прогон прерван по бюджету времени"
        # Оставленное место называется числом: 205 МБ без ревизии (замер 23.11.2026)
        # — это то, что никто не вернёт, если о нём не сказать.
        left_mb = _unsealed_bytes(cfg.root)
        if left_mb > 0:
            sealed = _sealed_bytes(cfg)
            share = max(0.0, left_mb - sealed)
            outcome.reason += (
                f". Каталог индекса занимает {left_mb:.1f} МБ, рабочий индекс в нём — "
                f"{sealed:.1f} МБ; остальные {share:.1f} МБ принадлежат прерванному прогону "
                f"и сами не исчезнут: успешный прогон кладёт СВОИ строки рядом (замер: "
                f"1,5 → 3,1 МБ), а мусор убирает `ragraf compact --apply`"
            )
            outcome.notes.append(
                f"прерванный прогон оставил {share:.1f} МБ; уборка — `compact --apply` "
                f"(каталог {left_mb:.1f} МБ)")
    elif not data.get("ok", False):
        outcome.status = "error"
        outcome.reason = "индексация нового корпуса завершилась с ошибкой"
    # Результат прогона обязан попасть в реестр, иначе запись разработки
    # останется с пустой ревизией и нулями при фактически построенном индексе.
    # Прежняя версия ограничивалась регистрацией выше, и это был измеренный
    # дефект: `catalog` показывал node_count=0 при 1855 узлах в индексе.
    if data.get("ok", False):
        try:
            from .watch import record_index_run

            record_index_run(cfg, report, trigger="ensure:index")
        except Exception as exc:  # noqa: BLE001 — учёт не отменяет индексацию
            outcome.notes.append(f"реестр не обновлён: {type(exc).__name__}")
    outcome.seconds = time.time() - start
    _attach_parse_health(cfg, outcome)
    return outcome

def ensure_all(*, stale_only: bool = False, index: bool = True) -> list[dict]:
    """Обойти ВСЕ корпуса реестра: `ensure --all [--stale-only]` (этап 4).

    Зачем. Много-корпусный режим требует поддерживать в свежем виде не один
    корпус, а весь реестр. `--stale-only` берёт только те, чью свежесть не
    удалось доказать дешёвой сверкой отпечатка входа: корпус, у которого
    отпечаток совпал с записанным при индексации, пересобирать незачем.

    Счётчик одновременных прогонов держит очередь индексации
    (`src/ragraf/indexqueue.py`, не больше двух на машину): эта функция
    обходит корпуса ПО ОДНОМУ и не пытается распараллелить пересборку.
    """
    from . import watch as watch_mod
    from .catalog import Catalog
    from .config import load as load_config

    rows: list[dict] = []
    catalog = Catalog()
    for name in sorted(catalog.entries()):
        entry = catalog.get(name)
        if entry is None or not entry.root:
            continue
        root = Path(entry.root)
        row = {"corpus": name, "root": str(root), "status": "", "reason": "",
               "rev": entry.rev_id, "indexed": False}
        if stale_only and entry.rev_id and entry.config and Path(entry.config).is_file():
            try:
                fresh = watch_mod.quick_check(load_config(entry.config))
            except Exception as exc:  # noqa: BLE001 — дешёвый путь не имеет права падать
                row["reason"] = f"свежесть не проверена: {type(exc).__name__}"
                fresh = None
            if fresh is not None:
                row.update({"status": "actual",
                            "reason": "свежесть доказана отпечатком входа"})
                rows.append(row)
                continue
        if not root.is_dir():
            row.update({"status": "error", "reason": "каталога корпуса нет"})
            rows.append(row)
            continue
        try:
            outcome = ensure(root, create=False, index=index)
            row.update({"status": outcome.status, "reason": outcome.reason or "",
                        "rev": outcome.rev_id or entry.rev_id, "indexed": True})
        except Exception as exc:  # noqa: BLE001 — отказ одного корпуса изолирован
            row.update({"status": "error",
                        "reason": f"{type(exc).__name__}: {exc}"})
        rows.append(row)
    return rows
