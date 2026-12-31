"""Кодирование текста в векторы: два вычислителя — процессор и видеокарта.

Зачем два вычислителя
    Кодирование — единственная часть работы RAGRAF, которая ускоряется на
    видеокарте. Замерено на RTX 5080: 1,06 мс на текст против 13,97 мс на
    процессоре через torch и 18,45 мс через ONNX (прежний стек). Ускорение
    13,2 раза против torch CPU и 17,4 раза против ONNX.

    При этом кодирование занимает до 94% времени стадии лексики и векторов,
    а эта стадия — до 94% времени быстрой переиндексации. То есть выигрыш
    от видеокарты заметен именно там, где он нужен: при правке кода в длинной
    сессии, когда индекс обновляется часто.

Почему переключатель, а не «всегда видеокарта»
    Видеокарта может быть занята другой задачей или недоступна (нет драйвера,
    нет библиотек). Тогда система обязана вернуться к процессору и СКАЗАТЬ об
    этом, а не упасть. Поэтому режим вычислителя — настройка, а состояние
    вычислителя видно снаружи.

ГЛАВНОЕ СВОЙСТВО, проверенное замером
    Векторы, посчитанные ONNX и torch, сопоставимы: близость 0,999997.
    Значит переключение вычислителя НЕ требует перекодирования существующего
    индекса. Это проверено вызовом (tools/check_vector_compat.py), а не
    предположено: иначе смешивание векторов разных вычислителей дало бы
    незаметное ухудшение поиска.

Чего здесь НЕТ
    * передачи самих векторов на видеокарту для поиска: замерено, что
      сравнение вектора с матрицей занимает 0,09 мс — это доли процента
      времени поиска, и передача данных дороже вычисления;
    * кеша моделей на видеопамяти между запусками: модель загружается при
      первом кодировании и живёт в процессе.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class ComputeStatus:
    """Состояние вычислителя кодирования.

    Показывается в интерфейсе администратора и в состоянии индекса: надо видеть,
    где считаются векторы и почему выбран этот путь.
    """

    backend: str                 # "torch-gpu" | "torch-cpu" | "onnx-cpu" | "none"
    device: str                  # "cuda:0" | "cpu" | ""
    available: bool
    reason: str = ""             # почему выбран именно этот путь
    gpu_name: str = ""
    ms_per_text: float | None = None
    gpu_free_mb: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "backend": self.backend,
            "device": self.device,
            "available": self.available,
            "reason": self.reason,
            "gpu_name": self.gpu_name,
            "ms_per_text": self.ms_per_text,
            "gpu_free_mb": self.gpu_free_mb,
            "uses_gpu": self.backend.endswith("gpu"),
        }


class GpuUnavailable(Exception):
    """Видеокарта недоступна: переходим к процессору, а не падаем."""


def probe_torch() -> tuple[bool, str, str, int | None]:
    """Проверить, годится ли torch для кодирования на видеокарте.

    Возвращает четвёрку: (годится, имя устройства, причина отказа, свободно МБ).

    Проверяется три вещи, каждая из которых уже встречалась на практике:
      * установлен ли torch;
      * видит ли он видеокарту (compute capability 12.0 у RTX 5080 требует
        свежей сборки, иначе появляется «no kernel image is available»);
      * работает ли РЕАЛЬНОЕ вычисление на этой архитектуре — наличие
        видеокарты ещё не значит, что в сборке есть нужные ядра.
    """
    try:
        import torch  # type: ignore
    except ImportError:
        return False, "", "torch не установлен", None

    try:
        if not torch.cuda.is_available():
            return False, "cpu", "torch не видит видеокарту", None
    except Exception as exc:
        return False, "", f"проверка CUDA не удалась: {type(exc).__name__}", None

    try:
        name = torch.cuda.get_device_name(0)
        # Пробное вычисление: именно здесь выясняется, есть ли ядра под
        # архитектуру карты. Наличие видеокарты этого не гарантирует.
        probe = torch.randn(64, 64, device="cuda")
        _ = probe @ probe
        torch.cuda.synchronize()
        free = None
        try:
            free_bytes, _total = torch.cuda.mem_get_info(0)
            free = int(free_bytes / 1024 / 1024)
        except Exception:
            free = None
        return True, "cuda:0", f"torch {torch.__version__}, {name}", free
    except Exception as exc:
        return (False, "", f"вычисление на видеокарте не работает: "
                           f"{type(exc).__name__}: {str(exc)[:120]}", None)


@dataclass
class TorchBackend:
    """Кодирование через библиотеку torch на заданном устройстве.

    Зачем отдельный класс, а не один вызов внутри Embedder: у вычислителей
    разный способ загрузки модели и разные параметры партии. Смешивать их в
    одном методе — значит получить ветвление, которое невозможно проверить.
    """

    model_name: str
    device: str
    batch_size: int = 128
    _model: Any = None
    _load_seconds: float = 0.0
    # Время последнего кодирования. Хранится, чтобы состояние вычислителя
    # показывало ФАКТИЧЕСКУЮ скорость, а не только выбранный путь: иначе
    # администратор не увидит, действительно ли карта помогает.
    last_seconds: float = 0.0

    def load(self) -> None:
        if self._model is not None:
            return
        import time

        try:
            from sentence_transformers import SentenceTransformer  # type: ignore
        except ImportError as exc:
            raise GpuUnavailable(
                "sentence-transformers не установлен: "
                "pip install sentence-transformers"
            ) from exc
        started = time.perf_counter()
        try:
            # Устройство задаётся ЯВНО. Это не формальность: без указания
            # библиотека сама выбирает видеокарту, если она есть, и тогда
            # «процессорный» замер тоже считается на видеокарте — на этом уже
            # была допущена ошибка измерения.
            self._model = SentenceTransformer(self.model_name, device=self.device)
        except Exception as exc:
            raise GpuUnavailable(
                f"модель '{self.model_name}' не загружена на {self.device}: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
        self._load_seconds = time.perf_counter() - started

    def encode(self, texts: list[str]) -> list[list[float]]:
        import time

        self.load()
        try:
            started = time.perf_counter()
            vectors = self._model.encode(
                texts,
                batch_size=self.batch_size,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
            # Синхронизация обязательна: без неё замер ловит только постановку
            # задачи в очередь, а не её выполнение, и скорость выглядит
            # завышенной в десятки раз.
            try:
                import torch  # type: ignore

                if self.device.startswith("cuda"):
                    torch.cuda.synchronize()
            except Exception:
                pass
            self.last_seconds = time.perf_counter() - started
        except Exception as exc:
            raise GpuUnavailable(
                f"кодирование на {self.device} не удалось: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
        return [[float(x) for x in row] for row in vectors]

    @property
    def load_seconds(self) -> float:
        return self._load_seconds


# ---------------------------------------------------------------------------
# Паритет бэкендов эмбеддера (идея embedding-backend-parity, 28.12.2026):
# канонический отпечаток бэкенда, метрики паритета (чистые функции), таблица
# подтверждённых пар в control.sqlite и правило допуска запроса/индексации.
# ---------------------------------------------------------------------------

#: Порог паритета бэкендов: минимальный косинус по одним и тем же текстам.
#: Из статей (идея): сборки llama.cpp 0.99934, CUDA/Vulkan 0.99988,
#: ONNX/torch 0.999997 — берём нижнюю границу 0.999.
PARITY_MIN_COSINE = 0.999

#: Таблица подтверждённых пар бэкендов: живёт в control.sqlite (состояние,
#: не документный слой и не индекс), в corpus_hash и digest качества не входит.
PARITY_DDL = """CREATE TABLE IF NOT EXISTS embedding_parity (
    a_backend TEXT NOT NULL,
    b_backend TEXT NOT NULL,
    model TEXT NOT NULL,
    min_cosine REAL NOT NULL,
    max_abs_diff REAL NOT NULL,
    top1_mismatch INTEGER NOT NULL,
    top6_mismatch INTEGER NOT NULL,
    texts INTEGER NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (a_backend, b_backend, model)
)"""


def backend_fingerprint(kind: str, device: str = "cpu", model: str = "",
                        detail: str = "") -> str:
    """Канонический отпечаток бэкенда эмбеддера: имя, сборка библиотеки, устройство.

    Детерминирован (от версий и устройства, без времени и случайности):
    `onnx|device=cpu|onnxruntime=1.30.0`,
    `torch|device=cuda:0|torch=2.11.0+cu128|cuda=12.8|gpu=<имя>` или
    `gguf|device=cpu|llama_cpp=0.3.38|manifest=<отпечаток манифеста>`.
    `model` в отпечаток не входит намеренно: он уже лежит в vec_meta.model;
    отпечаток отвечает на вопрос «какой вычислитель и какой его билд».
    `detail` — необязательная сборка GGUF-манифеста: квант, pooling и сборка
    llama.cpp меняют пространство векторов, и отпечаток обязан это различать.
    """
    name = str(kind or "").strip().lower() or "unknown"
    dev = str(device or "cpu").strip() or "cpu"
    parts = [name, f"device={dev}"]
    if name == "onnx":
        try:
            import onnxruntime  # type: ignore

            parts.append(f"onnxruntime={getattr(onnxruntime, '__version__', '?')}")
        except Exception:  # noqa: BLE001 — без библиотеки отпечаток всё равно свой
            parts.append("onnxruntime=?")
    elif name == "gguf":
        try:
            import llama_cpp  # type: ignore

            parts.append(f"llama_cpp={getattr(llama_cpp, '__version__', '?')}")
        except Exception:  # noqa: BLE001
            parts.append("llama_cpp=?")
        if detail:
            parts.append(f"manifest={detail}")
    elif name == "torch":
        try:
            import torch  # type: ignore

            parts.append(f"torch={getattr(torch, '__version__', '?')}")
            if dev.startswith("cuda"):
                version = getattr(getattr(torch, "version", None), "cuda", "") or "?"
                parts.append(f"cuda={version}")
                try:
                    index = int(dev.split(":", 1)[1]) if ":" in dev else 0
                    gpu = str(torch.cuda.get_device_name(index) or "").strip()
                    if gpu:
                        parts.append("gpu=" + gpu.replace("|", "/"))
                except Exception:  # noqa: BLE001 — имя карты не обязательно
                    pass
        except Exception:  # noqa: BLE001
            parts.append("torch=?")
    return "|".join(parts)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return dot / ((na ** 0.5) * (nb ** 0.5))


def parity_compare(vecs_a: list[list[float]], vecs_b: list[list[float]],
                   top_k: int = 6) -> dict[str, Any]:
    """Метрики паритета двух бэкендов на ОДНИХ И ТЕХ ЖЕ текстах.

    Возвращает {min_cosine, max_abs_diff, top1_mismatch, top6_mismatch,
    texts}: минимальный косинус по диагонали (вектор одного текста на двух
    бэкендах), максимальная |Δ| координат, число текстов, у которых ближайший
    сосед (top-1) или множество top-k соседей не совпали между бэкендами.
    Пустой вход — отказ с причиной (ZeroDivisionError не выдаётся за 1.0).
    """
    if not vecs_a or not vecs_b:
        return {"min_cosine": None, "max_abs_diff": None, "top1_mismatch": None,
                "top6_mismatch": None, "texts": 0,
                "reason": "нет векторов: сравнивать нечего"}
    if len(vecs_a) != len(vecs_b):
        return {"min_cosine": None, "max_abs_diff": None, "top1_mismatch": None,
                "top6_mismatch": None, "texts": 0,
                "reason": f"разное число векторов: {len(vecs_a)} и {len(vecs_b)}"}
    n = len(vecs_a)
    diagonals = []
    max_diff = 0.0
    for va, vb in zip(vecs_a, vecs_b):
        diagonals.append(_cosine(va, vb))
        for x, y in zip(va, vb):
            d = abs(float(x) - float(y))
            if d > max_diff:
                max_diff = d
    top1_mismatch = 0
    topk_mismatch = 0
    if n > 1:
        k = max(1, min(int(top_k), n - 1))
        for i in range(n):
            scores_a = [(_cosine(vecs_a[i], vecs_a[j]), -j) for j in range(n) if j != i]
            scores_b = [(_cosine(vecs_b[i], vecs_b[j]), -j) for j in range(n) if j != i]
            order_a = [j for _, j in sorted(scores_a, key=lambda x: (-x[0], -x[1]))]
            order_b = [j for _, j in sorted(scores_b, key=lambda x: (-x[0], -x[1]))]
            if order_a[0] != order_b[0]:
                top1_mismatch += 1
            if set(order_a[:k]) != set(order_b[:k]):
                topk_mismatch += 1
    return {
        "min_cosine": round(min(diagonals), 6),
        "max_abs_diff": round(max_diff, 6),
        "top1_mismatch": int(top1_mismatch),
        "top6_mismatch": int(topk_mismatch),
        "top_k": int(top_k),
        "texts": n,
        "reason": "",
    }


def _pair_keys(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a <= b else (b, a)


def parity_ensure(conn: Any) -> None:
    conn.execute(PARITY_DDL)
    conn.commit()


def parity_record(conn: Any, *, model: str, a_backend: str, b_backend: str,
                  min_cosine: float, max_abs_diff: float = 0.0,
                  top1_mismatch: int = 0, top6_mismatch: int = 0,
                  texts: int = 0, now: float | None = None) -> bool:
    """Записать подтверждённый (или измеренный) паритет пары бэкендов."""
    import time

    try:
        conn.execute(PARITY_DDL)
        left, right = _pair_keys(str(a_backend), str(b_backend))
        conn.execute(
            "INSERT OR REPLACE INTO embedding_parity(a_backend, b_backend, model,"
            " min_cosine, max_abs_diff, top1_mismatch, top6_mismatch, texts,"
            " created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (left, right, str(model or ""), float(min_cosine),
             float(max_abs_diff), int(top1_mismatch), int(top6_mismatch),
             int(texts), time.time() if now is None else float(now)))
        conn.commit()
        return True
    except Exception:  # noqa: BLE001 — запись паритета не должна ронять замер
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        return False


def parity_records(conn: Any, model: str = "") -> dict[tuple[str, str], dict]:
    """Записи паритета по модели (или все): {(a,b): {min_cosine, ...}}."""
    try:
        if model:
            rows = conn.execute(
                "SELECT a_backend, b_backend, model, min_cosine, max_abs_diff,"
                " top1_mismatch, top6_mismatch, texts, created_at FROM embedding_parity"
                " WHERE model = ?", (str(model),)).fetchall()
        else:
            rows = conn.execute(
                "SELECT a_backend, b_backend, model, min_cosine, max_abs_diff,"
                " top1_mismatch, top6_mismatch, texts, created_at FROM embedding_parity"
            ).fetchall()
    except Exception:  # noqa: BLE001 — таблицы нет: подтверждений нет
        return {}
    out: dict[tuple[str, str], dict] = {}
    for row in rows:
        if hasattr(row, "keys"):
            item = {key: row[key] for key in row.keys()}
        else:
            item = dict(zip(("a_backend", "b_backend", "model", "min_cosine",
                             "max_abs_diff", "top1_mismatch", "top6_mismatch",
                             "texts", "created_at"), row))
        key = _pair_keys(str(item.get("a_backend") or ""),
                         str(item.get("b_backend") or ""))
        out[key] = item
    return out


def parity_allows(query_fp: str, index_fps, records: dict,
                  threshold: float = PARITY_MIN_COSINE) -> tuple[bool, str]:
    """Можно ли применять вектор запроса к индексу с бэкендами `index_fps`.

    Правило (идея): не смешивать индекс и запросы с разными бэкендами без
    проверки. Индекс без отпечатков (старые векторы NULL) — можно; совпадение
    отпечатка — можно; иначе у КАЖДОГО бэкенда индекса должна быть запись
    паритета с `query_fp` не ниже порога. Пустая причина — просто «можно»;
    непустая при разрешении — примечание о подтверждённом паритете.
    """
    known = sorted({str(fp) for fp in (index_fps or []) if str(fp or "").strip()})
    q = str(query_fp or "").strip()
    if not known:
        return True, ""
    if not q:
        return True, ""
    if known == [q]:
        return True, ""
    notes: list[str] = []
    for other in known:
        if other == q:
            notes.append(f"{other}: совпадает")
            continue
        row = (records or {}).get(_pair_keys(q, other))
        if not row:
            return False, (
                f"вектор не применён: бэкенд запроса {q} не совпадает с индексом "
                f"{other}, паритет бэкендов не подтверждён (нет записи в "
                f"embedding_parity выше порога {threshold}; запустите "
                f"tools/bench_embedding_parity.py --record)")
        try:
            cosine = float(row.get("min_cosine") if isinstance(row, dict) else row)
        except (TypeError, ValueError):
            cosine = -1.0
        if cosine < float(threshold):
            return False, (
                f"вектор не применён: бэкенд запроса {q} не совпадает с индексом "
                f"{other}, записанный паритет min_cosine={cosine:.6f} ниже порога "
                f"{threshold}")
        notes.append(f"{other}: min_cosine={cosine:.6f}")
    return True, ("вектор запроса собран бэкендом " + q +
                  ", индекс другим бэкендом: паритет подтверждён ("
                  + "; ".join(notes) + ")")
