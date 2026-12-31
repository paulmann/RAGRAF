"""Конвейер индексации (архитектура §9).

Стадии: scan → ast → load → resolve → lexvec → seal.
M1/M2: scan, ast, load, resolve, lexvec, seal. M3 добавит стадию CPG (Joern).

Каждая стадия изолирована: её сбой не отменяет уже собранные факты, но обязательно
попадает в stage_timing, coverage и rev.capability (ФТ-11, ФТ-12).
"""

from __future__ import annotations

import os
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import docread, inlets, proc_lifecycle, semkey, textdec, util
from .config import DOCUMENT_LANG, ProjectConfig
from .corpus import CorpusScan
from .embeddings import Embedder, EmbeddingUnavailable, truncate_for_embedding
from .extract.css_html import MultiExtractor
from .extract.php_ast import ChunkRec
from .lexvec import LexVecStore
from .pipeline import StageContext
from .revisions import ControlStore, GraphWriter

#: Сколько секунд бюджета должно оставаться, чтобы начинать самую дорогую
#: стадию (Joern). Меньше — CPG пропускается с названной причиной.
CPG_BUDGET_MIN_SEC = 45.0


def cpg_disabled_decision(
    *, joern_enabled: bool, mode: str, left: float | None
) -> tuple[bool, str, str]:
    """Решить, будет ли CPG в этом прогоне: (пропуск, причина, инициатор).

    Зачем отдельная чистая функция. Причина отключения CPG раньше нигде не
    записывалась: rev-0005/rev-0006 прогона A/B MD.Viewer.Windows стали
    `degraded` с `joern_used=0`, хотя в конфиге `joern_enabled: true`, и
    отличить «выключил конфиг», «выключил быстрый режим сторожа» и «не хватило
    бюджета» было нельзя. Функция проверяется без Joern и без корпуса.
    """
    if left is not None and left < CPG_BUDGET_MIN_SEC and joern_enabled:
        return (
            True,
            f"budget: до конца бюджета осталось {left:.1f} с "
            f"(< {CPG_BUDGET_MIN_SEC:g} с), стадия Joern пропущена",
            "indexer",
        )
    if not joern_enabled:
        if str(mode or "") == "fast":
            return (
                True,
                "fast_mode: быстрый прогон (mode=fast) отключил joern_enabled на время прогона",
                "watch",
            )
        return (True, "config: index.joern_enabled=false в конфигурации корпуса", "config")
    return False, "", ""


def _cpg_how_note(stats: dict) -> str:
    """Строка «по какому признаку привязаны цели CPG» — одно правило на три пути.

    Три пути получения вызовов (сервер Joern, экспорт, запросы к файлу CPG)
    строили эту фразу каждый сам. Доктрина проекта запрещает второй список
    правил: разошлись бы молча. Поэтому фраза собирается здесь.

    Числа «по полному имени» названы ВМЕСТЕ с числом полных имён в выдаче
    (этап 10): ноль без этого числа читается как дефект сопоставления, хотя
    причиной может быть сама CPG — для Python Joern вместо имени цели отдаёт
    заглушку `<unknownFullName>`.
    """
    by_full = int(stats.get("by_fullname", 0) or 0)
    by_norm = int(stats.get("by_fullname_norm", 0) or 0)
    by_qname = int(stats.get("by_fullname_qname", 0) or 0)
    real = stats.get("fullname_real")
    total = int(real or 0) + int(stats.get("fullname_placeholder", 0) or 0)
    # Два числа называются РАЗДЕЛЬНО: буквальное полное имя Joern и наше
    # `путь:метод`. Сумма скрывала бы, что именно совпало.
    text = (
        f"по полному имени Joern {by_full}, по полному имени в нашей форме "
        f"{by_norm}, по полному имени C#-семантики {by_qname}, "
        f"по имени и файлу {stats.get('by_name_file', 0)}, "
        f"по имени без файла {stats.get('by_name_only', 0)}"
    )
    if real is not None:
        text += (
            f"; полных имён в выдаче CPG {real} из {total}"
            f" (заглушек <unknownFullName> {stats.get('fullname_placeholder', 0)})"
        )
    return text


@dataclass
class IndexReport:
    rev_id: str
    ok: bool
    capability: str
    seconds: float
    stages: list[dict] = field(default_factory=list)
    # Слой баз: собран или нет и почему. Нужен в ответе индексации, иначе не
    # отличить «базы нет» от «сбор настроен и отработал».
    databases: dict = field(default_factory=dict)
    files: int = 0
    nodes: int = 0
    edges: int = 0
    chunks: int = 0
    vectors: int = 0
    vectors_reused: int = 0
    vectors_created: int = 0
    embedding_available: bool = False
    embedding_note: str | None = None
    notes: list[str] = field(default_factory=list)
    counts_by_kind: dict[str, int] = field(default_factory=dict)
    counts_by_edge: dict[str, int] = field(default_factory=dict)
    parse_status: dict[str, int] = field(default_factory=dict)
    # Почему файлы не разобрались: вид провала и строка причины с числом файлов.
    # Замер 03.12.2026: на свежей установке ensure отрапортовал успех, а разбор
    # провалился у 710 файлов из 958 — причина лежала в `file.parse_note` и в
    # отчёт не попадала, поэтому «тонкий индекс» выглядел нормой.
    parse_reasons: list[dict] = field(default_factory=list)
    resolved_by_name: int = 0
    # Прогон прерван по бюджету времени: ревизия НЕ закреплена, прежний индекс рабочий.
    # Поле нужно вызывающему (`ensure`), чтобы вернуть статус «partial», а не молчание.
    budget_exceeded: bool = False
    # Где именно встал прогон: стадия и сколько файлов успело обработаться.
    # Нужны потому, что «бюджет исчерпан» без адреса не подсказывает, что делать:
    # на `ast` помогает исключение каталога, на `resolve` — сокращение корпуса.
    budget_stage: str = ""
    budget_files_done: int = 0
    # Сколько ФАЙЛОВ попало в незапечатанную ревизию и сколько шёл прогон: по этим двум
    # числам принимается решение о бюджете, а не по числу рёбер.
    budget_files_written: int = 0
    budget_seconds_spent: float = 0.0
    # Этап 10: целостность ссылок графа. Числа о том, сколько адресов рёбер не
    # имели узла и сколько заглушек заведено, чтобы ребро вело в существующий
    # узел. Пустой словарь — стадия не выполнялась (старая ревизия, прерванный
    # прогон); это отличается от «рёбер в никуда нет».
    references: dict = field(default_factory=dict)
    # Провенанс документа: сколько версий с объявленным интервалом и сколько
    # фактов записано. Отдельное поле, а не строка заметки: «интервалов нет» надо
    # отличать от «слой не строился» машинно, а не чтением текста.
    provenance: dict = field(default_factory=dict)
    docgraph: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "rev_id": self.rev_id,
            "ok": self.ok,
            "capability": self.capability,
            "seconds": self.seconds,
            "stages": self.stages,
            "files": self.files,
            "nodes": self.nodes,
            "edges": self.edges,
            "chunks": self.chunks,
            "vectors": self.vectors,
            "vectors_reused": self.vectors_reused,
            "vectors_created": self.vectors_created,
            "embedding_available": self.embedding_available,
            "embedding_note": self.embedding_note,
            "notes": self.notes,
            "counts_by_kind": self.counts_by_kind,
            "counts_by_edge": self.counts_by_edge,
            "parse_status": self.parse_status,
            "parse_reasons": self.parse_reasons,
            "resolved_by_name": self.resolved_by_name,
            "budget_exceeded": self.budget_exceeded,
            "budget_stage": self.budget_stage,
            "budget_files_done": self.budget_files_done,
            "budget_files_written": self.budget_files_written,
            "budget_seconds_spent": self.budget_seconds_spent,
            "references": self.references,
            "provenance": self.provenance,
            "docgraph": self.docgraph,
        }


class _BudgetExceeded(Exception):
    """Прогон обязан остановиться: бюджет времени исчерпан ВНУТРИ стадии.

    Почему исключение, а не возврат флага. Стадия `ast` — это цикл по файлам,
    и сообщить о превышении надо ИЗ него; возврат флага из середины цикла
    потребовал бы протащить результат через все уровни сборки фактов. Исключение
    перехватывается в `run`, где есть имя стадии, число обработанных файлов и
    подсказка, — то есть ровно то, чего не хватало ответу «таймаут без деталей»
    (требование P0-2 ТЗ).
    """

    def __init__(self, stage: str, files_done: int) -> None:
        super().__init__(f"бюджет исчерпан на стадии {stage}")
        self.stage = stage
        self.files_done = files_done


def want_db_samples(mode: str, values: dict) -> bool:
    """Собирать ли снимки строк баз в прогоне такой глубины.

    Вынесено в функцию, чтобы правило было проверяемым без СУБД: снимок — это
    КОНТЕНТ (строки таблиц), а не структура, и в быстрой переиндексации он стоит
    ~8 с (замер 31.10.2026: `databases` 2,41 с без снимков против 10,24–11,90 с
    со снимками при одинаковой структуре). Полный прогон собирает всегда;
    быстрый — только если настройка `db_samples_in_fast` включена.
    """
    if mode != "fast":
        return True
    return bool((values or {}).get("db_samples_in_fast", False))


def describe_db_layer(db_stats: dict) -> str | None:
    """Почему живой слой баз не собран — одной строкой В ЗАПИСЬ ревизии.

    Замер 01.11.2026 (этап 15). Ревизии rev-1193, rev-1195, rev-1204 и rev-1221
    не имели живого слоя баз, и узнать причину было нельзя: `_collect_databases`
    причину возвращала, но в `report.databases` — а стадия `databases` писалась
    без неё, поэтому `index_status` показывал `items=0` и больше ничего. «Слой
    пуст» и «сбор выключен» выглядели одинаково, хотя это разные состояния.

    Теперь причина идёт в `stage_timing.note` и остаётся в записи ревизии.
    Отдельная строка про отведённый каталог состояния: причина найденных
    ревизий — прогон с чужим каталогом (`RAGRAF_CATALOG_DIR` песочницы), где
    `db_access.json` нет, то есть доступ к живым базам «выключен» не решением,
    а окружением.
    """
    if not db_stats or db_stats.get("collected"):
        return None
    reason = str(db_stats.get("reason") or "причина не названа")
    tail = (
        "каталог состояния отведён переменной RAGRAF_CATALOG_DIR: доступ к живым "
        "базам берётся ИЗ НЕГО, а не из рабочей копии"
        if _catalog_dir_overridden()
        else "пересоберите с доступным каталогом состояния и включённым доступом к базам"
    )
    return (
        f"живой слой баз не собран: {reason}. Запросы db_schema, db_table, "
        f"write_check по этой ревизии пусты; {tail}"
    )


def _catalog_dir_overridden() -> bool:
    """Каталог состояния отведён переменной окружения (песочница, второй профиль)."""
    import os

    return bool(os.environ.get("RAGRAF_CATALOG_DIR", "").strip())


class Indexer:
    def __init__(self, cfg: ProjectConfig, *, mode: str = "full", heartbeat=None) -> None:
        """`mode` — глубина прогона: `"full"` (с CPG) или `"fast"`.

        Режим нужен не только индексатору: от него зависит, собирать ли снимки
        строк баз. Это КОНТЕНТ, а не структура, и в быстрой переиндексации он
        стоит 7,5 с из 45 с (замер 31.10.2026). Раньше режим нигде не был
        известен, и оба прогона делали одинаковую работу.

        `heartbeat` — необязательный вызов «прогон жив», который делает
        вызывающий (обычно `Catalog.touch_corpus_lock`). Зачем: замок корпуса
        нужно отличать от брошенного, а «возраст файла» — плохая мера: полный
        прогон идёт 700 с, а зависший держит часы. Обновление метки на каждой
        стадии и раз в 32 файла делает замок честно живым.
        """
        self.cfg = cfg
        self.mode = mode
        self.control = ControlStore(cfg)
        self.graph = GraphWriter(cfg)
        self.lexvec = LexVecStore(cfg)
        # Единый извлекатель по расширению: PHP, CSS, разметка. Нужен,
        # чтобы индекс не терял слои оформления и разметки (см. extract/css_html.py).
        self.extractor = MultiExtractor()
        self.php_extractor = self.extractor.php
        self.embedder = Embedder(cfg, allow_download=True)  # индексация может получить модель
        self.report = IndexReport(rev_id="", ok=False, capability="degraded", seconds=0.0)
        self._stages: list[dict] = []
        # Признак живости замка корпуса: не чаще раза в 10 с (запись файла —
        # не бесплатная, а порог живости — минуты).
        self._heartbeat = heartbeat
        self._last_beat = 0.0
        self._progress_total = 0
        # Какой вход пересобран этим прогоном: code|docs|all (code-docs-split,
        # срез 5). Заполняется в `run()` после скана; пишется в rev_history.inlet.
        self.inlet = "all"

    def beat(self) -> None:
        """Отметить, что прогон жив: признак живости замка И строки ревизии.

        Почему и ревизия: `close_abandoned` закрывает `building`-ревизию, если
        `heartbeat_at` не обновлялся дольше порога (900 с), а замок корпуса
        считается молчащим по `ts` (`LOCK_HEARTBEAT_SEC`, те же 900 с). Раньше
        метки шли только между стадиями (`_stage`), и длинная стадия CPG
        (слияние связей; замер 27.12.2026 — полный прогон RAGRAF 1724 с)
        успевала «замолчать»: сторож другого процесса закрыл живую rev-2204
        как брошенную и перехватил замок (rev-2205). Теперь тот же признак
        обновляет `_progress` — его зовут и циклы по файлам, и слияние связей.
        """
        now = time.time()
        if now - self._last_beat < 10.0:
            return
        self._last_beat = now
        rev_id = getattr(self, "_progress_rev", "")
        try:
            if rev_id:
                self.control.touch_revision(rev_id)
            if self._heartbeat is not None:
                self._heartbeat()
        except Exception:  # noqa: BLE001 — метка не имеет права ронять прогон
            pass

    # ------------------------------------------------------------------
    # Полный прогон
    # ------------------------------------------------------------------

    def run(
        self,
        *,
        with_vectors: bool = True,
        limit_files: int | None = None,
        budget_seconds: float | None = None,
        doc_graph: bool = False,
    ) -> IndexReport:
        """Полный прогон — через ОЧЕРЕДЬ индексации (этап 4 задания 11.12.2026).

        Не больше `RAGRAF_INDEX_SLOTS` (по умолчанию 2) одновременных прогонов
        НА МАШИНЕ. Это не удобство: без очереди три пути (ensure, сторож, панель)
        и CLI запускали пересборку одновременно, деля диск, память и одну JVM на
        всех; замок корпуса разводит прогоны ОДНОГО корпуса, а разные корпуса
        проходили мимо него.

        Ожидание ограничено; при исчерпании — отказ с причиной и списком занятых
        слотов, а не молчаливый третий прогон. Чтение индекса очередь не трогает.
        """
        from . import indexqueue

        with indexqueue.slot(owner=str(getattr(self.cfg, "project", ""))) as held:
            self.queue_slot = held.index
            self.queue_waited_ms = held.waited_ms
            return self._run_locked(
                with_vectors=with_vectors,
                limit_files=limit_files,
                budget_seconds=budget_seconds,
                doc_graph=doc_graph,
            )

    def _run_locked(
        self,
        *,
        with_vectors: bool = True,
        limit_files: int | None = None,
        budget_seconds: float | None = None,
        doc_graph: bool = False,
    ) -> IndexReport:
        """Полный прогон. `doc_graph` включает проход извлечения фактов.

        Флаг, а не настройка: это единственная стадия, которая ходит в сеть и
        стоит денег. Умолчание `False` означает, что без явного согласия
        индексация ведёт себя ровно как прежде.
        """
        # Другие пути (ensure, сторож, панель) приходят сюда, минуя cli:
        # проверка повторяется, чтобы отказ был одинаковым и понятным.
        blocker = util.dir_blocker(self.cfg.ragraf_dir)
        if blocker:
            raise RuntimeError(
                f"индекс не создан: {blocker}. Каталог состояния `.ragraf` живёт "
                f"внутри корня проекта; индексируйте копию проекта в доступном "
                f"каталоге или освободите путь."
            )
        t_start = time.perf_counter()
        cfg = self.cfg
        cfg.ensure_dirs()
        # Лёгкий профиль корпуса (index-light-profile, 24.12.2026): настройка
        # index.light_profile=true отключает векторный слой для ВСЕХ путей
        # индексации (index, reindex, ensure, сторож, панель) — .ragraf меньше,
        # поиск идёт по лексике. Одно место, чтобы пути не разошлись.
        if getattr(cfg.index, "light_profile", False) and with_vectors:
            with_vectors = False
            self.report.notes.append(
                "лёгкий профиль (index.light_profile=true): векторный слой "
                "отключён, поиск идёт по лексике; light_profile=false вернёт векторы"
            )
        # --vectors явно разрешает получение модели; без флага — только из кэша.
        self.embedder.allow_download = bool(with_vectors)

        # Находка 2: запись в состоянии `building`, чей прогон оборвался,
        # закрывается по признаку живости — до того, как заводится новая.
        # Порог заметно больше самой долгой стадии, поэтому живой
        # параллельный прогон этот шаг не задевает.
        try:
            for item in self.control.close_abandoned(
                getattr(cfg.index, "stale_revision_seconds", 900)
            ):
                self.report.notes.append(
                    f"закрыта брошенная ревизия {item['rev_id']}: признак живости "
                    f"не обновлялся {item['idle_seconds']} с (событие rev_closed_stale)"
                )
        except Exception as error:  # noqa: BLE001 — закрытие не имеет права ронять прогон
            self.report.notes.append(
                f"закрытие брошенных ревизий не выполнено ({type(error).__name__}: {error})"
            )

        parent_rev = self.control.current_rev()
        # Номер ревизии занимается АТОМАРНО (`reserve_rev`): пересборки кода и
        # документов идут одновременно под своими замками (code-docs-split,
        # срез 5), а прежний «последний номер + 1» дал бы им один rev-NNNN.
        rev_id = self.control.reserve_rev(parent_rev, cfg.project)
        self.report.rev_id = rev_id
        # Прогресс привязывается к ревизии и начинается с нуля.
        self._progress_rev = rev_id
        self._progress_started = time.time()
        self._progress_last = 0.0
        ctx = StageContext(cfg=cfg, rev_id=rev_id, parent_rev=parent_rev)

        # --- бюджет прогона (P0-2) ---
        # `ensure` вызывается первым шагом агента и обязан отвечать. Замер на корпусе
        # BWO (5601 файл): прогон с CPG (Joern) и GPU не завершался за ~11 минут, и
        # вызов уходил в таймаут. Поэтому: при нехватке времени тяжёлые стадии
        # пропускаются, а при исчерпании бюджета прогон прерывается ДО закрепления
        # ревизии — прежний индекс остаётся рабочим, отчёт называет стадию.
        deadline = (t_start + float(budget_seconds)) if budget_seconds else None

        def budget_left() -> float | None:
            return None if deadline is None else deadline - time.perf_counter()

        def budget_over(stage: str) -> bool:
            left = budget_left()
            if left is None or left > 0:
                return False
            self.report.budget_exceeded = True
            self.report.budget_stage = stage
            self._abort(
                rev_id,
                f"бюджет времени исчерпан на стадии «{stage}»: прогон прерван, ревизия "
                f"не закреплена, прежний индекс остался рабочим. Увеличьте "
                f"index.budget_seconds или сократите корпус через exclude.",
                t_start,
            )
            return True

        # --- стадия 1: скан ---
        t0 = time.perf_counter()
        try:
            scan = self._scan(limit_files)
        except Exception as exc:
            self._abort(rev_id, f"скан корпуса не удался: {type(exc).__name__}: {exc}", t_start)
            return self.report
        ctx.scan = scan
        self._progress_total = len(scan.files)
        self._stage(rev_id, "scan", round(time.perf_counter() - t0, 3), len(scan.files))

        ctx.note_versions()
        # ОДИН ВХОД НЕ МЕНЯЛСЯ (code-docs-split, срезы 4–5): если суммы входов
        # (`inlets.changed_inlets`) дают ровно «документы», строки графа и чанки
        # кода переносятся из донора, а AST-разбор и разрешение имён по коду
        # пропускаются (замер rev-2007: ast 4.9 с + resolve 4.9 с из 27–34 с).
        # Если ровно «код» — наоборот: код разбирается заново, а документный
        # слой и чанки документов переносятся из донора. Ограниченный прогон
        # (`limit_files`) и любое сомнение отключают перенос.
        reuse_kind, reuse_from = (
            ("", "") if limit_files else self._reuse_source(parent_rev, scan, ctx))
        reuse_code_from = reuse_from if reuse_kind == inlets.INLET_DOCS else ""
        reuse_docs_from = reuse_from if reuse_kind == inlets.INLET_CODE else ""
        run_inlet = reuse_kind or "all"
        self.inlet = run_inlet
        capability = "degraded"
        joern_used = False
        self.graph.begin_rev(
            rev_id,
            parent_rev,
            scan.corpus_hash,
            cfg.config_hash,
            ctx.extractor_versions,
            capability,
            joern_used,
        )
        self.control.register_rev(
            rev_id,
            parent_rev,
            scan.corpus_hash,
            cfg.config_hash,
            capability,
            joern_used,
            cfg.project,
            inlet=run_inlet,
        )

        # --- стадия 2: AST и символы ---
        t0 = time.perf_counter()

        # Внутри стадии есть контрольные точки: `ast` — самый долгий этап
        # (на BWO 370–410 с при бюджете 120 с), и проверка только ПОСЛЕ него
        # означала, что бюджет соблюдается «в среднем», а не как предел.
        def check_budget(stage: str, files_done: int) -> None:
            if budget_left() is not None and budget_left() < 0:
                raise _BudgetExceeded(stage, files_done)

        try:
            built = self._build_facts(
                rev_id, scan, check_budget=check_budget,
                reuse_code_from=reuse_code_from, reuse_docs_from=reuse_docs_from,
            )
        except _BudgetExceeded as exc:
            self.report.budget_exceeded = True
            self.report.budget_stage = exc.stage
            self.report.budget_files_done = exc.files_done
            self._abort(
                rev_id,
                f"бюджет времени исчерпан на стадии «{exc.stage}» после "
                f"{exc.files_done} файлов из {len(scan.files)}: прогон прерван, "
                f"ревизия не закреплена, прежний индекс остался рабочим. "
                f"Увеличьте index.budget_seconds или сократите корпус через exclude.",
                t_start,
            )
            return self.report
        if built.get("reused_code_from"):
            ast_note = (
                f"вход «код» не менялся с {built['reused_code_from']}: разбор AST по коду "
                "пропущен, строки графа и чанки кода перенесены"
            )
        elif built.get("reused_docs_from"):
            ast_note = (
                f"вход «документы» не менялся с {built['reused_docs_from']}: документный слой "
                "перенесён, код разобран заново"
            )
        else:
            ast_note = None
        self._stage(
            rev_id, "ast", round(time.perf_counter() - t0, 3), len(scan.files), note=ast_note
        )
        if ast_note:
            self.report.notes.append(ast_note)
        if budget_over("ast"):
            return self.report
        if built["ast_notes"]:
            self.report.notes.append(
                f"файлов с неполным разбором: {len(built['ast_notes'])} "
                f"(первые: {', '.join(built['ast_notes'][:3])})"
            )

        # --- стадия 3: загрузка ---
        # Проверка ПЕРЕД стадией, а не только после: загрузка на BWO пишет
        # 2,2 млн строк и идёт минуту. Начинать её «в долг» по бюджету — значит
        # гарантированно выйти за предел и всё равно прервать прогон.
        if budget_over("load"):
            return self.report
        t0 = time.perf_counter()
        self.graph.add_files(built["file_rows"])
        self.graph.add_nodes(built["node_rows"])
        self.graph.add_edges(built["edge_rows"])
        self.graph.add_text_chunks(built["text_rows"])
        # P1-3: реестр точек входа. До этой правки таблица `web_route`
        # создавалась, но не заполнялась НИКОГДА (в коде не было ни одной
        # вставки), поэтому операция `routes` всегда отвечала пусто, а
        # `entrypoints` не знал ни одного маршрута.
        if built.get("route_rows"):
            self.graph.add_routes(built["route_rows"])
        self.graph.commit()
        self._stage(
            rev_id,
            "load",
            round(time.perf_counter() - t0, 3),
            len(built["file_rows"])
            + len(built["node_rows"])
            + len(built["edge_rows"])
            + len(built["text_rows"])
            + len(built.get("route_rows") or []),
        )

        # --- стадия 4: разрешение внешних имён ---
        # На BWO эта стадия идёт 218–280 с, поэтому она тоже не начинается,
        # если бюджета на неё уже нет.
        if budget_over("resolve"):
            return self.report
        t0 = time.perf_counter()
        # Проверка бюджета передаётся ВНУТРЬ проходов: на 4 693 файлах они занимают
        # больше бюджета целиком, и проверка на границе стадии называла следующую
        # стадию вместо настоящей (замер 23.11.2026: «schema», files_done=0).
        # Исключение бюджета здесь ловится ТЕМ ЖЕ обработчиком, что на стадии ast:
        # иначе оно всплывало из run() трейсбеком вместо честного `partial`.
        try:
            if reuse_code_from:
                # Вход «код» не менялся: граф уже разрешён в ревизии-доноре;
                # счётчики покрытия берутся оттуда же, а не выдумываются.
                resolved_cnt, ambiguous_cnt = self._carried_resolve_counts(reuse_code_from)
                import_bound = import_ambiguous = 0
                inherit_resolved = inherit_ambiguous = 0
            else:
                # C#-семантика идёт ПЕРВОЙ: у неё есть полное имя цели, и
                # найденное здесь не должно попасть в резолвер имён (он взял бы
                # первое из шести кандидатов и понизил достоверность до 0,4).
                t_cs = time.perf_counter()
                cs_resolved, _cs_ambiguous = self._resolve_csharp_members(
                    rev_id, check_budget=check_budget
                )
                self._stage(rev_id, "csharp_sem", round(time.perf_counter() - t_cs, 3), cs_resolved)
                if check_budget is not None:
                    check_budget("csharp_sem", cs_resolved)
                resolved_cnt, ambiguous_cnt = self._resolve_external_names(
                    rev_id, check_budget=check_budget
                )
                if check_budget is not None:
                    check_budget("resolve_names", resolved_cnt)
                # Заглушки-УЗЛЫ (Python и др.): строковый резолвер выше их не видит,
                # и без этого прохода межфайловые вызовы оставались невидимыми.
                t_stub = time.perf_counter()
                stub_resolved, _stub_ambiguous = self._resolve_external_nodes(
                    rev_id, check_budget=check_budget
                )
                self._stage(
                    rev_id, "resolve_stubs", round(time.perf_counter() - t_stub, 3), stub_resolved
                )
                if check_budget is not None:
                    check_budget("resolve_stubs", stub_resolved)
                # Рёбра наследования разрешаются отдельно и ДО общих счётчиков не
                # подмешиваются: у них своя природа (класс, а не метод) и своя
                # достоверность. Замер: на revoap все 29 рёбер `extends` вели на
                # заглушки, то есть наследование в графе было невидимым.
                inherit_resolved, inherit_ambiguous = self._resolve_inheritance_names(
                    rev_id, check_budget=check_budget
                )
                if check_budget is not None:
                    check_budget("inheritance", inherit_resolved)
                # Импорты JS/TS: связь задаётся строкой импорта, а не совпадением имён,
                # поэтому стадия идёт после разрешения имён и не пересекается с ним.
                import_bound, import_ambiguous = self._resolve_js_imports(
                    rev_id, check_budget=check_budget
                )
                if check_budget is not None:
                    check_budget("imports_js", import_bound)
        except _BudgetExceeded as exc:
            self.report.budget_exceeded = True
            self.report.budget_stage = exc.stage
            self.report.budget_files_done = exc.files_done
            # Файлы считаются ПО ГРАФУ: `file_count` записи ревизии остаётся нулём, пока
            # ревизия не запечатана. Без этого числа причина говорила только о рёбрах
            # («сделано 67 743»), а решение «поднять бюджет или сократить корпус»
            # принимается по числу файлов.
            written = self._written_files(rev_id)
            self.report.budget_files_written = written
            seconds = round(time.perf_counter() - t_start, 1)
            self.report.budget_seconds_spent = seconds
            self._abort(
                rev_id,
                f"бюджет времени исчерпан на стадии «{exc.stage}» "
                f"(сделано {exc.files_done}): прогон прерван через {seconds} с, "
                f"в незапечатанную ревизию попало файлов {written}, ревизия не закреплена, "
                f"прежний индекс остался рабочим. Увеличьте index.budget_seconds "
                f"или сократите корпус через exclude.",
                t_start,
            )
            return self.report
        self._stage(rev_id, "resolve", round(time.perf_counter() - t0, 3), resolved_cnt)
        if import_bound or import_ambiguous:
            self.report.notes.append(
                f"импорты JS/TS: привязано вызовов {import_bound}, "
                f"не привязано из-за неоднозначности {import_ambiguous}"
            )
        if inherit_resolved or inherit_ambiguous:
            self.report.notes.append(
                f"наследование: привязано к классам {inherit_resolved} рёбер, "
                f"оставлено внешними из-за нескольких кандидатов {inherit_ambiguous}"
            )
        if ambiguous_cnt:
            self.report.notes.append(
                f"не разрешено из-за неоднозначности имени метода: {ambiguous_cnt} рёбер "
                f"(оставлены как внешние ссылки, а не как выдуманные связи)"
            )
        # Утечка JVM должна быть ВИДНА в отчёте, а не только в диспетчере задач
        # (п. 5.6 диагностики 09.12.2026: 38 сирот копились незаметно).
        if proc_lifecycle.IS_WINDOWS:
            alive = proc_lifecycle.count_processes(str(cfg.root))
            self.report.notes.append(
                f"живых JVM после прогона: {alive}"
                + (
                    " — ЭТО УТЕЧКА: процесс пережил запустившего его; см. "
                    "proc_lifecycle и журнал System"
                    if alive
                    else ""
                )
            )

        # --- стадия 4б: внешние контракты (схема БД из миграций) ---
        # Замер на полигоне показал, что без этой стадии слой схемы пуст и операции
        # schema/table_usage бесполезны, хотя конфигурация обещает источник схемы.
        t0 = time.perf_counter()
        from . import schema_db

        schema_info = schema_db.write_schema(cfg, rev_id, self.graph)
        self._stage(
            rev_id,
            "schema",
            round(time.perf_counter() - t0, 3),
            schema_info["tables"],
            schema_info["note"],
        )
        self.report.notes.append(
            f"схема БД: таблиц {schema_info['tables']}, колонок {schema_info['columns']}, "
            f"связей {schema_info['fks']} (источник: {schema_info['files']} файлов миграций)"
        )
        if budget_over("schema"):
            return self.report

        # --- стадия 5: CPG (межпроцедурные связи и потоки данных) ---
        t0 = time.perf_counter()
        # Состояние ключа запоминается ДО стадии. Быстрая переиндексация
        # выставляет cfg.index.joern_enabled = False на время прогона и
        # возвращает назад (watch.py:540,542-543,596), поэтому после прогона
        # значение неотличимо от настройки файла корпуса. Отсюда это отличие
        # НЕВОССТАНОВИМО: доказано только «ключ был выключен в момент стадии».
        # Мало времени до дедлайна — CPG (Joern) не собираем: это самая дорогая
        # стадия, а без неё индекс всё равно пригоден для поиска и схемы.
        left = budget_left()
        skip_cpg, cpg_disabled_reason, cpg_initiator = cpg_disabled_decision(
            joern_enabled=bool(cfg.index.joern_enabled),
            mode=str(self.mode or "full"),
            left=left,
        )
        if skip_cpg and cfg.index.joern_enabled:
            # Бюджет: выключаем ключ на время прогона (как и раньше).
            cfg.index.joern_enabled = False
            self.report.notes.append(
                "режим без CPG: до конца бюджета меньше 45 с, стадия Joern пропущена"
            )
        joern_disabled_by_run = skip_cpg
        # Стадия CPG — одна длинная операция без шага по файлам. Без этой
        # отметки `progress.json` на 12 минут оставался на «ast 78 %», и агент
        # считал прогон зависшим (замер 09.12.2026). Теперь видно самое имя
        # стадии, а процент не выдумывается: его здесь просто нет.
        self._progress("cpg", 0, 0, note="сборка CPG: одна операция без шага по файлам")
        cpg_info = self._build_cpg(rev_id)
        if not cpg_info.get("ok") and not cpg_disabled_reason:
            # Joern запускался и не дал результата: причина — его собственный
            # отказ, а не выключенный ключ.
            _note = str(cpg_info.get("note") or "")
            _code = "not_built"
            if "недоступ" in _note:
                _code = "not_available"
            elif "сборка CPG не удалась" in _note:
                _code = "build_failed"
            elif "экспорт не удался" in _note:
                _code = "export_failed"
            elif "вызовы не извлечены" in _note:
                _code = "no_calls_extracted"
            cpg_disabled_reason = f"{_code}: {_note[:240]}"
            cpg_initiator = "joern"
        if joern_disabled_by_run and not cpg_info.get("ok"):
            # ИЗМЕРЕННЫЙ ДЕФЕКТ ФОРМУЛИРОВКИ. status() из cpg.py отдаёт
            # «CPG отключена в конфигурации (index.joern_enabled=false)», и это
            # было записано в stage_timing и coverage как причина. Замер
            # rev-0069/rev-0070: в YAML ключ true, а выключил его код на время
            # быстрого прогона — то есть причина называлась неверно. Здесь
            # пишется только доказанное, без домысла о том, кто выключил ключ.
            cpg_info["note"] = (
                "CPG в этом прогоне не собиралась (режим без CPG): на момент "
                "стадии index.joern_enabled был выключен. Быстрое выключение "
                "на время прогона делает watch.py и возвращает значение назад, "
                "поэтому «отключена в конфигурации» здесь не утверждается — "
                "с этой стороны настройка файла и выключение кодом неразличимы"
            )

        # --- стадия 5б: перенос графа свойств кода из предыдущей ревизии ---
        # Зачем. В быстром режиме построение CPG пропускается ради скорости
        # (16 с против 21 при полном прогоне). Но при этом терялись уже
        # ПОСТРОЕННЫЕ связи: замерено, что после быстрой переиндексации число
        # рёбер от Joern падало с 693 до 0, а рёбер вида `calls` — с 3 386
        # до 2 693. То есть 16 секунд работы пропадали, а операция `slice`
        # перестала работать, хотя код не менялся.
        #
        # Что делается: рёбра с источником joern-php2cpg переносятся из самой
        # свежей ревизии, где они есть. Переносятся только те, у которых ОБА
        # конца есть в текущей ревизии: если файл удалён или функция переименована,
        # ребро не переносится, и связь честно исчезает. Подмена узла из старой
        # ревизии не делается — иначе в графе появились бы связи на несуществующие
        # объекты.
        #
        # Понижение покрытия читается ДО переноса и сравнивается с ПРЕДЫДУЩЕЙ
        # ревизией, а не с донором рёбер: вопрос не «откуда взяли связи», а
        # «было ли покрытие и пропало ли оно». Замер rev-0069/rev-0070: у первой
        # cpg_used=1 и cpg_calls_added=1203, у второй оба нуля — при полностью
        # совпадающих capability, joern_used, счётчиках и config_hash. По сводке
        # ревизии потеря 1203 рёбер не была видна НИКАК.
        prev_cpg = self._cpg_coverage_of(parent_rev)
        prev_had_cpg = bool(prev_cpg["cpg_used"]) or prev_cpg["cpg_calls_added"] > 0
        cpg_downgraded = bool(prev_had_cpg and not cpg_info.get("ok"))
        cpg_carried_from: str | None = None
        carried = 0

        if not cpg_info.get("ok"):
            carried = self._carry_cpg_edges(rev_id)
            cpg_carried_from = getattr(self, "_cpg_carry_source", None) if carried else None
            if carried:
                cpg_info["carried_from_prev"] = carried
                cpg_info["carried_from_rev"] = cpg_carried_from
                if joern_disabled_by_run:
                    self.report.notes.append(
                        f"CPG в этом прогоне не собиралась (режим без CPG), "
                        f"рёбра вызовов перенесены из {cpg_carried_from}: {carried}"
                    )
                else:
                    self.report.notes.append(
                        f"граф свойств кода перенесён из {cpg_carried_from}: "
                        f"рёбер {carried} (построение CPG не выполнено)"
                    )
                # Донор дописывается и в note стадии: stage_timing читается
                # позже (`index_status`, CLI) и остаётся единственным следом
                # прогона для путей вроде `ensure`, которые отчёт индексатора
                # не показывают.
                cpg_info["note"] = (
                    f"{cpg_info.get('note') or 'CPG не построена'}; "
                    f"рёбра вызовов перенесены из {cpg_carried_from}: {carried}"
                )
            else:
                self.report.notes.append(
                    "граф свойств кода не построен и переносить нечего: операция slice недоступна"
                )
        cpg_info["downgraded"] = cpg_downgraded
        # capability-degraded-reason: причина и инициатор отключения CPG идут в
        # журнал ревизий, rev.json и покрытие — а не только в notes прогона.
        cpg_info["disabled_reason"] = cpg_disabled_reason
        cpg_info["initiator"] = cpg_initiator
        cpg_info["downgrade_reason"] = ""
        if cpg_downgraded:
            # Понижение покрытия сообщается громко и в трёх местах: report.notes
            # (печатают index и reindex), coverage (виден в index_status) и
            # rev.json (поле cpg.downgraded). Молчаливое понижение — тот самый
            # дефект, из-за которого rev-0070 выглядела равноценной rev-0069.
            downgrade_note = (
                f"ПОНИЖЕНИЕ ПОКРЫТИЯ CPG: у предыдущей ревизии {parent_rev} "
                f"cpg_used={int(prev_cpg['cpg_used'])}, рёбер от CPG добавлено "
                f"{int(prev_cpg['cpg_calls_added'])}; в этом прогоне CPG "
                f"не собиралась (cpg_used=0, cpg_calls_added=0)"
            )
            if cpg_disabled_reason:
                downgrade_note += f"; причина: {cpg_disabled_reason} [{cpg_initiator}]"
            if carried and cpg_carried_from:
                downgrade_note += (
                    f". Связи перенесены из {cpg_carried_from}: {carried} рёбер — "
                    f"capability остаётся full, но это НЕ сборка CPG этого прогона"
                )
            else:
                downgrade_note += ". Переносить нечего: связей от CPG в этой ревизии нет"
            cpg_info["downgrade_note"] = downgrade_note
            cpg_info["downgrade_reason"] = downgrade_note
            self.report.notes.append(downgrade_note)

        self._stage(
            rev_id,
            "cpg",
            round(time.perf_counter() - t0, 3),
            cpg_info.get("calls_added", 0),
            cpg_info.get("note"),
        )
        if cpg_info.get("stderr_tail"):
            # Вывод Joern показывается при ЛЮБОМ отказе сборки, а не только когда
            # CPG не подключена вовсе. Замер 16.10.2026: при переносе рёбер отказ
            # («Joern завершился с кодом 1») оставался без причины — а причина,
            # «Cannot unpack libzstd-jni…: Access is denied», лежала в начале
            # stderr и терялась вместе с ним.
            self.report.notes.append(f"вывод Joern: {cpg_info['stderr_tail']}")
        if cpg_info["ok"]:
            # ВНИМАНИЕ: значение берётся ИЗ РЕЗУЛЬТАТА стадии, а не выставляется
            # жёстко в `full`. Стадия умеет вернуть `partial` — случай, когда
            # обходной путь дал записи, но после фильтрации не осталось ни
            # одной, и подтверждённые вызовы в графе есть только от разбора.
            # Жёсткое `full` здесь затирало бы это значение, и клиент получал
            # бы «операции среза доступны» там, где их нет: `slice` проверяет
            # именно `capability == "full"` и падал бы уже на своей стороне.
            cap = str(cpg_info.get("capability") or "full")
            capability = cap
            joern_used = cap == "full"
            self.report.notes.append(cpg_info["note"])
            if cap != "full":
                self.report.notes.append(
                    f"режим определён как {cap}: операции, требующие полных "
                    "свойств кода, недоступны"
                )
        elif cpg_info.get("carried_from_prev"):
            # Связи перенесены из предыдущей ревизии — режим полноценный.
            # Признак capability означает НАЛИЧИЕ межпроцедурных связей в графе,
            # а не факт запуска Joern. Раньше он зависел от факта запуска,
            # и после быстрой переиндексации режим понижался до degraded,
            # хотя все 693 связи были на месте: операция slice отказывалась
            # работать без причины. Найдено tests/test_cpg_carry.py.
            capability = "full"
            joern_used = True
            self.report.notes.append(
                f"граф свойств кода перенесён: рёбер {cpg_info['carried_from_prev']}, режим полный"
            )
        else:
            self.report.notes.append(f"CPG не подключена: {cpg_info['note']}")
            # Если связей в графе нет вообще — только тогда режим неполный.
            try:
                have_cpg = self.graph.conn.execute(
                    "SELECT COUNT(*) AS c FROM edge WHERE rev_id = ? AND sources LIKE ?",
                    (rev_id, "%joern%"),
                ).fetchone()["c"]
            except Exception:
                have_cpg = 0
            if have_cpg:
                capability = "full"
                joern_used = True

        # Режим CPG для rev.json. Различие обязательно и измерено: у
        # rev-0069/rev-0070 capability и joern_used совпадали, потому что после
        # переноса рёбер ревизия объявляется полной. Только это поле показывает,
        # что во второй CPG не собиралась.
        cpg_info["mode"] = (
            "built"
            if cpg_info.get("ok")
            else ("carried" if cpg_info.get("carried_from_prev") else "none")
        )

        # --- стадия 5.5: слой баз данных (только если сбор включён) ---
        # Стоит ПЕРЕД лексикой намеренно: примеры баз попадают в те же чанки, и
        # вычислитель векторов получает их одним проходом, а не вторым запуском.
        # Перед сбором — проверка бюджета: сбор баз ходит в СУБД и на большом
        # наборе баз стоит десятки секунд.
        if budget_over("databases"):
            return self.report
        # Время стадии записывается ЗДЕСЬ: раньше в `stage_timing` уходил
        # литерал 0.0, и стадия, которая ходит в СУБД, объявляла себя
        # бесплатной. Замер 31.10.2026 (профиль быстрой переиндексации):
        # `databases` 0.000 с в ответе против ~10 с факта — расхождение больше,
        # чем весь остаток необъяснённого времени (строки `databases 0.000s`).
        t_db = time.perf_counter()
        db_stats = self._collect_databases(rev_id)
        db_seconds = round(time.perf_counter() - t_db, 3)

        # --- стадия 6: лексика и вектор ---
        # Лексика с векторами на BWO идёт 150–180 с: не начинаем её без
        # остатка бюджета, иначе прогон выйдет за предел обязательно.
        if budget_over("lexvec"):
            return self.report
        t0 = time.perf_counter()
        # --- стадия 6а: документный слой ---
        if reuse_docs_from:
            # Вход «документы» не менялся: документный слой донора переносится
            # в новую ревизию (код разобран заново, документы — нет).
            carried_docs = self._carry_docs_layer(rev_id, reuse_docs_from)
            self.report.notes.append(
                f"вход «документы» не менялся с {reuse_docs_from}: документный слой "
                f"перенесён (паспортов {carried_docs.get('document', 0)}, чанков "
                f"{carried_docs.get('document_chunk', 0)})"
            )
        doc_info = self._write_documents(rev_id, built.get("documents") or [])
        if doc_info.get("documents"):
            self.report.notes.append(
                f"документы: файлов {doc_info['documents']}, чанков "
                f"{doc_info.get('chunks', 0)}, failed {doc_info['failed']}, "
                f"not_indexed_by_edition {doc_info['not_indexed_by_edition']}, "
                f"токенов p95 {doc_info.get('tokens_p95', 0)}"
            )
        if doc_info.get("problems"):
            first = doc_info["problems"][0]
            self._abort(
                rev_id,
                "документный слой: валидатор нашёл нарушений "
                f"{len(doc_info['problems'])} (проверка {first.get('check')}: "
                f"{first.get('detail')}). Ревизия не закреплена, прежний индекс "
                "остался рабочим.",
                t_start,
            )
            return self.report
        # --- стадия 6б: документный граф (этап 2, только с флагом) ---
        # Стоит ПОСЛЕ записи документных чанков (иначе адресовать упоминания
        # некуда) и ДО лексики (там уже нечего ждать). Отказ прохода не
        # прерывает прогон: кодовый слой от него не зависит, а причина попадает
        # в заметки и в запись стадии — «не собрано» остаётся отличимым от
        # «собрано и пусто».
        if doc_graph:
            t_graph = time.perf_counter()
            from . import docgraph_extract as extract_mod
            from . import edition as edition_mod

            denial = edition_mod.feature_denial("doc-graph")
            if denial:
                self._stage(
                    rev_id, "docgraph", round(time.perf_counter() - t_graph, 3), 0, note=denial
                )
                self.report.notes.append(denial)
                self.report.docgraph = {
                    "collected": False,
                    "code": "edition_refused",
                    "reason": denial,
                    "stats": {},
                }
                graph_info = None
            else:
                graph_info = extract_mod.run(self.cfg, rev_id, limit=limit_files)
            if graph_info is not None:
                graph_note = extract_mod.describe(graph_info)
                self._stage(
                    rev_id,
                    "docgraph",
                    round(time.perf_counter() - t_graph, 3),
                    int((graph_info.get("stats") or {}).get("entities") or 0),
                    note=graph_note,
                )
                self.report.notes.append(graph_note)
                self.report.docgraph = graph_info
            # Derived-факты и рёбра деривации строятся ПОСЛЕ записи графа: вход у
            # них — цитата из графа, и до его записи связывать нечего.
            from . import provenance as provenance_mod

            prov_stats = provenance_mod.build_derived(self.lexvec.conn, rev_id)
            self.report.notes.append(
                "провенанс: выведенных фактов "
                f"{prov_stats['derived']}, рёбер к входам {prov_stats['edges']}, "
                f"без входа {prov_stats['inputs_missing']}"
            )
            self.report.provenance = prov_stats
            # Каскад устаревания (X7): изменение входа доказывается sha256
            # версии документа в предыдущей ревизии, а не догадкой о правке.
            cascade_stats = provenance_mod.auto_cascade(self.lexvec.conn, rev_id)
            if cascade_stats.get("marked") or cascade_stats.get("changed_documents"):
                self.report.notes.append(
                    "устаревание: изменённых документов "
                    f"{cascade_stats['changed_documents']}, помечено выводов "
                    f"{cascade_stats['marked']}"
                    + (f" ({cascade_stats['reason']})" if cascade_stats.get("reason") else "")
                )
        if budget_over("lexvec"):
            return self.report
        t0 = time.perf_counter()
        lex = self._build_lexvec(rev_id, built["chunks"], with_vectors)
        # Слой баз показывается отдельной стадией: видно, собран он или
        # почему не собран. Без этого «пусто» и «выключено» выглядят
        # одинаково, а это разные состояния.
        if db_stats:
            self.report.databases = db_stats
            graph_stats = db_stats.get("graph") or {}
            db_note = describe_db_layer(db_stats)
            self._stage(
                rev_id, "databases", db_seconds, int(graph_stats.get("tables", 0)), note=db_note
            )
            if db_note:
                self.report.notes.append(db_note)
        self._stage(rev_id, "lexvec", round(time.perf_counter() - t0, 3), len(built["chunks"]))
        if lex["note"]:
            self.report.notes.append(f"векторный слой: {lex['note']}")

        # --- стадия 4в: целостность ссылок (этап 10) ---
        # Ребро обязано вести в СУЩЕСТВУЮЩИЙ узел. Замер 30.10.2026 (rev-0925):
        # 249 рёбер вели на адреса `@ext:`/`@file:`/`@table:`/`@php:`, которых
        # не было среди узлов ни одной ревизии хранилища. Такое ребро нельзя
        # открыть по адресу, а ответ, показавший его, выдаёт вывод за связь:
        # у связи нет ни определения, ни места.
        #
        # Стадия стоит ПОСЛЕ разрешения имён и после CPG: разрешение имён
        # удаляет заменённые рёбра (иначе задвоение факта), поэтому заглушки,
        # заведённые раньше, остались бы без рёбер — узлами-сиротами.
        t0 = time.perf_counter()
        from . import references as references_mod

        refs_info = references_mod.materialize(
            self.graph.conn, rev_id, add_nodes=self.graph.add_nodes
        )
        self._stage(
            rev_id, "refs", round(time.perf_counter() - t0, 3), int(refs_info.get("created") or 0)
        )
        self.report.notes.append(references_mod.describe_note(refs_info))
        self.report.references = refs_info

        # --- покрытие и запечатывание ---
        self._write_coverage(rev_id, scan, built, resolved_cnt, ambiguous_cnt, lex, cpg_info)
        # В журнал пишется ЧИСЛО УНИКАЛЬНЫХ УЗЛОВ, а не число строк.
        #
        # Дефект учёта, найденный замером (tools/measure_node_dupes2.py):
        # раньше здесь стояло len(built["node_rows"]) — длина списка строк.
        # Но ключ таблицы node — (rev_id, node_id), и строки с одним node_id
        # перезаписывают друг друга. На корпусе z это давало 2227 в журнале
        # против 1290 фактически — расхождение 42%, из-за которого показалось,
        # будто индекс теряет узлы.
        #
        # Проверено раздельно: по узлам КОДА (функции, методы, классы)
        # схлопываний НОЛЬ. Все 920 схлопываний — это классы CSS (1441 строка
        # → 521 узел), и так задумано: имя класса — общий ключ без пути,
        # иначе определение в стилях и использование в разметке не сопоставить.
        #
        # Уникальность берётся из таблицы, а не из длины списка строк.
        #
        # Ключ таблицы node — (rev_id, node_id), и строки с одним node_id
        # перезаписывают друг друга. На корпусе z длина списка давала 2227
        # против 1290 фактических — расхождение 42%, из-за которого показалось,
        # будто индекс теряет узлы.
        #
        # Проверено раздельно (tools/measure_node_dupes2.py): по узлам КОДА
        # схлопываний НОЛЬ. Все 920 схлопываний — это классы CSS (1441 строка
        # → 521 узел), и так задумано: имя класса — общий ключ без пути, иначе
        # определение в стилях и использование в разметке не сопоставить.
        # Число файлов — из таблицы, а не из длины списка строк: ключ `file`
        # (rev_id, path) перезаписывает повторную строку, и `.html` в режиме
        # `document` даёт две строки на один файл (измерено: +4 на корпусе
        # RAGRAF, ревизия называла 912 при фактических 908).
        actual_files = self.graph.count_files(rev_id)
        if not actual_files:
            # Пустая таблица — не «ноль файлов», а повод считать по списку:
            # иначе запись ревизии противоречила бы отчёту прогона.
            actual_files = len(built["file_rows"])
        unique_nodes = self.graph.count_nodes(rev_id)
        # Число рёбер тоже берётся из таблицы, а не из длины списка.
        #
        # Второй дефект учёта: между подсчётом edge_rows и этой строкой
        # работают стадии, которые ДОБАВЛЯЮТ рёбра — разрешение внешних имён
        # (_resolve_external_names) и перенос графа свойств кода
        # (_carry_cpg_edges). На z журнал показывал 12499, а таблица
        # содержала 12956.
        actual_edges = self.graph.count_edges(rev_id)
        # Запечатывание — тоже стадия, и раньше она не попадала в профиль:
        # сумма стадий была меньше фактического прогона на величину открытия
        # хранилищ, запечатывания, ротации и закрытия. Профиль обязан
        # покрывать прогон целиком, иначе «где ушло время» отвечается догадкой.
        t_seal = time.perf_counter()
        self.graph.finish_rev(
            rev_id,
            actual_files,
            unique_nodes,
            actual_edges,
            capability,
            joern_used,
        )
        self.control.seal_rev(
            rev_id,
            actual_files,
            unique_nodes,
            actual_edges,
            capability,
            joern_used,
            # Паспорт ревизии: окружение (версии извлекателей), режим CPG и
            # суммы — в rev.json, а не только в graph.sqlite. Замер
            # rev-0069/rev-0070 показал, что без этого активная ревизия
            # выглядит равноценной даже когда CPG в ней не собиралась.
            extractor_versions=ctx.extractor_versions,
            cpg={
                "mode": cpg_info.get("mode"),
                "used": bool(cpg_info.get("ok")),
                "calls_added": int(cpg_info.get("calls_added", 0) or 0),
                "carried_from": cpg_info.get("carried_from_rev"),
                "downgraded": bool(cpg_info.get("downgraded")),
                "disabled_reason": cpg_info.get("disabled_reason", ""),
                "initiator": cpg_info.get("initiator", ""),
                "downgrade_reason": cpg_info.get("downgrade_reason", ""),
            },
            corpus_hash=scan.corpus_hash,
            config_hash=cfg.config_hash,
        )
        self._stage(rev_id, "seal", round(time.perf_counter() - t_seal, 3), int(actual_edges))
        # Прогресс закрывается ПОСЛЕДНИМ: агент видит 100 % и finished=true.
        total_files = len(scan.files)
        self._progress("seal", total_files, total_files, finished=True)
        if budget_over("lexvec"):
            return self.report

        t_rotate = time.perf_counter()
        rotated = self.control.rotate(cfg.index.retain_revs, getattr(cfg.index, "rotate_batch", 1))
        self._stage(rev_id, "rotate", round(time.perf_counter() - t_rotate, 3), len(rotated))
        if rotated:
            self.report.notes.append(
                f"ротация: данные ревизий {', '.join(rotated)} удалены из хранилищ "
                f"(история сохранена)"
            )
        # Политика хранения (этап 9): артефакты CPG и временные файлы убираются
        # здесь же. Они растут при каждой ПОЛНОЙ переиндексации, а команду
        # `compact` никто не запускает по расписанию — без этого шага политика
        # остаётся объявлением (замер 30.10.2026: 17,8 ГБ в `.ragraf/cpg`).
        # VACUUM тут не выполняется: он блокирует файл на десятки секунд.
        try:
            from . import storage as storage_mod

            compacted = storage_mod.auto_compact(cfg)
            if not compacted.get("skipped"):
                cpg_mb = round(
                    int((compacted.get("cpg_removed") or {}).get("bytes", 0)) / 1_048_576, 1
                )
                temp_files = int((compacted.get("temp_removed") or {}).get("files", 0))
                if cpg_mb or temp_files:
                    self.report.notes.append(
                        f"хранение: убрано артефактов CPG {cpg_mb} МБ, "
                        f"временных файлов {temp_files} (VACUUM — отдельной командой)"
                    )
        except Exception as error:  # noqa: BLE001 — уборка не имеет права ронять индексацию
            self.report.notes.append(
                f"хранение: автоочистка не выполнена ({type(error).__name__}: {error})"
            )

        self.report.ok = True
        self.report.capability = capability
        self.report.seconds = round(time.perf_counter() - t_start, 3)
        self.report.stages = list(self._stages)
        # revision-counters-single-source: отчёт прогона называет ТЕ ЖЕ числа,
        # что rev_history (уникальные строки таблиц после всех стадий), а не
        # длину списков строк: она больше (схлопывание по ключу, рёбра,
        # добавленные резолверами и переносом CPG). Замер A/B: журнал
        # rev-0001 — 2242/13304, rev_history — 2906/13116.
        self.report.files = actual_files
        self.report.nodes = unique_nodes
        self.report.edges = actual_edges
        self.report.chunks = len(built["chunks"])
        self.report.vectors = lex["created"] + lex["reused"]
        self.report.vectors_reused = lex["reused"]
        self.report.vectors_created = lex["created"]
        self.report.embedding_available = lex["note"] is None
        self.report.embedding_note = lex["note"]
        self.report.counts_by_kind = built["kind_counts"]
        self.report.counts_by_edge = built["edge_counts"]
        self.report.parse_status = built["parse_status"]
        self.report.parse_reasons = built["parse_reasons"]
        self.report.resolved_by_name = resolved_cnt
        return self.report

    # ------------------------------------------------------------------
    # Стадии
    # ------------------------------------------------------------------

    def _scan(self, limit_files: int | None) -> CorpusScan:
        from . import corpus

        result = corpus.scan(self.cfg)
        if limit_files is not None:
            result.files = result.files[:limit_files]
        return result

    def _build_facts(
        self, rev_id: str, scan: CorpusScan, check_budget=None, reuse_code_from: str = "",
        reuse_docs_from: str = "",
    ) -> dict:
        cfg = self.cfg
        file_rows: list[tuple] = []
        node_rows: list[tuple] = []
        edge_rows: list[tuple] = []
        text_rows: list[tuple] = []
        chunks: list[ChunkRec] = []
        # Документы, разобранные документным слоем: паспорт, узлы и чанки.
        # Отдельный список, а не часть `chunks`: паспорт документа (в том числе
        # НЕразобранного) обязан попасть в отчёт, а чанк — нет.
        #
        # Имя НЕ `documents`: внутри ветки документов стоит `from . import documents`,
        # и список был бы затён модулем — ошибка «module object is not iterable»
        # при записи. Проверено прогоном: с затением индексация падала.
        doc_layer_docs: list = []
        route_rows: list[tuple] = []
        kind_counts: dict[str, int] = {}
        edge_counts: dict[str, int] = {}
        parse_status: dict[str, int] = {}
        ast_notes: list[str] = []
        # Причины провалов и неполного разбора: в конец отчёта они попадают
        # свернутыми по виду и тексту, а не списком на тысячу строк.
        parse_reasons: list[tuple[str, str]] = []

        # Раньше здесь были два жёстких набора:
        #   PARSE_LANGS = {"php", "css", "html"}
        #   TEXT_LANGS  = {"markdown", "sql", "javascript"}
        # Всё остальное отбрасывалось со статусом "skipped". Это и была причина,
        # по которой .ps1, .sh, .bat, .cs, .pl, .py не попадали в индекс:
        # их языков просто не было ни в одном из наборов.
        #
        # Теперь решение принимается по факту: есть ли у языка извлекатель
        # с разбором дерева. Список языков с разбором живёт в одном месте —
        # в профилях extract/generic.py, поэтому расхождение между картой
        # расширений и индексатором больше невозможно.
        parse_langs = self._parse_languages()

        # DOC-ONLY (code-docs-split): пути входа «код» в этом прогоне не читаются
        # и не разбираются — их строки переносятся из ревизии-донора ниже.
        reused_paths: set[str] = (
            {cf.path for cf in scan.files if inlets.inlet_of(cf.path) == inlets.INLET_CODE}
            if reuse_code_from
            else set()
        )
        # Обратный случай (срез 5): пересобирается только код, а вход
        # «документы» не менялся — их файлы не читаются и не разбираются,
        # строки и чанки переносятся из донора.
        reused_docs_paths: set[str] = (
            {cf.path for cf in scan.files if inlets.inlet_of(cf.path) == inlets.INLET_DOCS}
            if reuse_docs_from
            else set()
        )

        # Контрольная точка бюджета: каждые 32 файла, а не на каждом — вызов
        # `time.perf_counter` и проверка дедлайна дешевы, но не бесплатны, а
        # стадия идёт по тысячам файлов. Шаг выбран так, чтобы остановка
        # укладывалась в доли секунды от момента исчерпания бюджета.
        # Режим HTML читается ОДИН раз на прогон: настройка глобальная, а вызов
        # хранилища настроек на каждый файл — это чтение файла тысячи раз.
        html_mode = "code"
        try:
            from .settings import SettingsStore

            html_mode = str(SettingsStore().load().get("documents_html_mode") or "code")
        except Exception:  # noqa: BLE001 — без настроек работает прежний путь
            html_mode = "code"
        # Файлы, чьи ЧАНКИ уже сделал документный слой: у них разбор деревом
        # остаётся ради символов и маршрутов, но своих чанков он не добавляет —
        # иначе один файл дал бы два набора чанков и поиск показывал бы дубли.
        doc_chunked: set[str] = set()
        processed = 0
        for cf in scan.files:
            processed += 1
            if check_budget is not None and processed % 32 == 0:
                check_budget("ast", processed)
            # Прогресс для агента, опрашивающего status: стадия, файлы, процент.
            self._progress("ast", processed, len(scan.files))
            # Самая долгая стадия обновляет признак живости замка на ходу:
            # иначе на корпусе в тысячи файлов стадия `ast` идёт минутами и
            # замок живого прогона выглядит молчащим.
            self.beat()
            if reused_paths and cf.path in reused_paths:
                # Вход «код» не менялся: строки кода берутся из донора.
                continue
            if reused_docs_paths and cf.path in reused_docs_paths:
                # Вход «документы» не менялся: слой и чанки берутся из донора.
                continue
            declined = docread.declines(cf.path)
            if declined:
                # Формат наш, но возможность выключена. Файл не читается вовсе:
                # причина уже известна, а чтение четырёхгигабайтного архива ради
                # неё — работа без пользы. В отчёт он попадает со статусом и
                # причиной, поэтому «выключено» не выглядит как «файла нет».
                from . import docindex as docindex_mod

                declined_doc = docindex_mod.Document(
                    path=cf.path,
                    status="not_indexed_by_edition",
                    reason=declined,
                    reader="archive",
                    sha256=cf.sha256 or "",
                )
                doc_layer_docs.append(declined_doc)
                file_rows.append(
                    (
                        rev_id,
                        cf.path,
                        cf.lang,
                        0,
                        cf.sha256,
                        "metadata_only",
                        f"docread:archive; {declined}",
                        "utf-8",
                    )
                )
                parse_status["metadata_only"] = parse_status.get("metadata_only", 0) + 1
                continue
            if docread.handled_in_index(cf.path, html_mode):
                # Документный слой (фаза A). Стоит ПЕРЕД ветвлением по языкам,
                # потому что `.md`, `.txt`, `.log` приходят как ТЕКСТОВЫЕ языки,
                # а не как `document`: проверка внутри ветки DOCUMENT_LANG не
                # увидела бы ни одного файла.
                #
                # Отличие от прежнего пути принципиальное: адрес чанка — адрес
                # ФАЙЛА (строки, якорь), а не строка извлечённого текста. Прежний
                # путь давал `path:12`, которого в PDF нет; такое свойство было
                # закреплено проверкой `tests/test_documents_index.py`.
                document = self._read_document(cf.path, cf.abs_path, cf.sha256)
                doc_layer_docs.append(document)
                note = f"docread:{document.reader or '—'}"
                if document.reason:
                    note += f"; {document.reason}"
                if document.status == "ok":
                    file_status = "text"
                    parse_status["text"] = parse_status.get("text", 0) + 1
                else:
                    file_status = "metadata_only"
                    parse_status["metadata_only"] = parse_status.get("metadata_only", 0) + 1
                file_rows.append(
                    (
                        rev_id,
                        cf.path,
                        cf.lang,
                        int(document.lines or 0),
                        cf.sha256,
                        file_status,
                        note,
                        "utf-8",
                    )
                )
                chunks.extend(self._document_chunks(document))
                doc_chunked.add(cf.path)
                # HTML в режиме `document`: чанки даёт слой, но символы, классы
                # и маршруты приходят только из разбора деревом. Поэтому файл
                # не выходит из цикла: ниже он будет разобран, а его собственные
                # чанки подавлены (иначе дубли в поиске).
                if not (cf.lang == "html" and html_mode == "document"):
                    continue

            if cf.lang == DOCUMENT_LANG:
                # Документы читает извлекатель, а не голый `read_bytes`: PDF и
                # Office — контейнеры. Нет библиотеки или формат старый — файл
                # учитывается как `metadata_only` с причиной, а не теряется молча.
                from . import documents

                doc = documents.extract(cf.abs_path)
                if doc.status != "ok":
                    file_rows.append(
                        (rev_id, cf.path, cf.lang, 0, cf.sha256, "metadata_only", doc.reason, "")
                    )
                    parse_status["metadata_only"] = parse_status.get("metadata_only", 0) + 1
                    continue
                body = doc.text.encode("utf-8")
                note = f"extract:{doc.kind}"
                if doc.reason:
                    note += f"; {doc.reason}"
                file_rows.append(
                    (
                        rev_id,
                        cf.path,
                        cf.lang,
                        len(doc.text.splitlines()),
                        cf.sha256,
                        "text",
                        note,
                        "utf-8",
                    )
                )
                parse_status["text"] = parse_status.get("text", 0) + 1
                chunks.extend(self._text_chunks(cf.path, body, cfg, cf.lang))
                continue

            try:
                data = cf.abs_path.read_bytes()
            except OSError as exc:
                note = f"чтение: {type(exc).__name__}: {exc}"
                file_rows.append(
                    (rev_id, cf.path, cf.lang, cf.lines, cf.sha256, "failed", note, "")
                )
                parse_reasons.append(("failed", note))
                parse_status["failed"] = parse_status.get("failed", 0) + 1
                continue

            if cf.lang not in parse_langs:
                # Язык без разбора деревом: узлов и рёбер не даёт, но попадает
                # в поиск через текстовые чанки. Раньше такие файлы молча
                # отбрасывались, поэтому по документации, конфигам и скриптам
                # batch/SQL поиск ничего не находил.
                file_rows.append(
                    (
                        rev_id,
                        cf.path,
                        cf.lang,
                        cf.lines,
                        cf.sha256,
                        "text",
                        None,
                        textdec.detect(data),
                    )
                )
                parse_status["text"] = parse_status.get("text", 0) + 1
                chunks.extend(self._text_chunks(cf.path, data, cfg, cf.lang))
                continue

            res = self.extractor.extract(cf.path, data)
            file_rows.append(
                (
                    rev_id,
                    cf.path,
                    cf.lang,
                    res.lines,
                    res.sha256,
                    res.parse_status,
                    res.parse_note,
                    res.encoding,
                )
            )
            parse_status[res.parse_status] = parse_status.get(res.parse_status, 0) + 1

            for s in res.symbols:
                # B5: заглушка внешней цели НЕ ОБЪЯВЛЕНА НИ В ОДНОМ файле —
                # `extract/generic.py:585` делает ОДИН узел на весь корпус.
                # Прежняя редакция писала ей путь и строки текущего файла,
                # а ключ таблицы `node` — `(rev_id, node_id)` и запись идёт
                # `INSERT OR REPLACE` (`revisions.py`): у общей заглушки
                # оставался путь ПОСЛЕДНЕГО файла, который её упомянул.
                # Измерено на rev-0070 и подтверждено на rev-0073: узел
                # `fqn='python:cwd'`, `kind='external'` имел
                # `path='tools/ragraf-mcp-http.py'`, `start_line=138`, хотя
                # объявления в этом файле нет; в callees это читалось как связь
                # с чужим файлом. Схема допускает NULL в этих колонках
                # (`store.py:133-146` — `path TEXT`, `start_line INTEGER`).
                # `end_line` обнуляется вместе с `start_line`: оставить его —
                # значит сохранить выдуманный адрес в чужом файле.
                #
                # Свойство `shared` (P1-3): так помечены узлы, ОБЩИЕ для
                # корпуса, — ключ перевода (`tpl:reg.months`), маршрут,
                # пакетная переменная Perl. Их адрес — тоже чужой: `%{key}`
                # встречается в десяти шаблонах, и запись пути последнего из
                # них выдала бы один шаблон за место объявления ключа.
                is_stub = s.kind == "external" or bool(
                    (getattr(s, "props", None) or {}).get("shared")
                )
                node_rows.append(
                    (
                        rev_id,
                        s.node_id,
                        s.kind,
                        s.name,
                        s.fqn,
                        None if is_stub else res.path,
                        None if is_stub else s.start_line,
                        None if is_stub else s.end_line,
                        s.signature,
                        util.dumps(s.props),
                        "structural",
                    )
                )
                kind_counts[s.kind] = kind_counts.get(s.kind, 0) + 1
            for e in res.edges:
                uid = util.stable_id(e.src, e.dst, e.kind, res.path, e.evidence_line)
                edge_rows.append(
                    (
                        rev_id,
                        uid,
                        e.src,
                        e.dst,
                        e.kind,
                        e.provenance,
                        res.path,
                        e.evidence_line,
                        e.confidence,
                        util.dumps(list(e.sources)),
                        # U4: свойства ребра обязательны к записи. Раньше признак
                        # вида доступа к таблице вычислялся и терялся здесь, из-за
                        # чего table_usage не мог отделить чтение от записи.
                        util.dumps(dict(getattr(e, "props", {}) or {})),
                    )
                )
                edge_counts[e.kind] = edge_counts.get(e.kind, 0) + 1
            for t in res.texts:
                text_rows.append(
                    (
                        rev_id,
                        t.chunk_id,
                        t.owner_node_id,
                        res.path,
                        t.start_line,
                        t.end_line,
                        t.text_kind,
                        t.raw,
                    )
                )
            route_seen: set[tuple[str, str]] = set()
            for rt in getattr(res, "routes", None) or []:
                route_key = str(rt.get("route", ""))
                method = str(rt.get("method", ""))
                # Повтор маршрута в файле даёт одну запись реестра: строки
                # разных вызовов одного и того же адреса — не разные точки
                # входа. Иначе на BWO в реестре оказалось 169 тысяч строк
                # (одна разметка даёт десятки повторов), и операция `routes`
                # перебирала их секундами.
                pair = (route_key, method)
                if pair in route_seen:
                    continue
                route_seen.add(pair)
                route_rows.append(
                    (
                        rev_id,
                        util.stable_id("route", res.path, route_key),
                        res.file_node_id,
                        route_key,
                        method,
                        res.path,
                        int(rt.get("line", 0) or 0),
                        0.9,
                    )
                )
            if cf.path in doc_chunked:
                # Чанки этого файла уже сделал документный слой: разбор деревом
                # здесь работает только для символов, рёбер и маршрутов.
                file_chunks = []
            else:
                file_chunks = self.extractor.chunks(
                    res,
                    data,
                    by_symbol=cfg.chunking.by_symbol,
                    max_lines=cfg.chunking.max_chunk_lines,
                    min_lines=cfg.chunking.min_chunk_lines,
                )
            # Извлекатель нового языка может вернуть пустой список чанков,
            # если структура не нашлась (например, файл без объявлений).
            # Тогда файл должен попасть в поиск текстовыми чанками — иначе
            # он окажется в индексе в виде одних рёбер без текста, и поиск
            # по содержимому его не найдёт.
            if not file_chunks and cf.path not in doc_chunked:
                file_chunks = self._text_chunks(cf.path, data, cfg, cf.lang)
            chunks.extend(file_chunks)
            if res.parse_status != "ok":
                ast_notes.append(f"{res.path}: {res.parse_status}")
                parse_reasons.append((res.parse_status, res.parse_note or "причина не названа"))

        reused_from = ""
        if reuse_code_from and reused_paths:
            carried = self._carry_code_rows(rev_id, reuse_code_from, reused_paths)
            file_rows.extend(carried["file_rows"])
            node_rows.extend(carried["node_rows"])
            edge_rows.extend(carried["edge_rows"])
            text_rows.extend(carried["text_rows"])
            route_rows.extend(carried["route_rows"])
            chunks.extend(carried["chunks"])
            for key, value in carried["parse_status"].items():
                parse_status[key] = parse_status.get(key, 0) + value
            for key, value in carried["kind_counts"].items():
                kind_counts[key] = kind_counts.get(key, 0) + value
            for key, value in carried["edge_counts"].items():
                edge_counts[key] = edge_counts.get(key, 0) + value
            reused_from = reuse_code_from

        reused_docs = ""
        if reuse_docs_from and reused_docs_paths:
            carried_docs = self._carry_code_rows(
                rev_id, reuse_docs_from, reused_docs_paths, inlet=inlets.INLET_DOCS)
            file_rows.extend(carried_docs["file_rows"])
            node_rows.extend(carried_docs["node_rows"])
            edge_rows.extend(carried_docs["edge_rows"])
            text_rows.extend(carried_docs["text_rows"])
            route_rows.extend(carried_docs["route_rows"])
            chunks.extend(carried_docs["chunks"])
            for key, value in carried_docs["parse_status"].items():
                parse_status[key] = parse_status.get(key, 0) + value
            for key, value in carried_docs["kind_counts"].items():
                kind_counts[key] = kind_counts.get(key, 0) + value
            for key, value in carried_docs["edge_counts"].items():
                edge_counts[key] = edge_counts.get(key, 0) + value
            reused_docs = reuse_docs_from

        return {
            "file_rows": file_rows,
            "node_rows": node_rows,
            "edge_rows": edge_rows,
            "text_rows": text_rows,
            "route_rows": route_rows,
            "chunks": chunks,
            "documents": doc_layer_docs,
            "kind_counts": kind_counts,
            "edge_counts": edge_counts,
            "parse_status": parse_status,
            "parse_reasons": summarize_parse_reasons(parse_reasons),
            "ast_notes": ast_notes,
            "reused_code_from": reused_from,
            "reused_docs_from": reused_docs,
        }

    def _cpg_coverage_of(self, rev_id: str | None) -> dict[str, float]:
        """Покрытие CPG указанной ревизии: собран ли граф и сколько рёбер добавлено.

        Нужно, чтобы понижение покрытия было видно. Измерено на rev-0069/rev-0070:
        у rev-0069 `coverage.cpg_used=1` и `cpg_calls_added=1203`, у rev-0070 оба
        нуля, но у обеих ревизий совпадали `capability=full`, `joern_used=1`,
        счётчики файлов/узлов/рёбер и `config_hash` — по сводке ревизии потеря
        покрытия не читалась вообще. Сравнение с предыдущей ревизией — единственный
        способ её заметить изнутри прогона.

        Чтение идёт по позиции столбца, а не по имени: у обычного соединения
        sqlite3 нет row_factory, и обращение по имени упало бы с TypeError.
        Возвращаются нули, если данных нет — «неизвестно» здесь неотличимо от
        «не было», и в обе стороны это безопаснее выдуманного значения.
        """
        out = {"cpg_used": 0.0, "cpg_calls_added": 0.0}
        if not rev_id:
            return out
        try:
            rows = self.graph.conn.execute(
                "SELECT metric, value FROM coverage WHERE rev_id = ?"
                " AND metric IN ('cpg_used', 'cpg_calls_added')",
                (rev_id,),
            ).fetchall()
        except Exception:
            return out
        for row in rows:
            try:
                metric = str(row[0])
                if metric in out:
                    out[metric] = float(row[1] or 0)
            except (TypeError, ValueError, IndexError):
                continue
        return out

    def _carry_cpg_edges(self, rev_id: str) -> int:
        """Перенести рёбра графа свойств кода из свежей ревизии, где они есть.

        Почему перенос, а не пересборка. Построение графа свойств кода занимает
        около 16 с — это самая дорогая стадия. Ради экономии она пропускается
        при быстрой переиндексации. Но если связи просто не записать, то:
          * исчезают уже вычисленные 693 ребра (замер на полигоне);
          * число рёбер `calls` падает с 3 386 до 2 693 — теряются доказанные
            связи, а остаются только выведенные разбором дерева;
          * операция `slice` перестаёт работать, хотя код не менялся.
        Повторно строить граф — только чтобы вернуть то же — бессмысленно.

        Что переносится и что нет:
          * переносятся рёбра с источником `joern-php2cpg`;
          * ребро переносится ТОЛЬКО если оба его конца есть в текущей ревизии:
            при удалённом файле или переименованной функции связь честно исчезает;
          * идентификатор ребра сохраняется, поэтому повторный запуск
            не создаёт дубликатов (запись идёт через INSERT OR REPLACE).

        Возвращается число перенесённых рёбер (сигнатура не меняется: значение
        читают вызывающий код и проверки). Ревизия-донор запоминается в
        `self._cpg_carry_source` — она нужна в rev.json и в текстах отчёта,
        чтобы перенос был отличим от собственной сборки CPG.
        """
        self._cpg_carry_source: str | None = None
        try:
            # Ищется самая свежая ДРУГАЯ ревизия, в которой были рёбра от Joern.
            row = self.graph.conn.execute(
                """SELECT rev_id, COUNT(*) AS c FROM edge
                    WHERE rev_id <> ? AND sources LIKE '%joern%'
                    GROUP BY rev_id ORDER BY rev_id DESC LIMIT 1""",
                (rev_id,),
            ).fetchone()
            if not row or not row["c"]:
                return 0
            source_rev = str(row["rev_id"])
            self._cpg_carry_source = source_rev

            # Узлы текущей ревизии: по ним проверяются концы рёбер.
            current_nodes = {
                str(r["node_id"])
                for r in self.graph.conn.execute(
                    "SELECT node_id FROM node WHERE rev_id = ?", (rev_id,)
                ).fetchall()
            }

            rows = self.graph.conn.execute(
                """SELECT edge_uid, src, dst, kind, provenance, evidence_path,
                          evidence_line, confidence, sources, props
                     FROM edge WHERE rev_id = ? AND sources LIKE '%joern%'""",
                (source_rev,),
            ).fetchall()

            new_rows: list[tuple] = []
            skipped = 0
            for r in rows:
                if str(r["src"]) not in current_nodes or str(r["dst"]) not in current_nodes:
                    # Один из концов исчез: связь переносить нельзя, иначе
                    # в графе появится ребро в никуда.
                    skipped += 1
                    continue
                new_rows.append(
                    (
                        rev_id,
                        r["edge_uid"],
                        r["src"],
                        r["dst"],
                        r["kind"],
                        r["provenance"],
                        r["evidence_path"],
                        r["evidence_line"],
                        r["confidence"],
                        r["sources"],
                        r["props"],
                    )
                )
            if new_rows:
                self.graph.add_edges(new_rows)
                self.graph.commit()
            if skipped:
                self.report.notes.append(
                    f"при переносе графа свойств кода пропущено рёбер {skipped}: "
                    f"один из концов отсутствует в новой ревизии"
                )
            return len(new_rows)
        except Exception as exc:
            self.report.notes.append(
                f"перенос графа свойств кода не выполнен: {type(exc).__name__}: {exc}"
            )
            return 0

    # ------------------------------------------------------------------
    # DOC-ONLY: перенос строк кода из ревизии-донора (code-docs-split, срез 4)
    # ------------------------------------------------------------------

    def _reuse_source(
        self, parent_rev: str | None, scan: CorpusScan, ctx: StageContext
    ) -> tuple[str, str]:
        """Вход, который пересобирается один, и ревизия-донор: (kind, rev).

        `kind` — какой вход ИЗМЕНИЛСЯ (его и пересобираем), второй переносим:
          * `("docs", rev)` — изменились только документы, донор даёт код
            (срез 4: AST по коду пропускается);
          * `("code", rev)` — изменился только код, донор даёт документы
            (срез 5: документный слой и чанки документов не пересобираются).
        Условия переноса (любое нарушение — `("", "")`, обычный разбор):
          * есть активная ревизия в состоянии `ready`;
          * `config_hash` и версии экстракторов совпадают с текущими — иначе
            состав файлов или результат разбора мог измениться;
          * суммы входов (`inlets.changed_inlets`) называют ровно один вход.
        """
        if not parent_rev:
            return "", ""
        try:
            conn = self.graph.conn
            row = conn.execute(
                "SELECT state, config_hash, extractor_versions FROM rev WHERE rev_id = ?",
                (parent_rev,),
            ).fetchone()
            if row is None or str(row["state"] or "") != "ready":
                return "", ""
            if str(row["config_hash"] or "") != str(self.cfg.config_hash or ""):
                return "", ""
            previous_versions = util.loads(str(row["extractor_versions"] or "{}")) or {}
            if previous_versions != ctx.extractor_versions:
                return "", ""
            files = conn.execute(
                "SELECT path, sha256 FROM file WHERE rev_id = ?", (parent_rev,)
            ).fetchall()
            if not files:
                return "", ""
            expected = [(str(r["path"]), str(r["sha256"])) for r in files]
            actual = [(str(cf.path), str(cf.sha256)) for cf in scan.files]
            changed = inlets.changed_inlets(expected, actual)
        except Exception:  # noqa: BLE001 — сомнение в пользу обычного разбора
            return "", ""
        if changed == [inlets.INLET_DOCS]:
            return inlets.INLET_DOCS, str(parent_rev)
        if changed == [inlets.INLET_CODE]:
            return inlets.INLET_CODE, str(parent_rev)
        return "", ""

    def _code_reuse_source(
        self, parent_rev: str | None, scan: CorpusScan, ctx: StageContext
    ) -> str:
        """Ревизия-донор кода при правке ТОЛЬКО документов (обёртка, срез 4)."""
        kind, donor = self._reuse_source(parent_rev, scan, ctx)
        return donor if kind == inlets.INLET_DOCS else ""

    def _carried_resolve_counts(self, source_rev: str) -> tuple[int, int]:
        """Счётчики разрешения имён из покрытия донора: (resolved, ambiguous)."""
        try:
            rows = self.graph.conn.execute(
                "SELECT metric, value FROM coverage WHERE rev_id = ? AND metric IN"
                " ('edges_resolved_by_name', 'edges_name_ambiguous')",
                (source_rev,),
            ).fetchall()
        except Exception:  # noqa: BLE001 — нет покрытия — нули, не исключение
            return 0, 0
        found = {str(r["metric"]): int(float(r["value"] or 0)) for r in rows}
        return (found.get("edges_resolved_by_name", 0), found.get("edges_name_ambiguous", 0))

    def _carry_code_rows(self, rev_id: str, source_rev: str, code_paths: set[str],
                         inlet: str = inlets.INLET_CODE) -> dict:
        """Строки входа из ревизии-донора для новой ревизии (перенос одного входа).

        При `inlet="code"` (doc-only пересборка, срез 4) переносятся строки
        входа «код»: file/node/edge/text_chunk/web_route (узлы без пути —
        заглушки и общие — тоже) и чанки лексики как ChunkRec; `_build_lexvec`
        перепишет их в новую ревизию, а векторы возьмёт по chunk_id
        (`reuse_index`). При `inlet="docs"` (пересборка только кода, срез 5)
        тем же путём переносятся строки входа «документы»; документный слой
        (document/document_node/document_chunk и провенанс) переносит
        `_carry_docs_layer`.
        """
        conn = self.graph.conn
        out: dict = {
            "file_rows": [],
            "node_rows": [],
            "edge_rows": [],
            "text_rows": [],
            "route_rows": [],
            "chunks": [],
            "parse_status": {},
            "kind_counts": {},
            "edge_counts": {},
        }
        for r in conn.execute(
            "SELECT path, lang, lines, sha256, parse_status, parse_note, encoding"
            " FROM file WHERE rev_id = ?",
            (source_rev,),
        ):
            if str(r["path"]) not in code_paths:
                continue
            out["file_rows"].append(
                (
                    rev_id,
                    r["path"],
                    r["lang"],
                    r["lines"],
                    r["sha256"],
                    r["parse_status"],
                    r["parse_note"],
                    r["encoding"],
                )
            )
            status = str(r["parse_status"] or "")
            out["parse_status"][status] = out["parse_status"].get(status, 0) + 1
        for r in conn.execute(
            "SELECT node_id, kind, name, fqn, path, start_line, end_line,"
            " signature, props, layer FROM node WHERE rev_id = ?",
            (source_rev,),
        ):
            path = r["path"]
            if path is not None and str(path) not in code_paths:
                continue
            out["node_rows"].append(
                (
                    rev_id,
                    r["node_id"],
                    r["kind"],
                    r["name"],
                    r["fqn"],
                    path,
                    r["start_line"],
                    r["end_line"],
                    r["signature"],
                    r["props"],
                    r["layer"],
                )
            )
            kind = str(r["kind"] or "")
            out["kind_counts"][kind] = out["kind_counts"].get(kind, 0) + 1
        edge_columns = {str(r[1]) for r in conn.execute("PRAGMA table_info(edge)")}
        has_evidence = "evidence_kind" in edge_columns
        if has_evidence:
            edge_sql = (
                "SELECT edge_uid, src, dst, kind, provenance, evidence_path,"
                " evidence_line, confidence, sources, props, evidence_kind"
                " FROM edge WHERE rev_id = ?"
            )
        else:
            edge_sql = (
                "SELECT edge_uid, src, dst, kind, provenance, evidence_path,"
                " evidence_line, confidence, sources, props"
                " FROM edge WHERE rev_id = ?"
            )
        for r in conn.execute(edge_sql, (source_rev,)):
            path = r["evidence_path"]
            if path is not None and inlets.inlet_of(str(path)) != inlet:
                continue
            row = (
                rev_id,
                r["edge_uid"],
                r["src"],
                r["dst"],
                r["kind"],
                r["provenance"],
                path,
                r["evidence_line"],
                r["confidence"],
                r["sources"],
                r["props"],
            )
            if has_evidence:
                out["edge_rows"].append(row + (r["evidence_kind"],))
                continue
            out["edge_rows"].append(row)
            kind = str(r["kind"] or "")
            out["edge_counts"][kind] = out["edge_counts"].get(kind, 0) + 1
        for r in conn.execute(
            "SELECT chunk_id, owner_node_id, path, start_line, end_line, text_kind,"
            " raw FROM text_chunk WHERE rev_id = ?",
            (source_rev,),
        ):
            if str(r["path"]) not in code_paths:
                continue
            out["text_rows"].append(
                (
                    rev_id,
                    r["chunk_id"],
                    r["owner_node_id"],
                    r["path"],
                    r["start_line"],
                    r["end_line"],
                    r["text_kind"],
                    r["raw"],
                )
            )
        for r in conn.execute(
            "SELECT route_id, node_id, route, method, evidence_path, evidence_line,"
            " confidence FROM web_route WHERE rev_id = ?",
            (source_rev,),
        ):
            path = r["evidence_path"]
            if path is not None and inlets.inlet_of(str(path)) != inlet:
                continue
            out["route_rows"].append(
                (
                    rev_id,
                    r["route_id"],
                    r["node_id"],
                    r["route"],
                    r["method"],
                    path,
                    r["evidence_line"],
                    r["confidence"],
                )
            )
        out["chunks"] = self._carry_code_chunks(source_rev, code_paths)
        return out

    def _carry_code_chunks(self, source_rev: str, code_paths: set[str]) -> list[ChunkRec]:
        """Чанки кода из лексики донора как ChunkRec для `_build_lexvec`."""
        lv = self.lexvec.conn
        texts: dict[str, str] = {}
        for r in lv.execute(
            "SELECT chunk_id, text FROM chunk_text WHERE rev_id = ?", (source_rev,)
        ):
            texts[str(r["chunk_id"])] = str(r["text"])
        embed: dict[str, str] = {}
        for r in lv.execute("SELECT chunk_id, text FROM vec_embed_text"):
            embed[str(r["chunk_id"])] = str(r["text"])
        chunks: list[ChunkRec] = []
        for r in lv.execute(
            "SELECT chunk_id, source_kind, path, node_id, start_line, end_line,"
            " lang, tokens, importance FROM chunk_map WHERE rev_id = ?",
            (source_rev,),
        ):
            path = str(r["path"] or "")
            if path not in code_paths:
                continue
            chunk_id = str(r["chunk_id"])
            text = texts.get(chunk_id)
            if text is None:
                continue
            chunks.append(
                ChunkRec(
                    chunk_id=chunk_id,
                    source_kind=str(r["source_kind"] or "symbol"),
                    path=path,
                    node_id=r["node_id"],
                    start_line=int(r["start_line"] or 0),
                    end_line=int(r["end_line"] or 0),
                    lang=str(r["lang"] or ""),
                    text=text,
                    text_hash=util.sha256_text(text),
                    tokens=int(r["tokens"] or 0),
                    embed_text=embed.get(chunk_id, ""),
                    importance=r["importance"],
                )
            )
        return chunks

    def _carry_docs_layer(self, rev_id: str, source_rev: str) -> dict[str, int]:
        """Перенести документный слой донора (пересборка только кода, срез 5).

        Копирует строки ревизии-донора в новую ревизию для таблиц, которые
        целиком принадлежат входу «документы»: паспорта документов, узлы,
        чанки и провенанс документа (`document_version`, `fact_assertion`,
        `derivation_edge`). Копирование идёт SQL-запросом `INSERT ... SELECT`
        с подменой rev_id, поэтому строки не читаются в память процесса.
        Отсутствие таблицы (старая база) не отменяет перенос остальных.
        """
        conn = self.lexvec.conn
        out: dict[str, int] = {}
        tables = ("document", "document_node", "document_chunk",
                  "document_version", "fact_assertion", "derivation_edge")

        def _columns(name: str) -> list[str]:
            try:
                return [str(r[1]) for r in conn.execute(
                    f"PRAGMA table_info({name})")]  # nosec B608 — имя таблицы из списка
            except Exception:  # noqa: BLE001 — нет таблицы: переносим остальные
                return []

        for table in tables:
            cols = _columns(table)
            if "rev_id" not in cols:
                continue
            others = [c for c in cols if c != "rev_id"]
            if not others:
                continue
            collist = ", ".join(f'"{c}"' for c in cols)
            sel = ", ".join(f'"{c}"' for c in others)
            try:
                cur = conn.execute(
                    f'INSERT OR REPLACE INTO "{table}" ({collist})'
                    f' SELECT ?, {sel} FROM "{table}" WHERE rev_id = ?',  # nosec B608
                    (rev_id, source_rev),
                )
                out[table] = int(cur.rowcount or 0)
            except Exception:  # noqa: BLE001 — нет таблицы: переносим остальные
                out[table] = 0
        conn.commit()
        return out

    def _resolve_csharp_members(self, rev_id: str, check_budget=None) -> tuple[int, int]:
        """Привязать цели C#-семантики по ПОЛНОМУ имени (`Пространство.Тип.Член`).

        Зачем отдельный проход. Общий резолвер (`_resolve_external_names`)
        ищет цель по короткому имени и отбрасывает всё, у чего больше шести
        кандидатов: на CONBAT замер 30.11.2026 дал `stated=0` и 20 связей по
        0,4. Извлекатель C# (`extract/csharp_sem.py`) знает получателя и тип,
        поэтому оставляет адрес `@ext:cs:m:Тип.Член` — здесь он и находится
        однозначно, без гадания по имени.

        Почему это факт, а не вывод. Совпадение полного имени в C# означает
        ровно одно объявление в проекте (пространство имён + тип + член).
        Два объявления — это либо копии файлов, либо частичные классы, и
        тогда цель НЕ выбирается: ребро остаётся заглушкой, как и раньше.

        Наследование переименовывается в зависимости от цели: `extends` к
        интерфейсу становится `implements`. На уровне файла эти два случая
        неразличимы (в `base_list` синтаксис один), и угадывать по букве `I`
        в начале имени нельзя — есть классы `IO` и интерфейсы `Reader`.

        Возвращает `(привязано, неоднозначно)`.
        """
        CS = "@ext:cs:"
        rows = self.graph.conn.execute(
            "SELECT edge_uid, src, dst, kind, evidence_path, evidence_line, props, confidence"
            " FROM edge WHERE rev_id = ? AND dst LIKE ?",
            (rev_id, f"{CS}%"),
        ).fetchall()
        if not rows:
            return 0, 0

        # Карта полных имён и коротких имён типов — ОДИН проход по узлам
        # ревизии. Строим только то, что нужно: у корпуса без C# рёбер
        # проход не выполняется вовсе (ранний выход выше).
        by_qname: dict[str, list[tuple[str, str, str]]] = {}
        type_by_short: dict[str, list[tuple[str, str, str]]] = {}
        # Хвост полного имени → узлы: считается ОДИН раз. Без этой карты
        # поиск типа по короткому имени перебирал все qname на каждое ребро:
        # замер на CONBAT — 2 691 ребро × 11 540 полных имён, стадия не
        # уложилась в бюджет 120 с (было 1,3 с без слоя).
        tail_index: dict[str, list[tuple[str, str, str]]] = {}
        # (имя типа, имя члена) → узлы: нужно для вызова `Тип.Член` из чужого
        # файла, где не известно ни пространство имён, ни путь объявления.
        member_index: dict[tuple[str, str], list[tuple[str, str, str]]] = {}
        type_kinds = {"class", "interface", "struct", "enum"}
        # Путь → признак копии. Нужен для разрешения неоднозначности: на
        # корпусах с копиями одно и то же полное имя есть в трёх файлах, и
        # выбрать нельзя — но если среди них ровно один канон, выбор есть.
        copy_of: dict[str, str] = {}
        try:
            from . import canon as canon_mod

            notes = canon_mod.from_graph(
                self.graph.conn, rev_id, getattr(self.cfg, "canon", []) or []
            )
            copy_of = {path: note.canon for path, note in notes.items()}
        except Exception:  # noqa: BLE001 — карта копий необязательна
            copy_of = {}
        for node_id, kind, name, props, path in self.graph.conn.execute(
            "SELECT node_id, kind, name, props, path FROM node WHERE rev_id = ?"
            " AND kind NOT IN ('file','external')",
            (rev_id,),
        ):
            try:
                p = util.loads(props) if props else {}
            except Exception:  # noqa: BLE001 — битые свойства не повод падать
                p = {}
            qname = str(p.get("qname") or "")
            rel_path = str(path or "")
            if qname:
                by_qname.setdefault(qname, []).append((str(node_id), str(kind), rel_path))
                parts = qname.split(".")
                tail = parts[-1]
                tail_index.setdefault(tail, []).append((str(node_id), str(kind), rel_path))
                if len(parts) >= 2:
                    member_index.setdefault((parts[-2], parts[-1]), []).append(
                        (str(node_id), str(kind), rel_path)
                    )
            if str(kind) in type_kinds and name:
                type_by_short.setdefault(str(name), []).append((str(node_id), str(kind), rel_path))

        def _decide(
            cands: list[tuple[str, str, str]], kinds: tuple[str, ...] = (), prefer_path: str = ""
        ) -> tuple[str, str] | None:
            """Выбрать одного кандидата по трём правилам, в этом порядке.

            1. Объявление в ТОМ ЖЕ файле, что и ребро. Это не догадка: в
               одном файле тип с таким именем один (C# запрещает иначе), и
               ссылка `s:COM.AKTIB_PORT` из `Source.15/COM.cs` указывает
               именно на поле этого файла. Замер: без этого правила на
               корпусе CONBAT не разрешилось 30 081 ребро из 30 081 — в
               корпусе лежат пять версий одного `COM.cs`, и все они равноправны.
            2. Ровно один кандидат вообще.
            3. Ровно один НЕ-копия (карта `canon`): копии стенда не должны
               мешать выбрать канон для межфайловой ссылки.
            Если ни одно не дало одного — цель НЕ выбирается: частичные
            классы и одноимённые типы в разных пространствах равноправны.
            """
            if kinds:
                cands = [c for c in cands if c[1] in kinds] or cands
            if prefer_path:
                same = [c for c in cands if c[2] == prefer_path]
                if len({c[0] for c in same}) == 1:
                    return same[0][:2]
            uniq = {c[0] for c in cands}
            if len(uniq) == 1:
                return cands[0][:2]
            canon = [c for c in cands if c[2] and c[2] not in copy_of]
            uniq_canon = {c[0] for c in canon}
            if len(uniq_canon) == 1:
                return canon[0][:2]
            return None

        def _pick(
            qname: str, kinds: tuple[str, ...] = (), prefer_path: str = ""
        ) -> tuple[str, str] | None:
            return _decide(list(by_qname.get(qname) or []), kinds, prefer_path)

        def _pick_type(short: str, prefer_path: str = "") -> tuple[str, str] | None:
            hit = _decide(list(type_by_short.get(short) or []), (), prefer_path)
            if hit is not None:
                return hit
            # Тип мог быть объявлен с пространством имён: ищем по хвосту
            # полного имени, но только если такой хвост один.
            return _decide(
                [c for c in (tail_index.get(short) or []) if c[1] in type_kinds], (), prefer_path
            )

        resolved = 0
        ambiguous = 0
        new_rows: list[tuple] = []
        replaced: list[str] = []
        for row in rows:
            if check_budget is not None:
                check_budget("csharp_sem", resolved + ambiguous)
            dst = str(row["dst"])[len(CS) :]
            kind = str(row["kind"])
            prefer = str(row["evidence_path"] or "")
            hit = None
            if dst.startswith("t:"):
                q = dst[2:]
                hit = _pick(q, tuple(type_kinds), prefer) or _pick_type(q, prefer)
            elif dst.startswith("m:"):
                q = dst[2:]
                hit = _pick(q, (), prefer)
                if hit is None and "." in q:
                    owner, _, member = q.rpartition(".")
                    short = owner.rsplit(".", 1)[-1]
                    owner_hit = _pick(owner, (), prefer) or _pick_type(short, prefer)
                    if owner_hit is not None:
                        # Владелец найден — ищем член в его полном имени.
                        hit = _pick(f"{owner}.{member}", (), prefer)
                        if hit is None:
                            # Пространство имён владельца неизвестно (или
                            # записано иначе): ищем по паре «тип, член».
                            hit = _decide(member_index.get((short, member)) or [], (), prefer)
                            if hit is None:
                                hit = _pick(f"{short}.{member}", (), prefer)
            elif dst.startswith("s:"):
                hit = _pick(dst[2:], (), prefer)
            if hit is None:
                ambiguous += 1
                continue
            target_id, target_kind = hit
            out_kind = kind
            if kind == "extends" and target_kind == "interface":
                out_kind = "implements"
            try:
                base_props = util.loads(row["props"]) if row["props"] else {}
            except Exception:  # noqa: BLE001
                base_props = {}
            base_props["resolved_by"] = "csharp-qname"
            uid = util.stable_id(
                str(row["src"]), target_id, out_kind, row["evidence_path"], row["evidence_line"]
            )
            new_rows.append(
                (
                    rev_id,
                    uid,
                    str(row["src"]),
                    target_id,
                    out_kind,
                    "stated",
                    row["evidence_path"],
                    row["evidence_line"],
                    0.9,
                    util.dumps(["tree-sitter-csharp", "csharp-qname-resolver"]),
                    util.dumps(dict(base_props)),
                )
            )
            replaced.append(str(row["edge_uid"]))
            resolved += 1
            if len(new_rows) >= 4000:
                self.graph.add_edges(new_rows)
                new_rows = []

        if new_rows:
            self.graph.add_edges(new_rows)
        if replaced:
            for start in range(0, len(replaced), 500):
                part = replaced[start : start + 500]
                marks = ",".join("?" for _ in part)
                self.graph.conn.execute(
                    f"DELETE FROM edge WHERE rev_id = ? AND edge_uid IN ({marks})",
                    (rev_id, *part),
                )
        if new_rows or replaced:
            self.graph.commit()
        return resolved, ambiguous

    def _resolve_external_nodes(self, rev_id: str, check_budget=None) -> tuple[int, int]:
        """Разрешение вызовов в заглушки-УЗЛЫ `external` по уникальному имени.

        Дефект, из которого это выросло (замер 10.12.2026, rev-1823): уже
        существующий резолвер разбирает только СТРОКОВЫЕ заглушки
        `@ext:method:%` (PHP-путь). Языки, где вызов без вывода типов даёт
        УЗЕЛ `external` (Python и др.), не разрешались вовсе: 80 794 ребра
        в заглушки, а доказанных межфайловых `calls` — 6 на 1 100 файлов.

        Правило — только уникальное имя: символ с таким именем объявлен
        РОВНО в одном файле. Ничьи имена (359 на том же замере) остаются
        неразрешёнными: выбор одного из двух был бы догадкой.

        Ребро всегда `calls_heuristic` с `evidence_kind='derived'` и
        достоверностью 0.6 — как у строкового резолвера при единственном
        кандидате: имя уникально, но получатель выведен по имени, а не по типу.
        Порог `callers` по умолчанию 0.5, поэтому 0.4 связь бы скрыл.

        Исходное ребро в заглушку НЕ удаляется: оно и есть доказательство
        «цель не найдена».

        Возвращает (разрешено рёбер, неоднозначных имён).
        """
        conn = self.graph.conn
        candidates: dict[str, list[tuple[str, str]]] = {}
        paths: dict[str, str] = {}
        for node_id, name, path in conn.execute(
            "SELECT node_id, name, path FROM node WHERE rev_id = ?"
            " AND kind IN ('function','method','class','property')"
            " AND path IS NOT NULL AND path != '' AND name IS NOT NULL",
            (rev_id,),
        ):
            node_id, name, path = str(node_id), str(name), str(path)
            paths[node_id] = path
            candidates.setdefault(name, []).append((node_id, path))
        unique: dict[str, tuple[str, str]] = {}
        ambiguous_names = 0
        for name, group in candidates.items():
            ids = {node_id for node_id, _path in group}
            if len(ids) == 1:
                unique[name] = group[0]
            else:
                ambiguous_names += 1
        if not unique:
            return 0, ambiguous_names

        rows = conn.execute(
            "SELECT e.edge_uid, e.src, e.dst, e.evidence_path, e.evidence_line, e.props, n.name"
            " FROM edge e JOIN node n ON n.rev_id = e.rev_id AND n.node_id = e.dst"
            " WHERE e.rev_id = ? AND n.kind = 'external'"
            " AND e.kind IN ('calls','calls_heuristic') ORDER BY e.src, e.dst",
            (rev_id,),
        ).fetchall()
        resolved = 0
        unresolved = 0
        seen: set[str] = set()
        new_rows: list[tuple] = []
        for row in rows:
            name = str(row[6] or "")
            hit = unique.get(name)
            if hit is None:
                unresolved += 1
                continue
            target, target_path = hit
            src = str(row[1])
            if target == src or paths.get(src) == target_path:
                # Внутрифайловый вызов уже есть как доказанный или не является
                # межфайловой связью: второго ребра не создаём.
                continue
            uid = util.stable_id(src, target, "calls_heuristic", row[3], row[4], name)
            if uid in seen:
                continue
            seen.add(uid)
            try:
                props = util.loads(row[5]) if row[5] else {}
            except Exception:  # noqa: BLE001 — битые свойства не повод падать
                props = {}
            props = dict(props) if isinstance(props, dict) else {}
            props.update({"resolved_from": "external_node", "external_name": name})
            new_rows.append(
                (
                    rev_id,
                    uid,
                    src,
                    target,
                    "calls_heuristic",
                    "derived",
                    row[3],
                    row[4],
                    0.6,
                    util.dumps(["tree-sitter", "external-node-resolver"]),
                    util.dumps(props),
                )
            )
            resolved += 1
            if check_budget is not None and resolved % 2000 == 0:
                check_budget("resolve_stub_names", resolved)
            if len(new_rows) >= 5000:
                self.graph.add_edges(new_rows)
                new_rows = []
                self.graph.commit()
        if new_rows:
            self.graph.add_edges(new_rows)
            self.graph.commit()
        self._stub_unresolved = unresolved
        return resolved, ambiguous_names

    def _resolve_external_names(self, rev_id: str, check_budget=None) -> tuple[int, int]:
        """Разрешение внешних имён (архитектура §6.2 — «динамический вызов»).

        `$obj->get()` без вывода типов даёт ребро на `@ext:method:get`. Такие рёбра
        привязываются к реальным одноимённым символам, но ВСЕГДА как derived с пониженной
        достоверностью: точный получатель неизвестен. Если имя слишком распространено,
        ребро остаётся неразрешённым — иначе агент получит шум вместо связей.

        Возвращает (разрешено, отброшено как неоднозначное).
        """
        MAX_CANDIDATES = 6
        NOISY_THRESHOLD = 12

        method_rows = self.graph.conn.execute(
            "SELECT edge_uid, src, dst, kind, evidence_path, evidence_line, props FROM edge"
            " WHERE rev_id = ? AND dst LIKE '@ext:method:%'",
            (rev_id,),
        ).fetchall()
        resolved = 0
        ambiguous = 0
        new_rows: list[tuple] = []
        _groups_seen = 0
        _edges_seen = 0
        _names_seen = 0
        # Заглушки, которые будут ЗАМЕНЕНЫ разрешёнными рёбрами: иначе в графе останутся
        # и внешняя ссылка, и разрешённая связь одновременно — задвоение факта.
        replaced_uids: list[str] = []

        if method_rows:
            by_name: dict[str, list] = {}
            for r in method_rows:
                nm = str(r["dst"]).split("@ext:method:", 1)[1]
                by_name.setdefault(nm, []).append(r)

            for nm, group in by_name.items():
                # Счётчик имён растёт ДО решений: отброшенные как неоднозначные группы тоже
                # стоят времени (по запросу на имя), а раньше они проходили мимо счётчика,
                # и бюджет не соблюдался (замер: 326,7 с при пределе 60).
                _names_seen += 1
                if check_budget is not None and _names_seen % 200 == 0:
                    check_budget("resolve_names", _names_seen)
                cands = self.graph.conn.execute(
                    "SELECT node_id FROM node WHERE rev_id = ? AND name = ?"
                    " AND kind IN ('method','property') LIMIT ?",
                    (rev_id, nm, NOISY_THRESHOLD + 1),
                ).fetchall()
                if not cands or len(cands) > NOISY_THRESHOLD or len(cands) > MAX_CANDIDATES:
                    ambiguous += len(group)
                    continue
                _groups_seen += 1
                if check_budget is not None and _groups_seen % 500 == 0:
                    check_budget("resolve_names", _groups_seen)
                for er in group:
                    # Точка контроля ВНУТРИ группы: на живом корпусе групп может быть одна,
                    # и проверка на границе группы тогда не срабатывает вовсе (замер:
                    # 67 743 ребра в одной группе, 319,6 с при бюджете 60 с).
                    _edges_seen += 1
                    if check_budget is not None and _edges_seen % 2000 == 0:
                        check_budget("resolve_names", _edges_seen)
                    if len(new_rows) >= 5000:
                        # Пачка фиксируется сразу: цена измерена — +0,03 с на 65 600 рёбер
                        # против одной транзакции.
                        self.graph.add_edges(new_rows)
                        new_rows = []
                        self.graph.commit()
                        try:
                            self.graph.conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
                        except Exception:  # noqa: BLE001 — контрольная точка не обязательна
                            pass
                    for cand in cands:
                        uid = util.stable_id(
                            er["src"],
                            cand["node_id"],
                            "calls_heuristic",
                            er["evidence_path"],
                            er["evidence_line"],
                        )
                        # Свойства исходного ребра переносятся в новое.
                        try:
                            er_props = util.loads(er["props"]) if er["props"] else {}
                        except Exception:
                            er_props = {}
                        new_rows.append(
                            (
                                rev_id,
                                uid,
                                str(er["src"]),
                                str(cand["node_id"]),
                                "calls_heuristic",
                                "derived",
                                er["evidence_path"],
                                er["evidence_line"],
                                0.4 if len(cands) > 1 else 0.6,
                                util.dumps(["tree-sitter-php", "name-resolver"]),
                                util.dumps(dict(er_props)),
                            )
                        )
                        resolved += 1
                    replaced_uids.append(str(er["edge_uid"]))

        # Символьные внешние ссылки: SomeClass::method и имена классов — связывание по fqn.
        const_rows = self.graph.conn.execute(
            "SELECT edge_uid, src, dst, kind, evidence_path, evidence_line, props FROM edge"
            " WHERE rev_id = ? AND dst LIKE '@ext:%' AND dst NOT LIKE '@ext:method:%'",
            (rev_id,),
        ).fetchall()
        _const_seen = 0
        for cr in const_rows:
            # Точка контроля во втором цикле прохода: привязка `@ext`-ссылок ищет по
            # `fqn LIKE '%<target>'`, то есть перебирает узлы ревизии на КАЖДОЕ ребро.
            # Замер 23.11.2026: здесь проходило ~396 с из 435 при пределе 60 с.
            _const_seen += 1
            if check_budget is not None and _const_seen % 500 == 0:
                check_budget("resolve_names", _const_seen)
            target = str(cr["dst"])[5:]
            if target.startswith(("superglobal:", "dynamic_func", "include_dynamic", "php:")):
                continue
            # Цели C#-семантики (`cs:t:Тип`, `cs:m:Тип.Член`, `cs:s:Тип.Поле`)
            # разрешает ТОЛЬКО `_resolve_csharp_members`: у них есть полное
            # имя. Здесь они не разбираются по двум причинам: поиск по
            # `fqn LIKE '%хвост'` для 74 тыс. таких рёбер стоил больше бюджета
            # прогона целиком (замер 09.12.2026: стадия не уложилась в 120 с,
            # до слоя было 1,3 с), а привязка по короткому имени выдала бы
            # случайного тёзку за факт.
            if target.startswith("cs:"):
                continue
            # Составное имя вида "App\Core\Config" для вызова App\Core\Config::get:
            # ищем класс И метод одновременно, иначе связь будет выдуманной.
            cls_part = None
            if "::" not in target and not target.startswith("method:"):
                cls_part = target
            hit = None
            if cls_part is not None:
                # Ветка привязки ПО ИМЕНИ КЛАССА (этап 10). До этой правки здесь
                # стояло только вычисление `cls_part`, а поиск выполнялся лишь
                # при `cls_part is None` — то есть для имён БЕЗ "::" не
                # выполнялся НИКОГДА. Замер 30.10.2026 на rev-0925: `use
                # App\Pipeline\Engine` (2 ребра `imports`) не привязывался,
                # хотя класс с таким полным именем в ревизии ровно один.
                # Условие, обещанное докстрокой и не исполняемое, выглядит как
                # проверка — поэтому его отсутствие и не замечалось.
                #
                # Правило строгое, как у разрешения наследования: привязка
                # только при РОВНО ОДНОМ объявлении с этим полным именем.
                # Два объявления (например `App\Core\Config` в двух
                # фикстурах) — цель не выбрана, ребро остаётся внешним:
                # выбрать одно из двух значило бы выдумать связь.
                found = self.graph.conn.execute(
                    "SELECT node_id FROM node WHERE rev_id = ? AND fqn = ?"
                    " AND path IS NOT NULL ORDER BY path, node_id LIMIT 2",
                    (rev_id, cls_part),
                ).fetchall()
                if len(found) == 1:
                    hit = found[0]
            if cls_part is None:
                hit = self.graph.conn.execute(
                    "SELECT node_id FROM node WHERE rev_id = ? AND fqn = ? LIMIT 1",
                    (rev_id, target),
                ).fetchone()
                if hit is None:
                    hit = self.graph.conn.execute(
                        "SELECT node_id FROM node WHERE rev_id = ? AND fqn LIKE ?"
                        " ORDER BY LENGTH(fqn) LIMIT 1",
                        (rev_id, f"%{target}"),
                    ).fetchone()
                if hit is None:
                    hit = self.graph.conn.execute(
                        "SELECT node_id FROM node WHERE rev_id = ? AND fqn LIKE ?"
                        " ORDER BY LENGTH(fqn) LIMIT 1",
                        (rev_id, f"%{target}"),
                    ).fetchone()
            if hit is None:
                continue
            uid = util.stable_id(
                cr["src"], hit["node_id"], cr["kind"], cr["evidence_path"], cr["evidence_line"]
            )
            # Свойства ребра переносятся из прочитанной строки: без этого
            # признаки вроде вида доступа к таблице (U4) терялись бы при
            # переводе внешней ссылки в точную.
            try:
                base_props = util.loads(cr["props"]) if cr["props"] else {}
            except Exception:
                base_props = {}
            # Способ привязки записывается в свойства: имя совпало по полному
            # имени, но CPG в этом не участвовала (этап 8). Без признака такое
            # ребро не отличить от привязки по одному имени, и `evidence_kind`
            # пришлось бы угадывать по достоверности.
            base_props["resolved_by"] = "fqn-name"
            new_rows.append(
                (
                    rev_id,
                    uid,
                    str(cr["src"]),
                    str(hit["node_id"]),
                    str(cr["kind"]),
                    "stated",
                    cr["evidence_path"],
                    cr["evidence_line"],
                    1.0,
                    util.dumps(["tree-sitter-php", "fqn-resolver"]),
                    util.dumps(dict(base_props)),
                )
            )
            resolved += 1
            replaced_uids.append(str(cr["edge_uid"]))

        if new_rows:
            self.graph.add_edges(new_rows)
        if replaced_uids:
            unique = list(dict.fromkeys(replaced_uids))
            for start in range(0, len(unique), 500):
                part = unique[start : start + 500]
                marks = ",".join("?" for _ in part)
                self.graph.conn.execute(
                    f"DELETE FROM edge WHERE rev_id = ? AND edge_uid IN ({marks})",
                    (rev_id, *part),
                )
        if new_rows or replaced_uids:
            self.graph.commit()
        return resolved, ambiguous

    def _resolve_js_imports(self, rev_id: str, check_budget=None) -> tuple[int, int]:
        """Привязать вызовы JS/TS к определениям по строке импорта.

        Возвращает `(привязано, неоднозначно)`. Внешние пакеты (`react`,
        `@scope/pkg`) не привязываются никогда: их кода в корпусе нет.
        """
        from . import imports_js

        JS_EXT = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs", ".astro")
        files = {
            str(row[0])
            for row in self.graph.conn.execute("SELECT path FROM file WHERE rev_id = ?", (rev_id,))
        }
        js_files = {path for path in files if path.lower().endswith(JS_EXT)}
        if not js_files:
            return 0, 0

        # Определения: имя → [(node_id, path)] только по файлам JS/TS.
        by_name: dict[str, list[tuple[str, str]]] = {}
        for node_id, name, path in self.graph.conn.execute(
            "SELECT node_id, name, path FROM node WHERE rev_id = ?"
            " AND kind NOT IN ('file','external','namespace')"
            " AND name IS NOT NULL AND path IS NOT NULL",
            (rev_id,),
        ):
            if str(path).lower().endswith(JS_EXT):
                by_name.setdefault(str(name), []).append((str(node_id), str(path)))

        # Заглушки внешних вызовов: имя → [(edge_uid, src, dst)].
        stubs: dict[str, list[tuple[str, str, str, int | None]]] = {}
        for edge_uid, src, dst, name, line in self.graph.conn.execute(
            "SELECT e.edge_uid, e.src, e.dst, n.name, e.evidence_line FROM edge e"
            " JOIN node n ON n.rev_id = e.rev_id AND n.node_id = e.dst"
            " WHERE e.rev_id = ? AND e.kind IN ('calls', 'calls_heuristic')"
            " AND e.evidence_kind = 'external_call' AND n.kind = 'external'",
            (rev_id,),
        ):
            stubs.setdefault(str(name), []).append((str(edge_uid), str(src), str(dst), line))
        if not stubs:
            return 0, 0

        src_path = dict(
            self.graph.conn.execute(
                "SELECT node_id, path FROM node WHERE rev_id = ? AND path IS NOT NULL", (rev_id,)
            ).fetchall()
        )

        # Файловые узлы нужны для рёбер `imports`: `dead_code` считает входящие
        # связи по файлу, и без них подключённый файл выглядел неподключённым —
        # именно так живые модули попадали в приговор вместе с вызовами.
        file_nodes = {
            str(path): str(node_id)
            for node_id, path in self.graph.conn.execute(
                "SELECT node_id, path FROM node WHERE rev_id = ?"
                " AND kind = 'file' AND path IS NOT NULL",
                (rev_id,),
            )
        }

        bound = ambiguous = 0
        rows: list[tuple] = []
        drop: list[str] = []
        file_rows: list[tuple] = []
        _seen_files = 0
        for importer in sorted(js_files):
            _seen_files += 1
            if check_budget is not None and _seen_files % 100 == 0:
                check_budget("imports_js", _seen_files)
            try:
                source = (self.cfg.root / importer).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            imports = imports_js.parse_imports(source)
            if not imports:
                continue
            for record in imports:
                target = imports_js.resolve_module(importer, str(record.get("module") or ""), files)
                if target is None:
                    continue
                src_file = file_nodes.get(importer)
                dst_file = file_nodes.get(target)
                if src_file and dst_file:
                    file_rows.append(
                        (
                            rev_id,
                            util.stable_id(
                                src_file, dst_file, "imports", str(record.get("module"))
                            ),
                            src_file,
                            dst_file,
                            "imports",
                            "stated",
                            importer,
                            None,
                            1.0,
                            util.dumps(["imports_js"]),
                            util.dumps(
                                {"module": record.get("module"), "kind": record.get("kind")}
                            ),
                            "import",
                        )
                    )
                pairs = list(record.get("names") or [])
                if record.get("default"):
                    pairs.append(("default", str(record["default"])))
                for imported, local in pairs:
                    candidates = [
                        item for item in by_name.get(str(imported), []) if item[1] == target
                    ]
                    if len(candidates) != 1:
                        if len(candidates) > 1:
                            ambiguous += 1
                        continue
                    node_id, _path = candidates[0]
                    for edge_uid, src, _dst, line in stubs.get(str(local), []):
                        if src_path.get(src) != importer:
                            continue
                        uid = util.stable_id(src, node_id, "calls", importer, str(local))
                        rows.append(
                            (
                                rev_id,
                                uid,
                                src,
                                node_id,
                                "calls",
                                "derived",
                                importer,
                                line,
                                0.9,
                                util.dumps(["tree-sitter", "imports_js"]),
                                util.dumps({"resolver": "import", "module": record.get("module")}),
                                "import",
                            )
                        )
                        drop.append(edge_uid)
                        bound += 1
        if drop:
            self.graph.conn.executemany(
                "DELETE FROM edge WHERE rev_id = ? AND edge_uid = ?",
                [(rev_id, edge_uid) for edge_uid in drop],
            )
        if file_rows:
            self.graph.conn.executemany(
                "INSERT OR IGNORE INTO edge (rev_id, edge_uid, src, dst, kind,"
                " provenance, evidence_path, evidence_line, confidence, sources,"
                " props, evidence_kind) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                file_rows,
            )
        if rows:
            self.graph.conn.executemany(
                "INSERT OR IGNORE INTO edge (rev_id, edge_uid, src, dst, kind,"
                " provenance, evidence_path, evidence_line, confidence, sources,"
                " props, evidence_kind) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                rows,
            )
        self.graph.conn.commit()
        return bound, ambiguous

    def _resolve_inheritance_names(self, rev_id: str, check_budget=None) -> tuple[int, int]:
        """Разрешить рёбра наследования, ведущие на заглушки `@ext:…`.

        ЗАЧЕМ. Извлекатель наследования ставит ребро на заглушку
        (`@ext:<имя базового класса>`, см. `extract/php_ast.py`), потому что
        базовый класс может быть объявлен в другом файле или вообще вне корпуса.
        Замерено на revoap (PHP, rev-0034): все 29 рёбер `extends` указывали на
        заглушки, и **ни одно** не вело на настоящий узел класса. То есть факты
        о наследовании в графе были невидимы для операций: имя базы есть, цели нет.

        КАК разрешается. По последнему сегменту имени: в revoap классы записаны
        квалифицированно (`App\\Connectors\\AbstractConnector`), а извлекатель
        может дать и полное имя, и короткое (`AbstractConnector`). Сопоставление
        идёт по полю `name` узла класса, поэтому обе формы находят одну цель.

        ЗАЩИТА ОТ ШУМА — та же, что у разрешения вызовов, и по той же причине:
        имя базового класса короткое и распространённое (`Base`, `Handler`),
        поэтому при нескольких кандидатах ребро **остаётся неразрешённым**.
        Выдать один из кандидатов значило бы выдумать наследование — а по нему
        агент делает выводы о том, какие методы вообще существуют.

        Достоверность: `derived` и не выше 0.8. Связь наследования выведена из
        текста объявления, а не подтверждена разрешением типов: если класс с
        таким именем один, ошибка маловероятна, но это всё равно вывод.

        Возвращает (разрешено, отброшено как неоднозначное).
        """
        NOISY_THRESHOLD = 6

        rows = self.graph.conn.execute(
            "SELECT edge_uid, src, dst, kind, evidence_path, evidence_line, props FROM edge"
            " WHERE rev_id = ? AND kind IN ('extends', 'implements')"
            " AND dst LIKE '@ext:%'",
            (rev_id,),
        ).fetchall()
        if not rows:
            return 0, 0

        resolved = 0
        ambiguous = 0
        new_rows: list[tuple] = []
        replaced: list[str] = []

        for r in rows:
            # Доступ по ПОЗИЦИИ, а не по имени колонки: у обычного соединения
            # sqlite3 нет row_factory. Это уже четвёртый случай этой ошибки в
            # проекте (та же была в `load_graph` и в резолвере fqn), поэтому
            # правило одно: в новом коде строки читаются по индексу.
            raw = str(r[2])[5:]  # убрать @ext:   (колонка dst)
            edge_uid = str(r[0])
            src_id = str(r[1])
            kind = str(r[3])
            evidence_path = r[4]
            evidence_line = r[5]
            props_raw = r[6]
            # Имя класса — последний сегмент: `App\\Connectors\\Base` -> `Base`.
            short = raw.replace("\\", "/").rsplit("/", 1)[-1]
            short = short.rsplit("::", 1)[-1].strip()
            if not short:
                ambiguous += 1
                continue
            cands = self.graph.conn.execute(
                "SELECT node_id FROM node WHERE rev_id = ? AND name = ?"
                " AND kind IN ('class','interface','struct','enum') LIMIT ?",
                (rev_id, short, NOISY_THRESHOLD + 1),
            ).fetchall()
            if len(cands) != 1:
                # Ноль кандидатов — базовый класс вне корпуса, это нормально.
                # Больше одного — выбирать нельзя (см. докстроку).
                ambiguous += 1
                continue
            try:
                props = util.loads(props_raw) if props_raw else {}
            except Exception:
                props = {}
            props = dict(props)
            props["resolved_by"] = "inherit-name"
            uid = util.stable_id(
                src_id,
                str(cands[0][0]),
                kind,
                evidence_path,
                evidence_line,
            )
            new_rows.append(
                (
                    rev_id,
                    uid,
                    src_id,
                    str(cands[0][0]),
                    kind,
                    "derived",
                    evidence_path,
                    evidence_line,
                    0.8,
                    util.dumps(["tree-sitter-php", "inherit-resolver"]),
                    util.dumps(props),
                )
            )
            resolved += 1
            replaced.append(edge_uid)

        if new_rows:
            self.graph.add_edges(new_rows)
        if replaced:
            unique = list(dict.fromkeys(replaced))
            for start in range(0, len(unique), 500):
                part = unique[start : start + 500]
                marks = ",".join("?" for _ in part)
                self.graph.conn.execute(
                    f"DELETE FROM edge WHERE rev_id = ? AND edge_uid IN ({marks})",
                    (rev_id, *part),
                )
        if new_rows or replaced:
            self.graph.commit()
        return resolved, ambiguous

    def _collect_databases(self, rev_id: str) -> dict:
        """Собрать структуру живых баз в индекс, если сбор включён.

        Условие «сбор включён» обязательно: у большинства корпусов своей базы нет,
        и попытка подключиться к СУБД на каждой индексации была бы и медленной, и
        бессмысленной. Отсутствие базы — нормальное состояние, а не ошибка прогона.
        """
        # Флаг корпуса спрашивается ПЕРВЫМ: до 22.11.2026 он читался в конфиг и
        # не использовался нигде, поэтому `db: enabled: false` не выключал ничего,
        # а сбор решался глобальным хранилищем доступа. Замер: на корпусе с
        # выключенным флагом операция отдавала живую схему, а индексация
        # сообщала «таблиц 0» — два разных ответа на один вопрос.
        if not getattr(self.cfg.db, "enabled", False):
            return {
                "collected": False,
                "reason": "структура баз выключена в конфиге корпуса (db.enabled: false)",
            }
        try:
            from . import db_access as access_mod

            access = access_mod.DbAccessStore().load()
        except Exception as exc:
            return {"collected": False, "reason": f"{type(exc).__name__}: {exc}"}
        if not access.enabled:
            return {"collected": False, "reason": "сбор баз выключен в настройках"}

        try:
            from . import db_collect as collect_mod
            from . import settings as settings_mod

            try:
                declared = settings_mod.SettingsStore().load()
            except Exception:  # noqa: BLE001 — недоступные настройки не ломают сбор
                declared = dict(settings_mod.DEFAULTS)
            want_samples = want_db_samples(self.mode, declared)
            collected = collect_mod.collect(access, with_samples=want_samples)
            if not want_samples:
                self.report.notes.append(
                    "снимки строк баз не собирались: быстрая переиндексация "
                    "(настройка db_samples_in_fast=false, экономия ~7,5 с). "
                    "Структура собрана; снимок обновит полный пересбор"
                )
            if collected.get("result") is None:
                return {"collected": False, "reason": collected.get("reason") or "сбор не выполнен"}
            from . import db_writer as writer_mod

            stats = writer_mod.write_introspection(
                self.graph,
                rev_id,
                collected["result"],
                collected.get("samples") or {},
                control=self.control.conn,
            )
            lex = writer_mod.write_lexvec(
                self.lexvec,
                self.embedder,
                rev_id,
                collected["result"],
                collected.get("samples") or {},
            )
            # Отпечаток структуры записывает сама запись структуры
            # (db_writer.write_introspection): ключ живёт в control.sqlite,
            # и путь не должен помнить о нём отдельно.
            return {
                "collected": True,
                "graph": stats,
                "lexvec": lex,
                "fingerprint": collected["fingerprint"],
            }
        except Exception as exc:
            # Сбой слоя баз не должен отменять индексацию кода.
            return {"collected": False, "reason": f"{type(exc).__name__}: {exc}"}

    def _build_lexvec(self, rev_id: str, chunks: list[ChunkRec], with_vectors: bool) -> dict:
        """Лексика всегда; вектор — если доступны модель и расширение vec0."""
        note: str | None = None
        vectors: dict[str, list[float]] = {}
        reused = 0
        created = 0
        present: set[str] = set()
        copies: dict[str, str] = {}
        # embedding-backend-parity: отпечаток бэкенда, которым собраны НОВЫЕ
        # векторы этой ревизии (пусто — не считались/не создавались).
        vector_backend = ""

        if with_vectors and chunks and self.lexvec.vec_ok:
            # Модель эмбеддингов может отсутствовать в кэше: тогда начинается
            # загрузка (~240 МБ). Молчать нельзя — замер 01.11.2026: на чистой
            # установке `ensure` висел так 10+ минут без вывода, и это не
            # отличить от зависания.
            try:
                if not self.embedder.cached():
                    self.report.notes.append(
                        "векторы: модели нет в кэше, начинается загрузка "
                        f"({self.embedder.model_name}, ориентир ~240 МБ). Если сети "
                        "до HuggingFace нет — прервите и запустите с --no-vectors: "
                        "лексический поиск работает без модели"
                    )
            except Exception:  # noqa: BLE001 — проверка кэша не должна ломать прогон
                pass
            model = self.embedder.model_name
            gguf_manifest = getattr(self.embedder, "gguf_manifest", None)
            if gguf_manifest:
                try:
                    from . import ggufmanifest as _ggufmanifest

                    _ggufmanifest.save_meta(self.control.conn, gguf_manifest)
                except Exception as exc:  # noqa: BLE001 — запись манифеста не предмет прогона
                    self.report.notes.append(
                        f"манифест GGUF не записан в control.sqlite: {type(exc).__name__}: {exc}"
                    )
            # Что уже посчитано — двумя сканами, а не соединением с vec0:
            # замер 31.10.2026 на этом корпусе дал 16,98 с на соединении
            # (SCAN vec_chunk на каждую строку vec_meta) против 0,17 с здесь.
            hash_to_chunk, present = self.lexvec.reuse_index(model)
            # Ключ переиспользования и ключ кодирования — ОДИН и тот же текст:
            # `semkey.embedding_key`. Иначе неизменённый чанк не узнал бы свой
            # вектор (хэш считается от другого текста) и кодировался бы заново
            # на каждом прогоне.
            hashes = [util.sha256_text(semkey.embedding_key(c)) for c in chunks]
            reused = len({h for h in hashes if h in hash_to_chunk})
            # Вектор ПЕРЕНОСИТСЯ, когда текст тот же, а идентификатор чанка
            # сменился (правка выше по файлу сдвинула строки): в vec0 вектор уже
            # лежит под другим chunk_id. Перенос идёт запросом INSERT…SELECT
            # (замер: vec0 его поддерживает — 5 строк из 5), то есть без чтения
            # вектор-блобов в Python.
            for c in chunks:
                source = hash_to_chunk.get(util.sha256_text(semkey.embedding_key(c)))
                if source and c.chunk_id not in present:
                    copies.setdefault(c.chunk_id, source)
            missing = [
                c for c in chunks if util.sha256_text(semkey.embedding_key(c)) not in hash_to_chunk
            ]
            uniq: dict[str, str] = {}
            for c in missing:
                uniq.setdefault(
                    util.sha256_text(semkey.embedding_key(c)),
                    truncate_for_embedding(semkey.embedding_key(c)),
                )
            if uniq:
                # Доступность модели проверяется только когда есть что кодировать:
                # status() загружает ONNX (замер 0,95 с), и раньше эта плата
                # взималась на каждом прогоне, даже когда все векторы
                # переиспользовались и кодировать было нечего.
                status = self.embedder.status()
                if not status.available:
                    note = status.reason
                else:
                    # embedding-backend-parity: обязательная проверка паритета
                    # при старте индексации — не считать новые векторы другим
                    # бэкендом, чем уже лежат в индексе, без подтверждения.
                    from . import compute as _compute_mod

                    prev_rev = ""
                    try:
                        row = self.lexvec.conn.execute(
                            "SELECT rev_id FROM vec_meta WHERE rev_id <> ?"
                            " ORDER BY rev_id DESC LIMIT 1", (rev_id,)).fetchone()
                        prev_rev = str(row[0]) if row else ""
                    except Exception:  # noqa: BLE001 — старой таблицы нет
                        prev_rev = ""
                    prev_fps = [b for b in (self.lexvec.vec_backends(prev_rev)
                                            if prev_rev else {}) if b]
                    fp_fn = getattr(self.embedder, "backend_fingerprint", None)
                    current_fp = fp_fn() if callable(fp_fn) else ""
                    allowed, why = _compute_mod.parity_allows(
                        current_fp, prev_fps,
                        _compute_mod.parity_records(
                            self.control.conn, self.embedder.model_name))
                    if not allowed:
                        note = (why.replace("вектор не применён: ", "")
                                + " — новые векторы не создавались")
                    else:
                        keys = list(uniq.keys())
                        try:
                            new_vecs = self.embedder.embed([uniq[k] for k in keys])
                            for k, v in zip(keys, new_vecs, strict=False):
                                vectors[k] = v
                            created = len(new_vecs)
                            vector_backend = (fp_fn() if callable(fp_fn)
                                              else "")
                        except EmbeddingUnavailable as exc:
                            note = str(exc)
        elif with_vectors and not self.lexvec.vec_ok:
            # Причина называется как есть. Раньше здесь всегда стояло «sqlite-vec
            # не загрузился», и это было НЕВЕРНО, когда отказывала запись в vec0:
            # расширение загружено, а падает вставка (замер 16.10.2026).
            note = f"векторный слой недоступен: {self.lexvec.vec_unavailable_reason()}"

        self.lexvec.add_chunks(rev_id, chunks, vectors, present=present,
                               copies=copies, backend=vector_backend,
                               model=self.embedder.model_name)
        # Выученные пары терминов: описание ↔ слова имени. Считаются по тем же
        # чанкам, что только что записаны, и живут в индексе корпуса. Сбой
        # учёбы не отменяет поиск — причина называется в отчёте.
        learned = 0
        try:
            from . import termlearn

            pairs = termlearn.learn(chunks)
            learned = self.lexvec.add_terms(rev_id, pairs)
            if getattr(self.lexvec, "term_error", ""):
                self.report.notes.append(
                    "выученные пары терминов не записаны: " + self.lexvec.term_error
                )
        except Exception as exc:  # noqa: BLE001 — учёба необязательна
            self.report.notes.append(
                f"выученные пары терминов не собраны: {type(exc).__name__}: {exc}"
            )
        # Отказ записи мог случиться ВНУТРИ add_chunks (там сбрасывается vec_ok) —
        # заметка обязана сказать об этом в ЭТОМ же прогоне, а не в следующем:
        # ветка выше решает про vec_ok, каким он был ДО записи.
        if note is None and getattr(self.lexvec, "vec_error", ""):
            note = f"векторный слой отключён: {self.lexvec.vec_error}"
        return {
            "note": note,
            "reused": reused,
            "created": created,
            "copied": int(getattr(self.lexvec, "vectors_copied", 0) or 0),
            "terms": learned,
        }

    def _build_cpg_via_server(self, runner, rev_id: str) -> dict | None:
        """Построить граф свойств кода через сервер Joern.

        Возвращает результат стадии или None, если серверный путь неприменим:
        тогда вызывающий код работает прежним способом, и поведение не меняется.

        Почему это быстрее. Индексация делает ДВА отдельных запуска Joern,
        и каждый платит 5,53 с за загрузку классов. Сервер строит граф в памяти
        и отдаёт данные запросами: замерено на корпусе z.batteryservice.ru —
        importCode 7,42 с и запрос вызовов 4,13 с. Данные те же: 32 619 записей
        с полями srcMethod, callee, line и другими.

        ВАЖНО: разбор и слияние вызовов идут тем же кодом, что и для экспорта
        (parse_calls_export + merge_calls). Иначе результаты двух путей могли бы
        разойтись, и это было бы незаметно.
        """
        from . import cpg as cpg_mod

        # ДЛЯ PYTHON СЕРВЕРНЫЙ ПУТЬ НЕПРИМЕНИМ — проверка ДО запуска.
        # Замер 06.11.2026 на этой установке (Windows, Joern 4.0.99):
        # `importCode` для Python отвечает
        # `CPG generator does not exist at …py2cpg.sh` — в дереве Joern есть
        # только `.bat`-обёртка; `importCpg` падает NPE в
        # `XTypeRecoveryPassGenerator` (это замер и примечание _calls_from_file).
        # Раньше отказ обнаруживался только после двух проходов сервера,
        # и в отчёте стояло размытое «сервер вернул пустой список вызовов».
        language = getattr(runner, "corpus_language", lambda: None)()
        if language == "PYTHON":
            self.report.notes.append(
                "серверный путь для Python недоступен (нет генератора py2cpg.sh, "
                "importCpg падает в XTypeRecoveryPassGenerator): работаем обычным"
            )
            return None
        if language == "CSHARP":
            # C# идёт своим скриптом csharpsrc2cpg (проверено 24.12.2026 на
            # пробном корпусе): серверный importCode для него не заявлен,
            # а обычный путь отдаёт те же вызовы с owner_file.
            self.report.notes.append(
                "серверный путь для C# не применяется: csharpsrc2cpg запускается отдельным скриптом"
            )
            return None

        started = time.perf_counter()
        build = runner.build_via_server(rev_id)
        if not build.ok:
            self.report.notes.append(f"серверный путь недоступен, работаем обычным: {build.note}")
            return None

        ok_calls, raw_rows, calls_note = runner.calls_via_server(rev_id)
        if not ok_calls:
            self.report.notes.append(
                f"серверный путь не дал вызовов ({calls_note}), работаем обычным"
            )
            return None

        # Записи приводятся к тому же виду, что даёт чтение CSV-экспорта:
        # дальше работает один и тот же разбор вызовов.
        raw_calls = [
            {
                "owner_method": str(r.get("srcMethod") or ""),
                "owner_file": str(r.get("srcFile") or ""),
                "callee": str(r.get("callee") or ""),
                "calleeName": str(r.get("calleeName") or ""),
                "line": int(r.get("line") or -1),
                "dispatchType": str(r.get("dispatchType") or ""),
                "code": str(r.get("code") or ""),
            }
            for r in raw_rows
        ]
        if not raw_calls:
            self.report.notes.append("сервер вернул пустой список вызовов")
            return None

        calls = cpg_mod.parse_calls_export(raw_calls)
        # Слияние связей — самая длинная часть стадии после ответа сервера:
        # на этом корпусе результат — 123 МБ, и разбор с разрешением имён идёт
        # минутами. Вехи пишутся в прогресс, чтобы стадия не молчала.
        resolve = self._make_fqn_resolver(rev_id)
        stats = cpg_mod.merge_calls(
            self.cfg,
            rev_id,
            calls,
            resolve,
            progress=lambda done, total: self._progress(
                "cpg", 0, 0, note=f"слияние связей: {done} из {total} вызовов"
            ),
        )
        seconds = time.perf_counter() - started

        self.report.notes.append(
            f"граф свойств кода получен через сервер Joern: "
            f"построение и запрос заняли {seconds:.2f} с вместо двух запусков "
            f"joern-parse и joern-export (около 11 с только на загрузку классов)"
        )
        return {
            "ok": True,
            "capability": "full",
            "note": (
                f"CPG (через сервер): вызовов после фильтрации {len(calls)} "
                f"из {len(raw_calls)}, подтверждено в графе {stats['added']} "
                f"{_cpg_how_note(stats)}, "
                f"встроенных PHP {stats.get('builtin_skipped', 0)}, "
                f"не разрешено {stats['unresolved']}, уже было {stats['duplicate']}"
            ),
            "calls_added": stats["added"],
            "calls_total": len(calls),
            "calls_raw": len(raw_calls),
            "calls_unresolved": stats["unresolved"],
            "calls_builtin": stats.get("builtin_skipped", 0),
            "unresolved_samples": stats.get("unresolved_samples", []),
            "seconds": seconds,
            "via_server": True,
        }

    def _write_coverage(
        self,
        rev_id: str,
        scan: CorpusScan,
        built: dict,
        resolved_cnt: int,
        ambiguous_cnt: int,
        lex: dict,
        cpg_info: dict | None = None,
    ) -> None:
        ps = built["parse_status"]
        # Этап 10: числа целостности ссылок снимаются ИЗ ХРАНИЛИЩА, а не из
        # отчёта прогона. Отчёт мог быть изменён стадиями, которые добавляют
        # рёбра, а покрытие обязано совпадать с тем, что реально лежит в
        # таблице: иначе `index_status` и `check_corpus_revision` разойдутся.
        from . import references as references_mod

        refs = references_mod.audit(self.graph.conn, rev_id)
        # Числа по схлопыванию дублей попадают в покрытие только тогда, когда
        # оно было включено. Если включено — показываются явно, потому что
        # иначе разница между «нашлось на диске» и «попало в индекс»
        # выглядит как потеря файлов.
        dup = scan.duplicates or {}
        # Происхождение рёбер из ТАБЛИЦЫ: тот же источник, что edge_kinds и
        # rev_history.edges (revision-counters-single-source).
        try:
            _prov_counts = {
                str(r[0]): int(r[1])
                for r in self.graph.conn.execute(
                    "SELECT provenance, COUNT(*) AS n FROM edge WHERE rev_id = ?"
                    " GROUP BY provenance",
                    (rev_id,),
                ).fetchall()
            }
        except Exception:  # noqa: BLE001 — без таблицы останутся нули, не выдумка
            _prov_counts = {}
        # Векторный слой считается по фактически записанным векторам, а не по
        # «причина note пуста»: при index.light_profile / --no-vectors векторов
        # 0, и старая формула ставила vector_layer=1 молча.
        _vec_used = int((lex or {}).get("created", 0) or 0) + int((lex or {}).get("reused", 0) or 0)
        cov = [
            ("files_total", float(len(scan.files)), None),
            (
                "files_found",
                float(scan.files_found or len(scan.files)),
                "найдено на диске до схлопывания дублей" if dup else None,
            ),
            ("files_ok", float(ps.get("ok", 0)), None),
            ("files_partial", float(ps.get("partial", 0)), None),
            ("files_failed", float(ps.get("failed", 0)), None),
            ("files_skipped", float(ps.get("skipped", 0)), None),
            (
                "dup_dropped",
                float(dup.get("dropped_files", 0)),
                "байт-идентичные копии: не индексируются, но остаются на диске" if dup else None,
            ),
            (
                "dup_groups",
                float(dup.get("duplicate_groups", 0)),
                f"правило выбора: {dup.get('keep_by')}" if dup else None,
            ),
            (
                "dup_bytes",
                float(dup.get("dropped_bytes", 0)),
                "объём отброшенных копий" if dup else None,
            ),
            (
                "dup_lines",
                float(dup.get("dropped_lines", 0)),
                "строк отброшенных копий" if dup else None,
            ),
            # Этап 10: ребро в никуда — дефект, а не «внешняя ссылка». Ноль
            # пишется явно: «проверено, рёбер в никуда нет» и «проверки не
            # было» (ревизии до этапа 10) — разные состояния.
            (
                "refs_dangling_edges",
                float(refs["dangling_edges"]),
                "рёбер, ведущих в отсутствующий узел (0 — проверено, дефекта нет)",
            ),
            (
                "refs_stub_nodes",
                float(
                    self.graph.conn.execute(
                        "SELECT COUNT(*) FROM node WHERE rev_id = ? AND kind = 'external'"
                        " AND node_id LIKE '@%'",
                        (rev_id,),
                    ).fetchone()[0]
                    or 0
                ),
                "узлы-заглушки для внешних адресов: определения в корпусе нет",
            ),
            # revision-counters-single-source (24.12.2026): числа покрытия
            # берутся ИЗ ТАБЛИЦ (тот же источник, что rev_history и
            # edge_kinds), а не из длины списков строк прогона: строки
            # схлопываются по ключу, и стадии после загрузки добавляют рёбра.
            # Замер A/B: snapshot rev-0005 имел edges_stated+derived=14947
            # против edge_kinds.total=14802.
            (
                "symbols",
                float(self.graph.count_nodes(rev_id)),
                "уникальные строки таблицы node; источник = rev_history.nodes",
            ),
            (
                "edges",
                float(self.graph.count_edges(rev_id)),
                "строки таблицы edge; источник = rev_history.edges",
            ),
            (
                "edges_stated",
                float(_prov_counts.get("stated", 0)),
                "таблица edge (provenance='stated'); источник = edge_kinds",
            ),
            (
                "edges_derived",
                float(_prov_counts.get("derived", 0)),
                "таблица edge (provenance='derived'); источник = edge_kinds",
            ),
            ("edges_resolved_by_name", float(resolved_cnt), None),
            ("edges_name_ambiguous", float(ambiguous_cnt), None),
            ("chunks", float(len(built["chunks"])), None),
            ("texts", float(len(built["text_rows"])), None),
            ("corpus_bytes", float(scan.total_bytes), None),
            ("corpus_lines", float(scan.total_lines), None),
            ("secrets_skipped", float(scan.skipped_secrets), "исключены из индекса (НФТ-3)"),
            (
                "vector_layer",
                1.0 if _vec_used > 0 else 0.0,
                (lex or {}).get("note")
                or (
                    None
                    if _vec_used > 0
                    else "векторы не строились (лёгкий профиль / --no-vectors): поиск по лексике"
                ),
            ),
            (
                "cpg_used",
                1.0 if (cpg_info or {}).get("ok") else 0.0,
                (cpg_info or {}).get("note"),
            ),
            ("cpg_calls_added", float((cpg_info or {}).get("calls_added", 0)), None),
            # Понижение покрытия — отдельной метрикой, а не только текстом в notes.
            # Измерено на rev-0069/rev-0070: сводки ревизий совпадали полностью
            # (capability=full, joern_used=1, одинаковые счётчики и config_hash),
            # и потерю 1203 рёбер можно было заметить только сравнением строк
            # coverage двух ревизий вручную. Две записи, потому что проверять
            # по индексу удобно числом, а человеку нужен текст: значение метрики
            # отвечает «было ли понижение», note — «что именно пропало и откуда
            # взяты связи». Ноль пишется явно: «проверено, понижения нет» и
            # «проверки не было» (старые ревизии) — разные состояния.
            (
                "cpg_downgrade",
                1.0 if (cpg_info or {}).get("downgraded") else 0.0,
                (cpg_info or {}).get("downgrade_note"),
            ),
            (
                "cpg_downgrade_note",
                1.0 if (cpg_info or {}).get("downgraded") else 0.0,
                (cpg_info or {}).get("downgrade_note"),
            ),
            # capability-degraded-reason: причина и инициатор отключения CPG
            # видны в покрытии и в index_status, а не только в отчёте прогона.
            (
                "cpg_disabled",
                1.0 if (cpg_info or {}).get("disabled_reason") else 0.0,
                (cpg_info or {}).get("disabled_reason") or None,
            ),
            (
                "cpg_initiator",
                1.0 if (cpg_info or {}).get("initiator") else 0.0,
                (cpg_info or {}).get("initiator") or None,
            ),
        ]
        for lang, info in scan.by_lang.items():
            cov.append((f"lines_{lang}", float(info["lines"]), None))
        for metric, value, note in cov:
            self.graph.set_coverage(rev_id, metric, value, note)
        self.graph.commit()

    # ------------------------------------------------------------------
    # Слой CPG
    # ------------------------------------------------------------------

    def _make_fqn_resolver(self, rev_id: str):
        """Сопоставление имён Joern нашим узлам.

        Почему не по одному имени: в PHP без фреймворка один и тот же короткий метод
        (`get`, `run`) есть у десятков классов, и привязка по имени дала бы выдуманные
        связи. Поэтому: точное полное имя → совпадение имени метода и файла → отказ.
        """
        from .joern_export import normalize_joern_path

        cache: dict[tuple[str, str | None], tuple[str | None, float, str]] = {}
        # Полные имена C#-семантики (`Пространство.Тип.Член`) лежат в props.qname,
        # а наш fqn — `путь:имя`; индекс qname строится лениво и только когда
        # до него дошло (корпуса без C# его не строят вовсе).
        qname_index: dict[str, list[str]] | None = None

        def _qname_ids(qname: str) -> list[str]:
            nonlocal qname_index
            if qname_index is None:
                qname_index = {}
                try:
                    for node_id, props in self.graph.conn.execute(
                        "SELECT node_id, props FROM node WHERE rev_id = ? AND props LIKE '%qname%'",
                        (rev_id,),
                    ).fetchall():
                        try:
                            p = util.loads(props) if props else {}
                        except Exception:  # noqa: BLE001 — битые свойства не повод падать
                            p = {}
                        qn = str((p or {}).get("qname") or "")
                        if qn:
                            qname_index.setdefault(qn, []).append(str(node_id))
                except Exception:  # noqa: BLE001 — без индекса остаются прежние пути
                    qname_index = {}
            return qname_index.get(qname, [])

        def resolve(fqn: str, path: str | None, mode: str = "src") -> tuple[str | None, float, str]:
            key = (fqn, path)
            if key in cache:
                return cache[key]

            norm = str(fqn).lstrip("\\").strip()
            if not norm:
                cache[key] = (None, 0.0, "unresolved")
                return cache[key]

            for candidate in (norm, norm.split("<module>.")[-1]):
                # Кандидат обязан быть РОВНО ОДИН. Раньше здесь стояло
                # `LIMIT 1` без проверки единственности, и при двух узлах с
                # одинаковым fqn (вложенные функции с одним именем в одном
                # файле — на живом корпусе таких fqn 8, например
                # `src/ragraf/vault_ops.py:run` встречается 8 раз) выбор
                # зависел от порядка строк в таблице. Замер 06.11.2026:
                # два прогона на неизменённом дереве дали 92 294 и 92 297
                # рёбер, разница целиком в `calls_heuristic`; число
                # не воспроизводилось, и гейт публикации справедливо ругался.
                found = self.graph.conn.execute(
                    "SELECT node_id FROM node WHERE rev_id = ? AND fqn = ?"
                    " ORDER BY node_id LIMIT 2",
                    (rev_id, candidate),
                ).fetchall()
                if len(found) == 1:
                    # Доступ по ПОЗИЦИИ, а не по имени колонки: у обычного
                    # соединения sqlite3 нет row_factory, и обращение по имени
                    # падало бы с TypeError. Проверка поймала это на соединении
                    # без row_factory до того, как дефект дошёл до чужого кода.
                    cache[key] = (str(found[0][0]), 1.0, "fullname")
                    return cache[key]
                if len(found) > 1:
                    # Два узла с одним fqn — не доказательство, а выбор из
                    # нескольких. По правилу этого же резолвера такой кандидат
                    # не выбирается; ниже есть попытка по паре (файл, имя),
                    # и она тоже требует единственности.
                    break

            # Попытка 1а (C#-семантика, 24.12.2026): полное имя вида
            # `Пространство.Тип.Член` совпадает с props.qname узла — это
            # доказательство (одно объявление), и резолвится и цель без файла.
            if "." in norm and "::" not in norm and "<" not in norm:
                qname_hits = _qname_ids(norm)
                if len(qname_hits) == 1:
                    cache[key] = (qname_hits[0], 1.0, "fullname_qname")
                    return cache[key]

            # Попытка 1б (этап 10): полное имя Joern, приведённое к НАШЕЙ форме.
            #
            # Joern для Python отдаёт `<module>.Class.method`, а наш fqn метода —
            # `путь:метод` (класс в fqn не входит; измерено: в
            # `src/ragraf/indexer.py` класс `Indexer`, а fqn его метода —
            # `src/ragraf/indexer.py:run`). Поэтому «полное имя» сравнивалось с
            # нашей формой буквально и не совпадало НИ РАЗУ (by_fullname=0 на
            # 45 234 записях). Здесь имя приводится к нашей форме: путь владельца
            # плюс последний сегмент.
            #
            # Это НЕ то же самое, что поиск по паре (файл, имя): совпадение
            # требуется по ВСЕМУ fqn, поэтому результат детерминирован и не
            # зависит от числа одноимённых методов в корпусе. Кандидат обязан
            # быть ровно один — иначе цель не выбрана (переопределённый метод
            # в двух классах одного файла даёт два узла с одним fqn).
            path_only = normalize_joern_path(path) if path else None
            if path_only:
                # Сегменты берутся из `norm`, а не из `short`: `short`
                # вычисляется ниже, и обращение к нему здесь падало
                # (`UnboundLocalError`) — поймано первым же прогоном.
                norm_meth = norm.rpartition("::")[2]
                if "." in norm_meth:
                    norm_meth = norm_meth.rsplit(".", 1)[-1]
                if norm_meth:
                    found_norm = self.graph.conn.execute(
                        "SELECT node_id FROM node WHERE rev_id = ? AND fqn = ?"
                        " ORDER BY node_id LIMIT 2",
                        (rev_id, f"{path_only}:{norm_meth}"),
                    ).fetchall()
                    if len(found_norm) == 1:
                        cache[key] = (str(found_norm[0][0]), 1.0, "fullname_norm")
                        return cache[key]

            short = norm.split("<module>.")[-1]
            # Короткое имя — ПОСЛЕДНИЙ сегмент после разделителя `::` или точки.
            #
            # ИЗМЕРЕННЫЙ ДЕФЕКТ (две ошибки подряд в этом месте). Сначала здесь
            # стояло `rpartition(".")`, и для `<module>.Telemetry.summary`
            # получалось `Tel` — владелец не разрешался ни разу из 10 434 записей.
            # Затем `rsplit(".")` оказался недостижим: `rpartition("::")` для
            # формы без `::` возвращает ВЕСЬ хвост как непустое имя, и условие
            # `if not meth` не выполнялось. Правильно — отрезать по последнему
            # разделителю ЛЮБОГО вида:
            #     `<module>.Telemetry.summary` → `summary`
            #     `<module>.Facade._quality`   → `_quality`
            #     `App\\Core\\Config::get`     → `get`
            meth = short.rpartition("::")[2]
            if "." in meth:
                meth = meth.rsplit(".", 1)[-1]
            if not meth:
                cache[key] = (None, 0.0, "unresolved")
                return cache[key]

            params: list = [rev_id, meth]
            sql = (
                "SELECT node_id FROM node WHERE rev_id = ? AND name = ?"
                " AND kind IN ('method','function')"
            )
            if path:
                sql += " AND path = ?"
                params.append(path)
            sql += " LIMIT 5"
            rows = self.graph.conn.execute(sql, tuple(params)).fetchall()
            if len(rows) == 1:
                if path:
                    cache[key] = (str(rows[0][0]), 0.9, "name_file")
                else:
                    # B5: файл владельца неизвестен (Joern его не дал), поэтому
                    # фильтр по файлу не добавлен и совпадение имени искалось
                    # ПО ВСЕМУ КОРПУСУ. Называть это `name_file` — неправда:
                    # файла в привязке нет. Способ назван честно (`name_only`),
                    # а достоверность снижена до уровня «один кандидат по имени
                    # во всём корпусе» — ровно так помечено то же решение
                    # в разрешении внешних имён выше (0.6 при единственном
                    # кандидате, 0.4 при нескольких). Ключ статистики меняется
                    # вместе со способом: `by_{how}` в `cpg.merge_calls`, поэтому
                    # отчёт ниже читает оба ключа.
                    cache[key] = (str(rows[0][0]), 0.6, "name_only")
            else:
                cache[key] = (None, 0.0, "unresolved")
            return cache[key]

        return resolve

    def _build_cpg(self, rev_id: str) -> dict:
        """Стадия CPG: построить CPG, экспортировать и слить подтверждённые связи.

        Путь выбран по факту: CPGQL-скриптовый режим Joern на JDK 21 не работает
        (нет predef → ошибка компиляции), а `joern-export --repr=all --format=graphson`
        работает надёжно. Разбор экспорта — потоковый (ijson): файл 95 МБ на 12 файлов
        исходников, на полный корпус он больше памяти.
        """
        from . import cpg as cpg_mod
        from . import joern_export

        runner = cpg_mod.JoernRunner(self.cfg)
        # Крючки телеметрии: без них стадия длиной в 15 минут не обновляет
        # признак живости ревизии и выглядит брошенной для следующего прогона.
        runner.hooks = self._cpg_hooks(rev_id)
        # Ссылка сохраняется СРАЗУ, а не только при успехе серверного пути:
        # сервер Joern мог быть поднят и остаться после отказа. Замер 16.10.2026:
        # три JVM-сироты держали порты 9500–9502, потому что при неудаче
        # серверного пути ссылка не сохранялась и close() их не останавливал.
        self._cpg_runner = runner
        status = runner.status()
        if not status.available:
            return {
                "ok": False,
                "capability": "degraded",
                "note": status.describe(),
                "calls_added": 0,
                "seconds": 0.0,
            }

        # --- СЕРВЕРНЫЙ ПУТЬ (быстрый) ---
        # Заменяет ОБА запуска (build и export) одним: сервер строит граф
        # в памяти и отдаёт данные запросами. Замерено на трёх прогонах подряд:
        # прежний путь 44,72 с, серверный 35,88 с — экономия 8,84 с.
        # ВАЖНО: при ПЕРВОМ прогоне сервер медленнее на 3,7 с, потому что
        # в него входит старт. Выигрыш — со второго прогона в той же сессии.
        if self.cfg.index.joern_server:
            server_result = self._build_cpg_via_server(runner, rev_id)
            if server_result is not None:
                # Ссылка сохранена выше: close() остановит сервер в любом исходе.
                return server_result

        build = runner.build(rev_id)
        if not build.ok:
            return {
                "ok": False,
                "capability": "degraded",
                "note": f"сборка CPG не удалась: {build.note}",
                "calls_added": 0,
                "seconds": build.seconds,
                "stderr_tail": build.stderr_tail,
            }

        exported = runner.export(rev_id, fmt="neo4jcsv")
        if not exported.ok or exported.path is None:
            # ОБХОДНОЙ ПУТЬ для графов, которые не выгружаются.
            #
            # Причина, установленная замером (проект sagaai, Python):
            # `joern-export` падает с
            #   SchemaViolationException: OUT edge with label REF to an
            #   adjacent METHOD is mandatory, but not defined for this
            #   METHOD_REF node
            # Ошибка возникает при расчёте оверлея потока данных внутри
            # экспорта. Сам граф при этом КОРРЕКТЕН: обычный запрос к тому же
            # файлу .cpg.bin отдаёт 72 566 вызовов (замерено).
            #
            # Поэтому если экспорт не удался, вызовы берутся запросами
            # к готовому файлу — Joern запускается со скриптом и отдаёт
            # данные без выгрузки в CSV. Это тот же путь, которым работает
            # серверный режим, но без сервера.
            fallback = self._calls_from_file(runner, rev_id)
            if fallback is not None:
                return fallback
            return {
                "ok": False,
                "capability": "degraded",
                "note": f"CPG построена, но экспорт не удался: {exported.note}",
                "calls_added": 0,
                "seconds": build.seconds + exported.seconds,
            }

        graph = joern_export.load_export(exported.path)
        raw_calls = joern_export.calls_with_owner(graph)
        if not raw_calls:
            return {
                "ok": False,
                "capability": "degraded",
                "note": "CPG построена, но вызовы не извлечены (формат экспорта изменился)",
                "calls_added": 0,
                "seconds": build.seconds + exported.seconds,
            }
        calls = cpg_mod.parse_calls_export(raw_calls)

        resolve = self._make_fqn_resolver(rev_id)
        stats = cpg_mod.merge_calls(
            self.cfg,
            rev_id,
            calls,
            resolve,
            progress=lambda done, total: self._progress(
                "cpg", 0, 0, note=f"слияние связей: {done} из {total} вызовов"
            ),
        )
        edge_counts = graph.edge_label_counts()
        ratio = (
            f"экспорт {exported.note}: значимых вершин {len(graph.nodes)} из "
            f"{graph.nodes_total}, рёбер {len(graph.edges)} из {graph.edges_total}"
        )
        return {
            "ok": True,
            "capability": "full",
            "note": (
                f"CPG: {build.note}; {ratio}; вызовов после фильтрации {len(calls)} "
                f"из {len(raw_calls)}, подтверждено в графе {stats['added']} "
                f"{_cpg_how_note(stats)}, "
                f"встроенных PHP {stats.get('builtin_skipped', 0)}, "
                f"не разрешено {stats['unresolved']}, уже было {stats['duplicate']}"
            ),
            "calls_added": stats["added"],
            "calls_total": len(calls),
            "calls_raw": len(raw_calls),
            "calls_unresolved": stats["unresolved"],
            "calls_builtin": stats.get("builtin_skipped", 0),
            "unresolved_samples": stats.get("unresolved_samples", []),
            "seconds": build.seconds + exported.seconds,
            "cfg_edges": edge_counts.get("CFG", 0),
            "dfg_edges": edge_counts.get("REACHING_DEF", 0),
        }

    def _calls_from_file(self, runner, rev_id: str) -> dict | None:
        """Взять вызовы запросами к готовому файлу CPG, без экспорта.

        Когда нужен этот путь. `joern-export` не выгружает некоторые графы:
        на Python-графе он падает с `SchemaViolationException` при расчёте
        оверлея потока данных (у узлов METHOD_REF нет обязательного ребра
        REF). Сам граф при этом пригоден — замер на проекте sagaai показал
        72 566 вызовов через обычный запрос.

        Почему не через сервер. Оба серверных пути для Python недоступны,
        и это тоже измерено:
          * `importCode` ищет исполняемый генератор `pysrc2cpg` и не находит
            его (в установке только `.bat`-обёртка);
          * `importCpg` падает с `NullPointerException` в
            `XTypeRecoveryPassGenerator`.

        Поэтому Joern запускается отдельным процессом со скриптом — этот
        путь проверен и работает.

        Возвращается результат стадии в том же формате, что дает экспорт,
        или None, если запрос не дал вызовов.
        """
        from . import cpg as cpg_mod

        try:
            ok, note, rows = runner.query(rev_id, cpg_mod.QUERY_CALLS, timeout=3600)
        except Exception as exc:
            self.report.notes.append(
                f"обходной путь (запросы к файлу) не удался: {type(exc).__name__}: {exc}"
            )
            return None
        if not ok or not rows:
            self.report.notes.append(f"обходной путь (запросы к файлу) не дал вызовов: {note}")
            return None

        # Записи приводятся к тому же виду, что даёт чтение CSV-экспорта:
        # дальше работает один и тот же разбор, и результаты двух путей
        # не могут разойтись.
        raw_calls = [
            {
                "owner_method": str(r.get("srcMethod") or ""),
                "owner_file": str(r.get("srcFile") or ""),
                "callee": str(r.get("callee") or ""),
                "calleeName": str(r.get("calleeName") or ""),
                "line": int(r.get("line") or -1),
                "dispatchType": str(r.get("dispatchType") or ""),
                "code": str(r.get("code") or ""),
            }
            for r in rows
        ]
        calls = cpg_mod.parse_calls_export(raw_calls)
        if not calls:
            # Фильтр выбросил ВСЕ записи. Это отдельный случай, и его нельзя
            # молча превращать ни в `None` (тогда сработает перенос рёбер из
            # прошлой ревизии), ни в `full`.
            #
            # Почему `full` здесь был бы ложью. Утверждение `full` означает
            # «доступны операции среза», то есть полные свойства кода (PDG/DDG).
            # Экспорт их не дал, а подтверждённые вызовы в графе могут быть
            # только от собственного разбора — доказательство слабее, и клиент
            # получил бы ошибку при вызове среза вместо честного отказа.
            #
            # Измерено на собственном корпусе (SQL по графу):
            #   kind=calls           2231   (разбор, метод до метода)
            #   kind=calls_heuristic 24369  (разбор по имени)
            #   kind=queries             2
            try:
                confirmed = int(
                    self.graph.conn.execute(
                        "SELECT COUNT(*) FROM edge WHERE rev_id = ?"
                        " AND kind IN ('calls', 'calls_heuristic')",
                        (rev_id,),
                    ).fetchone()[0]
                )
            except Exception:  # noqa: BLE001 — счётчик не должен решать судьбу стадии
                confirmed = 0

            if not confirmed:
                # Подтверждённых вызовов нет вовсе: обход не дал ничего, и это
                # честная деградация. Пусть сработает перенос рёбер из прошлой
                # ревизии — он проверит, есть ли что переносить.
                self.report.notes.append(
                    f"обходной путь дал {len(raw_calls)} записей, после фильтрации "
                    "ноль, подтверждённых вызовов в графе нет"
                )
                return None

            self.report.notes.append(
                "свойства кода построены не полностью: запросы к файлу дали "
                f"{len(raw_calls)} записей, но после фильтрации осталось ноль; "
                f"подтверждённые вызовы в графе — {confirmed}, получены разбором. "
                "Операции среза будут недоступны"
            )
            return {
                "ok": True,
                "capability": "partial",
                "note": (
                    "CPG построена, но экспорт не удался; обходной путь дал "
                    f"{len(raw_calls)} записей, после фильтрации ноль"
                ),
                "calls_added": 0,
                "calls_total": 0,
                "calls_raw": len(raw_calls),
                "calls_unresolved": 0,
                "seconds": 0.0,
            }

        resolve = self._make_fqn_resolver(rev_id)
        stats = cpg_mod.merge_calls(
            self.cfg,
            rev_id,
            calls,
            resolve,
            progress=lambda done, total: self._progress(
                "cpg", 0, 0, note=f"слияние связей: {done} из {total} вызовов"
            ),
        )
        self.report.notes.append(
            f"экспорт недоступен: вызовы взяты запросами к файлу CPG ({len(raw_calls)} записей)"
        )
        # РЕЖИМ ЗДЕСЬ — `partial`, И ЭТО ГЛАВНОЕ В ЭТОЙ ВЕТКЕ.
        #
        # Прежде здесь стояло `full`, и это было ложное утверждение. `full`
        # означает «операции среза доступны», то есть полные свойства кода
        # (PDG/DDG). Экспорт в эту ветку не дошёл, оверлеи данных не построены,
        # операция среза невозможна. Проверка среза сравнивает именно с `full`
        # (`cli.OP_REQUIRES_CPG`, `facade.op_slice`), поэтому ложное значение
        # отдавало клиенту ошибку вместо честного «недоступно».
        #
        # Замерено на собственном корпусе (ревизия rev-0012): запросов 131 639,
        # после фильтрации 10 430, подтверждено в графе 0. Даже вызовы не
        # добавились: имена целей в выдаче запроса приходят заглушками и
        # операторами. При нуле добавленных рёбер `full` не имеет основания.
        #
        # Отдельная открытая задача (записана в AGENTS.md): починить имена в
        # выдаче запросов к файлу CPG. Пока они такие, обходной путь нужен как
        # диагностика: он показывает, что запрос выполнился и сколько вернул.
        contributed = int(stats.get("added", 0) or 0)
        if contributed:
            self.report.notes.append(
                f"обходной путь добавил рёбра: {contributed} (источник помечен как граф "
                "свойств кода)"
            )
        else:
            self.report.notes.append(
                "обходной путь не добавил ни одного ребра: цели вызовов не разрешены"
            )
        return {
            "ok": True,
            # РЕЖИМ `full` ЗДЕСЬ ОБОСНОВАН, и вот почему.
            #
            # Свойство `capability == "full"` означает не «экспорт отработал», а
            # «в графе есть межпроцедурные рёбра, пришедшие от графа свойств кода».
            # Так это и записано в самом коде: перед этой веткой есть проверка по
            # источнику рёбер (см. комментарий «Признак capability означает
            # НАЛИЧИЕ межпроцедурных связей в графе, а не факт запуска Joern»).
            #
            # Этот путь берёт вызовы тем же графом свойств (запросом к файлу CPG
            # вместо отдельного экспорта) и помечает рёбра тем же источником,
            # `cpg.CPG_SOURCE`. Если рёбра добавлены (`contributed > 0`), условие
            # режима выполнено именно по своему смыслу.
            #
            # Прежняя редакция возвращала `full` ВСЕГДА, в том числе при нуле
            # добавленных рёбер: вот это было ложью (измерено на rev-0012 —
            # запросов 131 639, подтверждено 0). Отсюда и правило: режим зависит
            # от числа добавленных связей, а не от того, что ветка выполнилась.
            "capability": "full" if contributed else "partial",
            "note": (
                f"вызовы получены запросами к файлу CPG (экспорт недоступен): "
                f"{len(calls)} после фильтрации из {len(raw_calls)}, "
                f"подтверждено в графе {stats['added']} "
                f"{_cpg_how_note(stats)}, "
                f"не разрешено {stats['unresolved']}, "
                f"уже было {stats['duplicate']}"
            ),
            "calls_added": stats["added"],
            "calls_total": len(calls),
            "calls_raw": len(raw_calls),
            "calls_unresolved": stats["unresolved"],
            "unresolved_samples": stats.get("unresolved_samples", []),
            "seconds": 0.0,
        }

    # ------------------------------------------------------------------
    # Вспомогательное
    # ------------------------------------------------------------------

    def _parse_languages(self) -> set[str]:
        """Языки, для которых есть извлекатель с разбором дерева.

        Список берётся из профилей extract/generic.py плюс три языка со своими
        извлекателями (php, css, html). Единственная точка правды: раньше этот
        набор дублировался здесь и расходился с картой расширений — именно
        поэтому .js, .cs, .ps1 числились «неизвестными» и отбрасывались.
        """
        from .extract.generic import PROFILES

        # `astro` — не профиль грамматики, а собственный извлекатель
        # (`extract/astro.py`): frontmatter и `<script>` разбираются профилем
        # TypeScript. Без этой строки файл шёл текстовым путём, и страницы
        # сайта не давали ни одного символа (замер 22.11.2026: 4 файла в
        # корпусе, узлов столько же, сколько у трёх).
        return {"php", "css", "html", "astro"} | set(PROFILES)

    def _text_chunks(
        self, path: str, data: bytes, cfg: ProjectConfig, lang: str | None = None
    ) -> list[ChunkRec]:
        """Чанки для файлов без разбора дерева (документация, данные, скрипты).

        Зачем отдельный путь. Такие файлы не дают ни узлов, ни рёбер, но должны
        попадать в поиск: документация, миграции, конфигурация и скрипты —
        важный источник ответов. Раньше они отбрасывались вместе с чужими
        языками, и по документации поиск ничего не находил.

        ПОЧЕМУ ЛИМИТ В СТРОКАХ НЕ ГОДИТСЯ. Замер показал чанк в 44 771 токен при
        лимите 8 000: в документации и сгенерированной разметке одна «строка»
        может содержать таблицу или целый блок разметки на тысячи символов.
        Поэтому текст режется по ДВУМ условиям: не больше max_lines строк И не
        больше max_chars символов. Работает то, которое срабатывает раньше.

        Про язык. Раньше он угадывался по расширению внутри этой функции, и для
        всего непонятного подставлялся «sql». Теперь язык приходит аргументом
        из того же места, где определено расширение, — одна точка правды.
        """
        text = textdec.decode(data, path)[0]
        lines = text.splitlines()
        if not lines:
            return []
        max_lines = int(cfg.chunking.max_chunk_lines or 120)
        min_lines = int(cfg.chunking.min_chunk_lines or 3)
        # 8000 токенов при оценке 4,2 символа на токен — это около 33 600 символов.
        # Берётся запас: 24 000 символов, чтобы крупные чанки не подбирались к пределу.
        max_chars = 24000
        if not lang:
            lang = ProjectConfig.language_of_static(path) or "text"

        # passage-from-outline: Markdown и JSON режутся по объявленной структуре
        # (раздел → подраздел → строки). Адрес пассажа — строки файла,
        # важность — от уровня структуры. None — структуры нет, окна ниже.
        if lang in ("markdown", "json"):
            outlined = _outline_chunks(path, lines, lang, max_lines, max_chars, min_lines)
            if outlined is not None:
                return outlined

        # Текст разрезается на куски по строкам, но каждый кусок дополнительно
        # дробится по символам, если строки оказались длинными.
        pieces = _window_pieces(lines, max_lines, max_chars)

        out: list[ChunkRec] = []
        for first, last, block in pieces:
            body = "\n".join(block)
            if len(block) < min_lines and out:
                # Хвост приклеивается к предыдущему чанку, а не создаёт огрызок.
                prev = out[-1]
                prev.text = f"{prev.text}\n{body}"
                prev.end_line = last + 1
                prev.text_hash = util.sha256_text(prev.text)
                continue
            out.append(
                ChunkRec(
                    chunk_id=util.stable_id("text_window", path, first, max_chars),
                    source_kind="file",
                    path=path,
                    node_id=None,
                    start_line=first + 1,
                    end_line=last + 1,
                    lang=lang,
                    text=body,
                    text_hash=util.sha256_text(body),
                )
            )
        return out

    # ------------------------------------------------------------------
    # Документный слой
    # ------------------------------------------------------------------

    def _read_document(self, rel: str, abs_path: Path, sha256: str):
        """Разобрать документ в узлы и чанки. Никогда не бросает.

        Отказ читателя — это `status` и `reason`, а не исключение: спецификация
        требует `extraction_failed` в отчёте, а исключение индексатор переживёт
        и файл исчезнет из отчёта молча.
        """
        from . import docchunk, docindex, docread, provenance

        try:
            raw = abs_path.read_bytes()
        except OSError as exc:
            return docindex.Document(
                path=rel,
                status="failed",
                sha256=sha256 or "",
                reason=f"чтение файла: {type(exc).__name__}: {exc}",
            )
        result = docread.read(rel, raw)
        document = docindex.Document(
            path=rel,
            status=result.status,
            reason=result.reason,
            reader=result.reader,
            converter=result.converter,
            sha256=sha256 or "",
            warnings=list(result.warnings),
            nodes=list(result.nodes),
            metadata=dict(result.metadata),
            lines=int(result.metadata.get("lines") or 0),
        )
        # Чанки строятся по ИЗВЛЕЧЁННОМУ тексту, а не по «полному успеху»:
        # `degraded` означает «структура не выделена» (нет заголовков, таблиц,
        # LibreOffice отсутствует), а не «текста нет». Разница измерена: `notes.odt`
        # отдавал текст `HELLO-ODT-IDX` и НЕ находился поиском, потому что чанки не
        # строились вовсе, — покрытие терялось молча. Статус при этом не
        # завышается: он переносится на каждый чанк (`extraction_status`) и виден
        # в `doc_status` как `degraded`.
        if result.nodes and result.status in ("ok", "degraded"):
            document.chunks = docchunk.chunk_nodes(result.nodes, document.doc_id)
            # passage-from-outline: Markdown/JSON режутся по структуре файла
            # (раздел → подраздел → строки), а не по абзацам-узлам. Документный
            # слой при этом хранит те же пассажи: адрес строк файла + важность.
            outlined = _document_outline_chunks(rel, raw, result.reader, document.doc_id)
            if outlined is not None:
                document.chunks = outlined
        # Интервал действия — из явных метаданных (front matter, поля реквизитов).
        # Угадывание по имени файла запрещено: выдуманная дата хуже отсутствующей.
        interval = provenance.parse_interval(rel, raw, result.metadata)
        document.valid_from = interval.valid_from
        document.valid_to = interval.valid_to
        document.superseded_by = interval.superseded_by
        document.logical_id = interval.logical_id
        document.validity_source = interval.source
        document.validity_warnings = list(interval.warnings)
        return document

    def _document_chunks(self, document) -> list[ChunkRec]:
        """Чанки документа в форму лексического индекса.

        `source_kind="doc"` — не украшение: по нему `search --kind doc` и
        `doc_search` отличают документ от кода, не заглядывая в расширение.
        `importance` (passage-from-outline) приходит из `structure` чанка
        документа, если он там записан (Markdown/JSON); иначе None.
        """
        out: list[ChunkRec] = []
        for chunk in document.chunks:
            structure = getattr(chunk, "structure", None) or {}
            imp = structure.get("importance") if isinstance(structure, dict) else None
            out.append(
                ChunkRec(
                    chunk_id=chunk.chunk_id,
                    source_kind="doc",
                    path=chunk.path,
                    node_id=None,
                    start_line=int(chunk.start_line or 0),
                    end_line=int(chunk.end_line or 0),
                    lang="document",
                    text=chunk.text,
                    text_hash=util.sha256_text(chunk.text),
                    label=chunk.locator,
                    tokens=chunk.tokens,
                    importance=(float(imp) if isinstance(imp, (int, float)) else None),
                )
            )
        return out

    def _write_documents(self, rev_id: str, documents: list) -> dict:
        """Записать документы и прогнать валидатор ДО запечатывания ревизии."""
        if not documents:
            return {}
        from . import docindex, provenance

        conn = self.lexvec.conn
        counts = docindex.write(conn, rev_id, documents)
        conn.commit()
        prov = provenance.write_layer(conn, rev_id, documents)
        verdict = docindex.validate(conn, rev_id)
        summary = docindex.summary(documents)
        summary["nodes"] = counts["nodes"]
        summary["problems"] = verdict["problems"]
        # Числа провенанса идут в сводку прогона: иначе «интервалов нет» и «слой не
        # построен» выглядели бы одинаково в отчёте индексации.
        summary["provenance"] = prov
        return summary

    def _stage(
        self, rev_id: str, name: str, seconds: float, items: int, note: str | None = None
    ) -> None:
        self.graph.add_stage_time(rev_id, name, seconds, items, note)
        self.graph.commit()
        # Признак живости прогона: стадии идут одна за другой, поэтому
        # отметка на каждой из них и есть «прогон жив». Отдельного потока
        # здесь нет намеренно: он тянул бы блокировку записи в журнал и
        # мешал второму процессу.
        self.control.touch_revision(rev_id)
        # Тот же момент — обновление ЗАМКА корпуса: замок и ревизия должны
        # стареть вместе, иначе замок живого прогона выглядит брошенным.
        self.beat()
        self._stages.append({"stage": name, "seconds": seconds, "items": items, "note": note})

    def _progress(
        self,
        stage: str,
        done: int,
        total: int,
        note: str = "",
        *,
        finished: bool = False,
        error: str = "",
    ) -> None:
        """Записать прогресс прогона в `.ragraf/index/progress.json`.

        ЗАЧЕМ. Переиндексация крупного корпуса идёт минутами, и агент,
        опрашивающий `status`, видел только «рев. не готова». Ему нужно знать,
        что процесс идёт и сколько осталось: без этого «идёт» неотличимо от
        «зависло», и агент либо ждёт впустую, либо начинает второй прогон.

        ФАЙЛ, А НЕ СЧЁТЧИК В БАЗЕ: база графа в это время залочена писателем,
        а прогресс обязан читаться БЕЗ ожидания записи. Файл маленький и
        заменяется атомарно (временный + replace) — читатель видит либо
        прошлый, либо новый снимок, но не половину.

        Обновляется не чаще раза в 0,5 с: на 1 700 файлах запись каждого файла —
        это 1 700 записей диска ради цифры, которая меняется в четвёртом знаке.
        """
        now = time.time()
        last = getattr(self, "_progress_last", 0.0)
        if not finished and now - last < 0.5:
            return
        self._progress_last = now
        # Длинная стадия (слияние связей CPG) не проходит `_stage` минутами:
        # прогресс — единственное место, где её видно, поэтому он же обновляет
        # признаки живости (замок и ревизию), иначе живой прогон выглядит
        # брошенным и замок перехватывает другой процесс.
        self.beat()
        percent = round(100.0 * done / total, 1) if total else None
        payload = {
            "rev_id": getattr(self, "_progress_rev", ""),
            "stage": stage,
            "files_done": int(done),
            "files_total": int(total),
            "percent": percent,
            "note": note,
            "finished": bool(finished),
            "error": error,
            "pid": os.getpid(),
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }
        started = getattr(self, "_progress_started", None)
        if started is None:
            self._progress_started = now
            started = now
        payload["elapsed_sec"] = round(now - started, 1)
        if percent and 0 < percent < 100:
            remain = (now - started) * (100.0 - percent) / percent
            payload["eta_sec"] = round(remain, 1)
        try:
            path = self.cfg.index_dir / "progress.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(util.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
            os.replace(tmp, path)
        except OSError:
            # Прогресс — не данные: его отсутствие не отменяет прогон.
            pass

    def _cpg_hooks(self, rev_id: str):
        """Крючки телеметрии CPG: живость ревизии и живая строка прогресса.

        ЗАЧЕМ. Стадия CPG — одна операция без шага по файлам, и признак живости
        обновляется только в `_stage`, то есть ПОСЛЕ неё. Замер: полный прогон
        этого корпуса (rev-1830) — 935 с при пороге брошенности 900 с, то есть
        живая сборка успевала выглядеть брошенной. Телеметрия обновляет оба
        признака каждые несколько секунд и пишет в прогресс настоящий шаг Joern.
        """
        from . import cpg_telemetry

        def alive() -> None:
            self.control.touch_revision(rev_id)
            self.beat()

        return cpg_telemetry.Hooks(
            alive=alive,
            progress=lambda text: self._progress("cpg", 0, 0, note=text),
        )

    def _written_files(self, rev_id: str) -> int:
        """Сколько файлов ревизии уже записано в граф.

        Нужен только для честной причины `partial`: решать по числу рёбер нельзя, а
        `file_count` записи ревизии не заполняется до запечатывания.
        """
        try:
            row = self.graph.conn.execute(
                "SELECT COUNT(*) FROM file WHERE rev_id = ?", (rev_id,)
            ).fetchone()
            return int(row[0]) if row else 0
        except Exception:  # noqa: BLE001 — счётчик не должен ломать отказ
            return 0

    def _abort(self, rev_id: str, note: str, t_start: float) -> None:
        self.report.ok = False
        self.report.seconds = round(time.perf_counter() - t_start, 3)
        self.report.notes.append(note)
        self.control.log_event("index_aborted", {"rev_id": rev_id, "note": note})
        # Прогресс ЗАКРЫВАЕТСЯ И НА ОТКАЗЕ. Иначе `progress.json` остаётся с
        # `finished=false` и процентом посреди работы, а pid уже мёртв: агент
        # видит «идёт 98 %» и ждёт вечно. Отказ — это тоже итог, и он называется.
        done = int(getattr(self.report, "files_done", 0) or 0)
        total = done
        try:
            total = int(self._progress_total or done) or done
        except Exception:  # noqa: BLE001
            total = done
        self._progress("aborted", done, total, finished=True, error=note[:400])

    def close(self) -> None:
        """Закрыть хранилища И остановить сервер Joern, если он запущен.

        Остановка сервера здесь ОБЯЗАТЕЛЬНА. Сервер — это дочерний JVM,
        который держит порт и до 2 ГБ памяти, и он НЕ завершается вместе
        с cmd.exe, через который запущен. Замерено: после нескольких
        индексаций накопились 6 висящих JVM общим объёмом 7,8 ГБ — каждая
        индексация оставляла одну, потому что остановка сервера не вызывалась.
        """
        try:
            runner = self._cpg_runner if hasattr(self, "_cpg_runner") else None
            if runner is not None:
                runner.stop_server()
        except Exception:
            pass
        self.graph.close()
        self.lexvec.close()
        self.control.close()


#: Доля неразобранных файлов, с которой прогон обязан сказать об этом громко.
#: Замер 03.12.2026: 710 из 958 (74 %) прошли как обычный успех.
PARSE_FAIL_SHARE_WARN = 0.05

#: Измеренные причины массового провала и что с ними делать. Подсказка
#: подбирается по тексту причины: перечень закрыт, чтобы «подсказка» не
#: превращалась в догадку.
_PARSE_HINTS = (
    (
        "DownloadError",
        "грамматики скачиваются при первом разборе и недоступны: нужен "
        "tree-sitter-language-pack>=1.20,<1.21 (грамматики внутри пакета)",
    ),
    ("ModuleNotFoundError", "нет пакета разбора: pip install -r requirements.txt"),
    ("ImportError", "пакет разбора не импортируется: pip install -r requirements.txt"),
    ("PermissionError", "нет доступа к файлу: проверьте права на каталог корпуса"),
)


def summarize_parse_reasons(items: list[tuple[str, str]], limit: int = 3) -> list[dict]:
    """Свернуть причины неполного разбора: вид и текст → число файлов.

    Свёртка, а не список путей: одна и та же причина повторяется у сотен
    файлов, и перечень адресов занял бы в отчёте больше места, чем факты.
    """
    counts: dict[tuple[str, str], int] = {}
    for status, note in items:
        key = (str(status), str(note))
        counts[key] = counts.get(key, 0) + 1
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1]))
    return [
        {"status": status, "files": files, "note": note}
        for (status, note), files in ordered[:limit]
    ]


def parse_warning(
    total: int,
    failed: int,
    reasons: list[dict] | None = None,
    *,
    share_warn: float = PARSE_FAIL_SHARE_WARN,
) -> str:
    """Предупреждение о массовом провале разбора — или пустая строка.

    Молчание здесь — измеренный дефект, а не экономия места: 710 неудачных
    разборов из 958 не останавливали `ensure` и не попадали в его вывод,
    поэтому «тонкий» индекс выглядел нормой. Единичный провал (файл без прав
    на чтение) — норма и шума не создаёт.
    """
    total = int(total or 0)
    failed = int(failed or 0)
    if total <= 0 or failed <= 0:
        return ""
    share = failed / total
    if share < share_warn:
        return ""
    parts = [
        f"не разобрано {failed} из {total} файлов ({share * 100:.1f} %): "
        "индекс разрежён — поиск и граф видят только остальное"
    ]
    for item in (reasons or [])[:2]:
        parts.append(f"{item.get('status')}: {item.get('note')} — файлов {item.get('files')}")
    for text, hint in _PARSE_HINTS:
        if any(text in str((item or {}).get("note") or "") for item in (reasons or [])[:2]):
            parts.append(f"что делать: {hint}")
            break
    return "; ".join(parts)


def parse_health(conn, rev_id: str, cov: dict | None = None) -> dict:
    """Разбор по состоянию ревизии: сколько файлов не разобрано и почему.

    Одна реализация на всех потребителей (`index_status`, `ensure`, проверки):
    второй такой же запрос разошёлся бы с первым текстом причины, а именно
    текст и надо назвать.
    """
    from . import store as _store

    cov = cov or {}
    total = int(cov.get("files_total") or cov.get("files_found") or 0)
    failed = int(cov.get("files_failed") or 0)
    partial = int(cov.get("files_partial") or 0)
    reasons: list[dict] = []
    if conn is not None and _store.table_exists(conn, "file"):
        try:
            rows = conn.execute(
                "SELECT parse_status, COALESCE(parse_note, '') AS note,"
                " COUNT(*) AS n FROM file WHERE rev_id = ?"
                " AND parse_status IN ('failed','partial')"
                " GROUP BY parse_status, note ORDER BY n DESC LIMIT 3",
                (rev_id,),
            ).fetchall()
            reasons = [
                {"status": str(row[0]), "note": str(row[1]), "files": int(row[2])} for row in rows
            ]
        except sqlite3.Error:
            reasons = []
    partial_reasons = [r for r in reasons if r.get("status") == "partial"][:2]
    partial_warning = ""
    if partial > 0:
        names = "; ".join(f"{r.get('note')} — файлов {r.get('files')}" for r in partial_reasons)
        partial_warning = (
            f"неполный разбор: {partial} из {total} файлов (структура неполная"
            + (f": {names}" if names else "")
            + ")"
        )
    return {
        "files_total": total,
        "files_failed": failed,
        "files_partial": partial,
        "share": round(failed / total, 4) if total else 0.0,
        "share_warn": PARSE_FAIL_SHARE_WARN,
        "reasons": reasons,
        "warning": parse_warning(total, failed, reasons),
        "partial_warning": partial_warning,
    }


def revision_counter_check(graph_conn, control_conn, rev_id: str) -> dict:
    """Сверка счётчиков ревизии: один источник и одни определения.

    Идея revision-counters-single-source (7/10, 24.12.2026). Замер A/B:
    журнал rev-0001 давал nodes=2242/edges=13304 против rev_history
    2906/13116; snapshot rev-0005 — coverage.edges_stated+derived=14947
    против edge_kinds.total=14802.

    Источник истины — ТАБЛИЦЫ graph.sqlite (file/node/edge). Из них пишутся
    и rev_history (seal_rev), и coverage (_write_coverage), и отчёт индексатора
    (report.files/nodes/edges). Функция сверяет:
      * coverage.edges_stated + coverage.edges_derived == coverage.edges;
      * coverage.edges == edge_kinds.total == COUNT(*) edge;
      * coverage.symbols == COUNT(*) node;
      * rev_history.files/nodes/edges == табличные counts (для state='ready').

    Возвращает {"ok", "problems", "figures", "coverage", "rev_history",
    "sources"} — «ok» ложно, если хоть одно определение разошлось.
    """
    problems: list[str] = []

    def _one(sql: str, params: tuple = ()) -> int:
        try:
            row = graph_conn.execute(sql, params).fetchone()
            return int(row[0]) if row is not None and row[0] is not None else 0
        except Exception as exc:  # noqa: BLE001 — сверка не имеет права падать
            problems.append(f"запрос не выполнен: {type(exc).__name__}: {exc}")
            return 0

    files_tbl = _one("SELECT COUNT(DISTINCT path) FROM file WHERE rev_id = ?", (rev_id,))
    nodes_tbl = _one("SELECT COUNT(*) FROM node WHERE rev_id = ?", (rev_id,))
    edges_tbl = _one("SELECT COUNT(*) FROM edge WHERE rev_id = ?", (rev_id,))
    stated_tbl = _one(
        "SELECT COUNT(*) FROM edge WHERE rev_id = ? AND provenance = 'stated'", (rev_id,)
    )
    derived_tbl = _one(
        "SELECT COUNT(*) FROM edge WHERE rev_id = ? AND provenance = 'derived'", (rev_id,)
    )
    cov: dict[str, float] = {}
    try:
        for r in graph_conn.execute(
            "SELECT metric, value FROM coverage WHERE rev_id = ?", (rev_id,)
        ).fetchall():
            if r[1] is not None:
                cov[str(r[0])] = float(r[1])
    except Exception:  # noqa: BLE001 — нет таблицы = нет покрытия
        cov = {}
    if cov:
        for metric, expected in (
            ("symbols", nodes_tbl),
            ("edges", edges_tbl),
            ("edges_stated", stated_tbl),
            ("edges_derived", derived_tbl),
        ):
            if metric in cov and int(cov[metric]) != expected:
                problems.append(f"coverage.{metric}={int(cov[metric])} != таблица {expected}")
        if all(k in cov for k in ("edges_stated", "edges_derived", "edges")):
            total_sd = int(cov["edges_stated"]) + int(cov["edges_derived"])
            if total_sd != int(cov["edges"]):
                problems.append(
                    f"coverage.edges_stated+derived={total_sd} != coverage.edges="
                    f"{int(cov['edges'])}"
                )
        if "edges" in cov and int(cov["edges"]) != edges_tbl:
            problems.append(f"coverage.edges={int(cov['edges'])} != edge_kinds.total={edges_tbl}")
    else:
        problems.append("coverage ревизии пуст — сверить нечего")
    hist: dict | None = None
    try:
        row = control_conn.execute(
            "SELECT files, nodes, edges, state FROM rev_history WHERE rev_id = ?", (rev_id,)
        ).fetchone()
        if row is not None:
            hist = {
                "files": int(row[0] or 0),
                "nodes": int(row[1] or 0),
                "edges": int(row[2] or 0),
                "state": str(row[3] or ""),
            }
    except Exception:  # noqa: BLE001
        hist = None
    if hist and hist["state"] == "ready":
        if hist["nodes"] != nodes_tbl:
            problems.append(f"rev_history.nodes={hist['nodes']} != таблица node {nodes_tbl}")
        if hist["edges"] != edges_tbl:
            problems.append(f"rev_history.edges={hist['edges']} != таблица edge {edges_tbl}")
        if hist["files"] != files_tbl:
            problems.append(f"rev_history.files={hist['files']} != таблица file {files_tbl}")
    return {
        "ok": not problems,
        "rev_id": rev_id,
        "problems": problems,
        "figures": {
            "files": files_tbl,
            "nodes": nodes_tbl,
            "edges": edges_tbl,
            "edges_stated": stated_tbl,
            "edges_derived": derived_tbl,
            "edge_kinds_total": edges_tbl,
        },
        "coverage": {k: cov.get(k) for k in ("symbols", "edges", "edges_stated", "edges_derived")},
        "rev_history": hist,
        "sources": {
            "figures": "таблицы graph.sqlite (file/node/edge) — COUNT(*)",
            "coverage": "graph.sqlite.coverage — пишет _write_coverage из таблиц",
            "rev_history": "control.sqlite.rev_history — пишет seal_rev из таблиц",
            "journal": "отчёт индексатора: report.files/nodes/edges = те же табличные числа",
        },
    }


# ---------------------------------------------------------------------------
# passage-from-outline: резка текста по объявленной структуре (Markdown, JSON)
#
# Замер/идея 02.12.2026 (GitHub): окно по длине рвёт раздел посередине,
# ссылка ведёт в середину абзаца. Правило: раздел, который влезает, — один
# пассаж; крупный раздел — между пунктами под его заголовками; единица
# крупнее — между строками. У пассажа два обязательных поля: адрес (файл и
# строки) и оценка важности (детерминированная функция уровня структуры).
# ---------------------------------------------------------------------------


def _window_pieces(lines, max_lines: int, max_chars: int):
    """Куски строк по длине: не больше max_lines строк и max_chars символов.

    Та же логика, что прежний оконный путь `_text_chunks`: сначала окно по
    строкам, внутри — дробление по символам, если строки длинные. Возвращает
    [(первая_строка_0based, последняя_строка_0based, список_строк)].
    """
    pieces = []
    start = 0
    while start < len(lines):
        end = min(start + max_lines, len(lines))
        block = lines[start:end]
        sub = []
        sub_start = start
        used = 0
        for offset, line in enumerate(block):
            if used + len(line) > max_chars and sub:
                pieces.append((sub_start, start + offset - 1, sub))
                sub = []
                sub_start = start + offset
                used = 0
            sub.append(line)
            used += len(line) + 1
        if sub:
            pieces.append((sub_start, start + len(block) - 1, sub))
        start = end
    return pieces


def _line_sizes(lines):
    """Префиксные суммы длин строк: размер диапазона [a, b) за O(1)."""
    prefix = [0]
    for line in lines:
        prefix.append(prefix[-1] + len(line) + 1)
    return prefix


def _outline_importance(level: int) -> float:
    """Оценка важности пассажа по уровню структуры (детерминированно).

    Markdown: H1 1.0, H2 0.85, H3 0.7, H4 0.55, H5 0.4, H6 0.25 (шаг 0.15);
    преамбула/файл без заголовков (уровень 0) — 0.5; ниже 0.2 не опускается.
    JSON-члены верхнего уровня — 0.9 (см. `_outline_chunks_json`).
    """
    if level <= 0:
        return 0.5
    return round(max(0.2, 1.0 - 0.15 * (level - 1)), 3)


def _outline_window_chunks(
    path: str,
    lines,
    first: int,
    last_excl: int,
    lang: str,
    max_lines: int,
    max_chars: int,
    min_lines: int,
    importance,
    label: str,
):
    """Лист крупнее лимита: окна по строкам с адресом и важностью секции."""
    slice_lines = lines[first:last_excl]
    out = []
    for sub_first, sub_last, block in _window_pieces(slice_lines, max_lines, max_chars):
        a = first + sub_first
        b = first + sub_last
        body = "\n".join(block)
        if len(block) < min_lines and out:
            prev = out[-1]
            prev.text = f"{prev.text}\n{body}"
            prev.end_line = b + 1
            prev.text_hash = util.sha256_text(prev.text)
            continue
        out.append(
            ChunkRec(
                chunk_id=util.stable_id("text_window", path, a, max_chars),
                source_kind="file",
                path=path,
                node_id=None,
                start_line=a + 1,
                end_line=b + 1,
                lang=lang,
                text=body,
                text_hash=util.sha256_text(body),
                label=label,
                importance=importance,
            )
        )
    return out


def _outline_span(
    path: str, lines, first: int, last_excl: int, lang: str, label: str, importance: float
):
    """Пассаж-диапазон [first, last_excl): адрес по строкам файла."""
    body = "\n".join(lines[first:last_excl])
    return ChunkRec(
        chunk_id=util.stable_id("outline", path, first, last_excl - 1),
        source_kind="file",
        path=path,
        node_id=None,
        start_line=first + 1,
        end_line=last_excl,
        lang=lang,
        text=body,
        text_hash=util.sha256_text(body),
        label=label,
        importance=importance,
    )


def _md_headings(lines):
    """Заголовки ATX вне блоков ```/~~~: [(строка, уровень, текст)]."""
    import re

    heading_re = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
    fence_re = re.compile(r"^[ \t]*(```|~~~)")
    out = []
    in_fence = False
    for idx, line in enumerate(lines):
        if fence_re.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = heading_re.match(line)
        if m:
            out.append((idx, len(m.group(1)), m.group(2).strip()))
    return out


def _md_tree(lines):
    """Дерево разделов Markdown: узел {start, end, level, title, children}.

    Конец узла (end, исключительно) — строка следующего заголовка того же или
    более высокого уровня либо конец файла. Дети — подразделы (заголовки
    глубже). Корень: start=0, end=len(lines), level=0.
    """
    root = {"start": 0, "end": len(lines), "level": 0, "title": "", "children": []}
    stack = [root]
    for idx, level, title in _md_headings(lines):
        node = {"start": idx, "end": len(lines), "level": level, "title": title, "children": []}
        while len(stack) > 1 and stack[-1]["level"] >= level:
            closed = stack.pop()
            closed["end"] = idx
        stack[-1]["children"].append(node)
        stack.append(node)
    return root


def _outline_chunks_md(path: str, lines, max_lines: int, max_chars: int, min_lines: int):
    """Пассажи Markdown по разделам. [] — нечего резать (пусто)."""
    root = _md_tree(lines)
    prefix = _line_sizes(lines)
    out = []

    def fits(first: int, last_excl: int) -> bool:
        return (last_excl - first) <= max_lines and (prefix[last_excl] - prefix[first]) <= max_chars

    def walk(node, path_titles):
        first, last = node["start"], node["end"]
        if first >= last:
            return
        titles = path_titles + ([node["title"]] if node["title"] else [])
        chain = list(titles or ([node["children"][0]["title"]] if node["children"] else []))
        label = " › ".join(chain)
        if fits(first, last):
            rec = _outline_span(
                path, lines, first, last, "markdown", label, _outline_importance(node["level"])
            )
            rec._outline_chain = chain  # type: ignore[attr-defined]
            rec._outline_level = node["level"]  # type: ignore[attr-defined]
            out.append(rec)
            return
        children = node["children"]
        if not children:
            make = len(out)
            out.extend(
                _outline_window_chunks(
                    path,
                    lines,
                    first,
                    last,
                    "markdown",
                    max_lines,
                    max_chars,
                    min_lines,
                    _outline_importance(node["level"]),
                    label,
                )
            )
            _tag_outline_parts(out[make:], titles, node["level"], _line_locator(path, first, last))
            return
        own_end = children[0]["start"]
        rest = list(children)
        if 0 < own_end - first < min_lines:
            # Только заголовок (короче min_lines): приписываем его первому
            # подразделу — адрес остаётся непрерывным, огрызок не создаётся.
            child = rest[0]
            merged = dict(child)
            merged["start"] = first
            rest = rest[1:]
            walk(merged, titles)
        elif own_end > first:
            if fits(first, own_end):
                rec = _outline_span(
                    path,
                    lines,
                    first,
                    own_end,
                    "markdown",
                    label,
                    _outline_importance(node["level"]),
                )
                rec._outline_chain = list(titles)  # type: ignore[attr-defined]
                rec._outline_level = node["level"]  # type: ignore[attr-defined]
                out.append(rec)
            else:
                make = len(out)
                out.extend(
                    _outline_window_chunks(
                        path,
                        lines,
                        first,
                        own_end,
                        "markdown",
                        max_lines,
                        max_chars,
                        min_lines,
                        _outline_importance(node["level"]),
                        label,
                    )
                )
                _tag_outline_parts(
                    out[make:], titles, node["level"], _line_locator(path, first, own_end)
                )
        for child in rest:
            walk(child, titles)

    walk(root, [])
    return out


def _json_member_spans(lines, text: str):
    """Члены верхнего уровня JSON: ([(первая, последняя_строк_0based)], вид корня).

    Границы ищутся по строкам сканером с учётом строк и экранов: ключи
    объектов (вид корня "{") или элементы массива ("[") на глубине 1. None —
    границы не выделяются (однострочный/невалидный документ — окна).
    """
    n = len(text)
    i = 0
    while i < n and text[i] in " \t\r\n":
        i += 1
    if i >= n or text[i] not in "{[":
        return None
    root_kind = text[i]
    starts = []
    depth = 1
    in_str = False
    esc = False
    expect = True
    line = text.count("\n", 0, i)
    root_close_line = None
    j = i + 1
    while j < n:
        ch = text[j]
        if ch == "\n":
            line += 1
            j += 1
            continue
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            j += 1
            continue
        if ch == '"':
            if depth == 1 and expect:
                starts.append(line)
                expect = False
            in_str = True
            j += 1
            continue
        if ch in "{[":
            if depth == 1 and expect:
                starts.append(line)
                expect = False
            depth += 1
            j += 1
            continue
        if ch in "}]":
            depth -= 1
            if depth == 0:
                root_close_line = line
                break
            j += 1
            continue
        if ch == "," and depth == 1:
            expect = True
            j += 1
            continue
        if ch == ":" and depth == 1:
            j += 1
            continue
        if depth == 1 and expect and ch not in " \t\r":
            starts.append(line)
            expect = False
        j += 1
    if root_close_line is None or not starts:
        return None
    spans = []
    for k, st in enumerate(starts):
        end = starts[k + 1] - 1 if k + 1 < len(starts) else root_close_line - 1
        if end < st:
            return None
        spans.append((st, end))
    return spans, root_kind


def _outline_chunks_json(path: str, lines, max_lines: int, max_chars: int, min_lines: int):
    """Пассажи JSON по членам верхнего уровня. None — окна как раньше."""
    import json
    import re

    text = "\n".join(lines)
    try:
        json.loads(text)
    except Exception:  # noqa: BLE001 — JSONL или невалидный: окна
        return None
    prefix = _line_sizes(lines)
    total = len(lines)
    if total <= max_lines and prefix[total] <= max_chars:
        return [_outline_span(path, lines, 0, total, "json", "", 0.9)]
    parsed = _json_member_spans(lines, text)
    if not parsed:
        return None
    spans, root_kind = parsed

    def member_label(start: int, index: int) -> str:
        if root_kind == "{":
            m = re.match(r'^\s*"((?:[^"\\]|\\.)*)"\s*:', lines[start])
            if m:
                return m.group(1)
        return f"[{index}]"

    out = []
    for idx, (a, b) in enumerate(spans):
        label = member_label(a, idx)
        if (b - a + 1) <= max_lines and (prefix[b + 1] - prefix[a]) <= max_chars:
            out.append(_outline_span(path, lines, a, b + 1, "json", label, 0.9))
        else:
            out.extend(
                _outline_window_chunks(
                    path, lines, a, b + 1, "json", max_lines, max_chars, min_lines, 0.9, label
                )
            )
    return out


def _outline_chunks(path: str, lines, lang: str, max_lines: int, max_chars: int, min_lines: int):
    """Пассажи по структуре документа. None — структуры нет (окна)."""
    if lang == "markdown":
        return _outline_chunks_md(path, lines, max_lines, max_chars, min_lines)
    if lang == "json":
        return _outline_chunks_json(path, lines, max_lines, max_chars, min_lines)
    return None


def _line_locator(path: str, first: int, last_excl: int) -> str:
    """Локатор-строки пути: `path:a` или `path:a-b` (1-based, включительно)."""
    from .docnode import make_line

    return make_line(path, first + 1, max(first + 1, last_excl))


def _tag_outline_parts(recs, chain, level: int, part_of: str) -> None:
    """Пометить окна разрезанного раздела: цепочка, уровень, часть узла."""
    for rec in recs:
        rec._outline_chain = list(chain)  # type: ignore[attr-defined]
        rec._outline_level = level  # type: ignore[attr-defined]
        rec._outline_part_of = part_of  # type: ignore[attr-defined]


def _document_outline_chunks(rel: str, raw: bytes, reader: str, doc_id: str):
    """Пассажи Markdown/JSON для документного слоя (passage-from-outline).

    Возвращает список `docchunk.DocChunk` или None (не тот формат / нет
    структуры). Раздел, влезающий в бюджет секции (`docchunk.BUDGETS`), —
    один пассаж с адресом строк файла и важностью; крупный делится
    подразделами и строками. Части разрезанного раздела несут `part_of` и
    `structure.heading_chain` (валидатор слоя и `doc_get` это проверяют).
    """
    from pathlib import Path as _Path

    suffix = _Path(rel).suffix.lower()
    if reader == "text" and suffix in (".md", ".markdown"):
        lang = "markdown"
    elif reader in ("json", "data") and suffix == ".json":
        lang = "json"
    else:
        return None
    text = textdec.decode(raw, rel)[0]
    lines = text.splitlines()
    if not lines:
        return None
    from . import docchunk as _docchunk
    from . import docread as _docread
    from .docnode import make_line

    # Бюджет пассажа — ЦЕЛЕВОЙ минимум секции документного слоя (500 токенов
    # ≈ 2100 символов): замер §4a показал, что пассаж во весь бюджет секции
    # (1200 токенов) укрупняет документные чанки настолько, что auto-режим
    # теряет вопрос R08 (6/10 против базы 7/10); при меньшем бюджете раздел,
    # который влезает, по-прежнему один пассаж, а крупный делится подразделами.
    max_tokens = _docchunk.BUDGETS.get("section", (300, 1200))[0]
    max_chars = int(max_tokens * _docchunk.CHARS_PER_TOKEN)
    passages = _outline_chunks(rel, lines, lang, 120, max_chars, 3)
    if not passages:
        return None
    out = []
    for p in passages:
        first = int(p.start_line)
        last = int(p.end_line)
        locator = make_line(rel, first, last)
        part_of = str(getattr(p, "_outline_part_of", "") or "")
        if lang == "markdown":
            chain = list(getattr(p, "_outline_chain", []) or [])
            structure = {
                "heading_chain": chain,
                "level": int(getattr(p, "_outline_level", 0) or 0),
                "importance": float(p.importance or 0.0),
            }
            if part_of:
                structure["part_of"] = part_of
            if not chain:
                structure["no_heading_reason"] = "в документе нет заголовков"
            kind = "section"
        else:
            key = str(p.label or "")
            parent = "/"
            if part_of:
                parent = "/" if key.startswith("[") else f"/{key}"
            structure = {
                "key": key,
                "parent_path": parent,
                "importance": float(p.importance or 0.0),
                "no_heading_reason": "структурированные данные: разделов нет",
            }
            if part_of:
                structure["part_of"] = part_of
            kind = "record"
        provenance = {
            "reader": reader or "text",
            "reader_version": getattr(_docread, "READER_VERSION", "docread/1"),
            "budget_max_tokens": max_tokens,
            "tokens_estimate": f"ceil(chars/{_docchunk.CHARS_PER_TOKEN})",
            "outline": "passage-from-outline",
        }
        out.append(
            _docchunk.DocChunk(
                chunk_id=util.stable_id("outline_doc", rel, first, last),
                doc_id=doc_id,
                path=rel,
                locator=locator,
                kind=kind,
                text=p.text,
                tokens=_docchunk.estimate_tokens(p.text),
                part_of=part_of,
                structure=structure,
                provenance=provenance,
                start_line=first,
                end_line=last,
            )
        )
    return out
