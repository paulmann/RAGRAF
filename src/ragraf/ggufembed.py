"""GGUF-эмбеддер через llama.cpp (llama-cpp-python).

Идея `gguf-embedder-manifest` (продолжение): контракт манифеста уже был, теперь
есть сам бэкенд. Модель GGUF читается llama-cpp-python; манифест артефакта
строится из настоящего файла (`ggufmanifest.read_gguf_info`) и проверяется
против него (`verify_artifact`) — квант, размерность, окно, токенизатор и
SHA-256 не объявляются на слово.

Почему отдельный модуль, а не ветка в Embedder: у вычислителей разная загрузка
модели и разный смысл настроек. Здесь же живёт единая точка «какая модель
считается текущей» (`effective_model_name`): у GGUF-бэкенда имя для `vec_meta`
включает квант и отпечаток манифеста, иначе ONNX-векторы переиспользовались бы
под видом GGUF-векторов.

Граница: модель не дообучается и не скачивается автоматически; путь задаётся
настройкой `gguf_model_path`, окружением `RAGRAF_GGUF_MODEL` или единственным
`.gguf` в каталоге кэша. Отсутствие `llama_cpp`, модели или расхождение
манифеста — отказ с причиной, а не тихая подмена ONNX.
"""

from __future__ import annotations

import hashlib
import math
import os
import threading
import time
from functools import lru_cache
from pathlib import Path

from . import ggufmanifest as gm

#: Допустимые pooling и виды проекции (те же, что в контракте манифеста).
POOLINGS = gm.POOLINGS
PROJECTIONS = gm.PROJECTIONS

#: Метка «роль-метки не добавляются»: validate() требует непустые строки.
NO_ROLE_LABEL = "(none)"

#: SHA-256 пустого файла: projection_sha256, когда отдельной головы нет.
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()

#: Подкаталог кэша GGUF-моделей внутри общего кэша RAGRAF.
CACHE_SUBDIR = "gguf"

#: Кэш манифестов в процессе: (путь, размер, mtime, настройки) → манифест.
_MANIFEST_CACHE: dict[tuple, dict] = {}
_MANIFEST_LOCK = threading.Lock()

#: Одна загруженная GGUF-модель на процесс. llama-cpp-python 0.3.38 на
#: Windows роняет процесс при втором Llama в том же процессе (проверено:
#: индексер и фасад с одной моделью давали GGML_ASSERT в gemm). Поэтому
#: экземпляр делится между Embedder'ами, как fastembed-модель в embeddings._MODELS.
_BACKENDS: dict[tuple, "GGUFBackend"] = {}
_BACKENDS_LOCK = threading.Lock()


def _gpu_offload_flag() -> bool:
    """Флаг llama.cpp: собрана ли библиотека с выгрузкой слоёв на GPU."""
    try:
        from llama_cpp import llama_cpp as _lc
        fn = getattr(_lc, "llama_supports_gpu_offload", None)
        return bool(fn()) if callable(fn) else False
    except Exception:  # noqa: BLE001 — нет рантайма: GPU недоступен
        return False


@lru_cache(maxsize=4)
def _gpu_runtime_cached(module_file: str, version: str) -> str:
    _ = version
    if not module_file:
        return "gpu" if _gpu_offload_flag() else "cpu"
    pkg = Path(module_file).resolve().parent
    try:
        names = " ".join(
            p.name.lower() for p in pkg.rglob("*")
            if p.suffix.lower() in {".dll", ".so", ".dylib"}
        )
    except Exception:  # noqa: BLE001 — каталог недоступен: остаётся флаг
        names = ""
    if "vulkan" in names:
        return "vulkan"
    if "cuda" in names:
        return "cuda"
    if "metal" in names:
        return "metal"
    if "hip" in names or "rocm" in names:
        return "hip"
    return "gpu" if _gpu_offload_flag() else "cpu"


def gpu_runtime() -> str:
    """Вид установленной сборки llama.cpp: `cpu` / `vulkan` / `cuda` / ...

    Определяется по файлам пакета и флагу `llama_supports_gpu_offload`, без
    загрузки модели. Нужен, чтобы CPU-сборка не выдавалась за GPU при
    `gguf_n_gpu_layers > 0`, а Vulkan не назывался CUDA в отпечатке и статусе.
    """
    try:
        import llama_cpp
        file = str(getattr(llama_cpp, "__file__", "") or "")
        version = str(getattr(llama_cpp, "__version__", "") or "")
    except Exception:  # noqa: BLE001 — рантайма нет: честный CPU
        return "cpu"
    return _gpu_runtime_cached(file, version)


def effective_device(n_gpu_layers: int) -> str:
    """Фактическое устройство GGUF: `cpu`, если слоёв 0 или сборка без GPU."""
    if int(n_gpu_layers or 0) <= 0:
        return "cpu"
    return gpu_runtime()


def _model_path_for_values(current: dict, config_path: str | Path | None = None) -> tuple[Path | None, str]:
    """Найти модель по текущим значениям/окружению/кэшу без загрузки llama.cpp."""
    cur = dict(current or {})
    raw = str(cur.get("gguf_model_path") or "").strip()
    if not raw:
        raw = os.environ.get("RAGRAF_GGUF_MODEL", "").strip()
    if raw:
        path = Path(os.path.expandvars(raw)).expanduser()
        if not path.is_absolute():
            base = Path(config_path).parent if config_path else Path.cwd()
            path = (base / path).resolve()
        if path.is_file():
            return path, ""
        return None, f"файл модели не найден: {path}"
    folder = cache_dir()
    candidates = sorted(p for p in folder.glob("*.gguf") if p.is_file()) if folder.is_dir() else []
    if len(candidates) == 1:
        return candidates[0], ""
    if len(candidates) > 1:
        return candidates[0], f"в кэше несколько моделей ({len(candidates)}): выбрана первая"
    return None, f"в кэше нет .gguf: {folder}"


def _torch_gpu_info() -> tuple[bool, str]:
    try:
        import torch  # type: ignore

        if torch.cuda.is_available():
            return True, str(torch.cuda.get_device_name(0) or "")
    except Exception:  # noqa: BLE001 — torch не обязателен для GGUF
        pass
    return False, ""


def optimal_settings(current: dict | None = None,
                     config_path: str | Path | None = None) -> dict:
    """Оптимальные настройки вычислителя для этой машины (кнопка GUI).

    Не загружает модель: проверяет рантайм, фактическую GPU-сборку и наличие
    файла. Возвращает значения для формы (применяются кнопкой «Сохранить»),
    обнаруженные факты и причину, если GGUF недоступен. `use_gpu` относится к
    torch-пути; для GGUF решает `gguf_n_gpu_layers`.
    """
    cur = dict(current or {})
    runtime = runtime_info()
    gpu = gpu_runtime()
    model_path, model_note = _model_path_for_values(cur, config_path)
    torch_cuda, torch_name = _torch_gpu_info()
    available = bool(runtime.get("available") and model_path and model_path.is_file())
    try:
        from . import settings as settings_mod
        defaults = settings_mod.DEFAULTS
    except Exception:  # noqa: BLE001 — без settings остаются проверенные умолчания
        defaults = {}
    gpu_layers = 99 if gpu != "cpu" else 0
    values = {
        "use_gpu": bool(torch_cuda),
        "gpu_min_texts": int(defaults.get("gpu_min_texts", 1800) or 1800),
        "gpu_batch_size": int(defaults.get("gpu_batch_size", 128) or 128),
        "gguf_enabled": available,
        "gguf_model_path": str(model_path) if model_path else "",
        "gguf_llama_build": "",
        "gguf_pooling": "mean",
        "gguf_role_prefixes": False,
        "gguf_projection": "none",
        "gguf_projection_path": "",
        "gguf_n_threads": 0,
        "gguf_n_gpu_layers": gpu_layers,
    }
    llama = runtime.get("llama_cpp") or {}
    detected = {
        "available": available,
        "gpu_runtime": gpu,
        "gpu_name": torch_name,
        "gpu_layers": gpu_layers,
        "threads": int(os.cpu_count() or 1),
        "torch_cuda": bool(torch_cuda),
        "model_path": str(model_path) if model_path else "",
        "model_available": bool(model_path and model_path.is_file()),
        "model_note": model_note,
        "runtime": {
            "llama_cpp": llama,
            "gguf": runtime.get("gguf") or {},
            "available": bool(runtime.get("available")),
        },
        "reason": (
            "" if available else
            ("llama-cpp-python не установлен" if not runtime.get("available")
             else "GGUF-модель не найдена")
        ),
    }
    return {"ok": True, "values": values, "detected": detected}


def get_backend(cfg, manifest: dict, model_path: Path) -> "GGUFBackend":
    """Совместно используемый GGUFBackend для одинаковых настроек модели."""
    key = (
        str(model_path),
        str(manifest.get("gguf_sha256") or ""),
        str(manifest.get("pooling_query") or "mean"),
        int(getattr(cfg.embedding, "gguf_n_threads", 0) or 0),
        int(getattr(cfg.embedding, "gguf_n_gpu_layers", 0) or 0),
        int(getattr(cfg.embedding, "batch_size", 64) or 64),
        bool(getattr(cfg.embedding, "gguf_role_prefixes", False)),
    )
    with _BACKENDS_LOCK:
        backend = _BACKENDS.get(key)
        if backend is None:
            backend = GGUFBackend(cfg, manifest, model_path)
            _BACKENDS[key] = backend
        return backend


class GGUFError(Exception):
    """GGUF-эмбеддер неприменим: причина названа словами."""


def cache_dir() -> Path:
    """Каталог кэша GGUF-моделей: `~/.ragraf/models/gguf` или RAGRAF_MODEL_CACHE."""
    override = os.environ.get("RAGRAF_MODEL_CACHE")
    base = Path(override) if override else (Path.home() / ".ragraf" / "models")
    return base / CACHE_SUBDIR


def resolve_model_path(cfg) -> Path:
    """Путь к GGUF-модели: настройка, затем окружение, затем единственный .gguf в кэше."""
    raw = str(getattr(cfg.embedding, "gguf_model_path", "") or "").strip()
    if not raw:
        raw = os.environ.get("RAGRAF_GGUF_MODEL", "").strip()
    if raw:
        path = Path(os.path.expandvars(raw)).expanduser()
        if not path.is_absolute():
            config_path = Path(str(getattr(cfg, "config_path", "") or ""))
            base = config_path.parent if str(config_path) not in ("", ".") else Path.cwd()
            path = (base / path).resolve()
        return path
    folder = cache_dir()
    candidates = sorted(p for p in folder.glob("*.gguf") if p.is_file()) if folder.is_dir() else []
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise GGUFError(
            "GGUF-модель не задана: укажите embedding.gguf_model_path, "
            f"переменную RAGRAF_GGUF_MODEL или положите .gguf в {folder}"
        )
    names = ", ".join(p.name for p in candidates[:4])
    raise GGUFError(
        f"в кэше {folder} несколько .gguf ({len(candidates)}: {names}) — "
        "укажите embedding.gguf_model_path"
    )


def runtime_info() -> dict:
    """Что из GGUF-рантайма доступно: gguf-пакет и llama-cpp-python."""
    info = gm.runtime()
    llama = info.get("modules", {}).get("llama_cpp") or {}
    return {
        "gguf": info.get("modules", {}).get("gguf") or {},
        "llama_cpp": llama,
        "available": bool(llama.get("available")),
        "missing": info.get("missing") or [],
    }


def llama_build_for(cfg=None) -> str:
    """Строка сборки llama.cpp для манифеста: настройка или версия llama-cpp-python."""
    if cfg is not None:
        raw = str(getattr(cfg.embedding, "gguf_llama_build", "") or "").strip()
        if raw:
            return raw
    try:
        import llama_cpp  # type: ignore

        version = str(getattr(llama_cpp, "__version__", "?") or "?")
    except Exception:  # noqa: BLE001 — отсутствие рантайма не повод выдумывать число
        version = "?"
    return f"llama_cpp-{version}"


def _resolve_projection_path(cfg, raw: str) -> Path:
    path = Path(os.path.expandvars(raw)).expanduser()
    if not path.is_absolute():
        config_path = Path(str(getattr(cfg, "config_path", "") or ""))
        base = config_path.parent if str(config_path) not in ("", ".") else Path.cwd()
        path = (base / path).resolve()
    return path


def manifest_for_config(cfg) -> dict:
    """Манифест GGUF-эмбеддера по конфигурации и настоящему файлу.

    Кэшируется в процессе по отпечатку файла и настройкам: SHA-256 126-МБ
    модели не считается на каждый вызов. Расхождение настроек с артефактом
    (размерность, квант, окно) — `GGUFError`, а не молчаливое продолжение.
    """
    emb = cfg.embedding
    path = resolve_model_path(cfg)
    if not path.is_file():
        raise GGUFError(f"файл GGUF-модели не найден: {path}")
    try:
        stat = path.stat()
    except OSError as exc:
        raise GGUFError(f"файл GGUF-модели не прочитан: {type(exc).__name__}: {exc}") from exc
    pooling = str(getattr(emb, "gguf_pooling", "mean") or "mean").strip().lower()
    if pooling not in POOLINGS:
        raise GGUFError(f"gguf_pooling={pooling!r}: допустимо {', '.join(POOLINGS)}")
    projection = str(getattr(emb, "gguf_projection", "none") or "none").strip().lower()
    if projection not in PROJECTIONS:
        raise GGUFError(f"gguf_projection={projection!r}: допустимо {', '.join(PROJECTIONS)}")
    role_prefixes = bool(getattr(emb, "gguf_role_prefixes", False))
    projection_path = ""
    proj_stat: tuple[int, int] | None = None
    if projection == "external":
        raw_proj = str(getattr(emb, "gguf_projection_path", "") or "").strip()
        if not raw_proj:
            raise GGUFError("gguf_projection=external, но gguf_projection_path не задан")
        proj_path = _resolve_projection_path(cfg, raw_proj)
        if not proj_path.is_file():
            raise GGUFError(f"файл projection head не найден: {proj_path}")
        try:
            proj_stat = (proj_path.stat().st_size, proj_path.stat().st_mtime_ns)
        except OSError:
            proj_stat = None
        projection_path = str(proj_path)
    build = llama_build_for(cfg)
    key = (
        str(path),
        int(stat.st_size),
        int(stat.st_mtime_ns),
        int(getattr(emb, "dim", 0) or 0),
        pooling,
        role_prefixes,
        projection,
        projection_path,
        proj_stat,
        build,
    )
    with _MANIFEST_LOCK:
        cached = _MANIFEST_CACHE.get(key)
    if cached is not None:
        return dict(cached)
    info = gm.read_gguf_info(path)
    if not info.get("ok"):
        raise GGUFError(f"GGUF-модель не прочитана: {info.get('error') or 'причина не названа'}")
    dim_cfg = int(getattr(emb, "dim", 0) or 0)
    if info.get("dim") != dim_cfg:
        raise GGUFError(
            f"GGUF-модель отдаёт {info.get('dim')} измерений, конфигурация ожидает {dim_cfg}"
        )
    window = info.get("window")
    if not isinstance(window, int) or window <= 0:
        raise GGUFError("в GGUF нет положительного окна контекста")
    labels = (
        {"query": "[Q]", "doc": "[D]"}
        if role_prefixes
        else {"query": NO_ROLE_LABEL, "doc": NO_ROLE_LABEL}
    )
    projection_sha = EMPTY_SHA256
    if projection_path:
        projection_sha = gm.sha256_file(projection_path)
        if not projection_sha:
            raise GGUFError(f"projection head не прочитан: {projection_path}")
    manifest = {
        "schema": gm.SCHEMA,
        "model": str(info.get("model") or path.stem),
        "gguf_sha256": str(info.get("sha256") or ""),
        "projection_sha256": projection_sha,
        "llama_build": build,
        "tokenizer": str(info.get("tokenizer") or ""),
        "special_tokens": list(info.get("special_tokens") or []),
        "role_labels": labels,
        "pooling_query": pooling,
        "pooling_doc": pooling,
        "projection": projection,
        "window": int(window),
        "dim": int(info.get("dim") or 0),
        "quant": str(info.get("quant") or ""),
    }
    problems = gm.validate(manifest)
    if problems:
        raise GGUFError(
            "манифест GGUF-модели не прошёл контракт: " + "; ".join(problems[:6])
        )
    check = gm.verify_artifact(manifest, path, projection_path)
    if not check.get("ok"):
        raise GGUFError(gm.artifact_refusal(check))
    with _MANIFEST_LOCK:
        _MANIFEST_CACHE[key] = dict(manifest)
    return manifest


def effective_model_name(cfg) -> str:
    """Имя модели для `vec_meta`: у GGUF — с квантом и отпечатком манифеста.

    Без суффикса ONNX-векторы переиспользовались бы под видом GGUF-векторов:
    `reuse_index` ищет по `vec_meta.model`. Отпечаток меняется от кванта,
    сборки llama.cpp, pooling, роль-меток и projection — значит смена любого
    из них даёт новое пространство векторов и требует переиндексации.
    """
    base = str(cfg.embedding.model)
    if not bool(getattr(cfg.embedding, "gguf_enabled", False)):
        return base
    try:
        manifest = manifest_for_config(cfg)
        fp = gm.fingerprint(manifest)
        return f"{base}#gguf:{manifest.get('quant', '?')}:{fp[:16]}"
    except GGUFError:
        return f"{base}#gguf"


class GGUFBackend:
    """Кодирование текстов GGUF-моделью через llama-cpp-python.

    Один экземпляр на Embedder (и на процесс — модель тянет память). Векторы
    L2-нормируются здесь, как их отдаёт fastembed: контракт вывода и проверка
    дрейфа ожидают норму около 1.0. Длинный вход llama.cpp обрезает по окну
    (`truncate=True`), пустой заменяется пробелом — иначе нативный код может
    упасть на вырожденном батче.
    """

    def __init__(self, cfg, manifest: dict, model_path: Path) -> None:
        self.cfg = cfg
        self.manifest = dict(manifest)
        self.model_path = Path(model_path)
        self.expected_dim = int(manifest.get("dim") or getattr(cfg.embedding, "dim", 0) or 0)
        self.pooling = str(manifest.get("pooling_query") or "mean").lower()
        self.role_prefixes = bool(getattr(cfg.embedding, "gguf_role_prefixes", False))
        self.labels = dict(manifest.get("role_labels") or {})
        self.n_threads = int(getattr(cfg.embedding, "gguf_n_threads", 0) or 0) or None
        self.requested_n_gpu_layers = max(
            0, int(getattr(cfg.embedding, "gguf_n_gpu_layers", 0) or 0)
        )
        self.device = effective_device(self.requested_n_gpu_layers)
        # CPU-сборка llama.cpp игнорирует n_gpu_layers>0 молча; передаём 0,
        # чтобы настройка не выдавала CPU за GPU и отпечаток был правдивым.
        self.n_gpu_layers = (
            self.requested_n_gpu_layers if self.device != "cpu" else 0
        )
        self.gpu_requested = self.requested_n_gpu_layers > 0
        self.n_ctx = int(manifest.get("window") or 0) or None
        n_ctx = int(self.n_ctx or 512)
        # n_ctx меньше 512 (у BERT-моделей context_length бывает 511) роняет
        # нативный llama.cpp на gemm; выравниваем вверх до кратного 32.
        if n_ctx % 32:
            n_ctx = ((n_ctx + 31) // 32) * 32
        self.n_ctx_effective = max(32, n_ctx)
        # Запас под BOS/EOS и возможный переполняющий токен: длинный вход
        # llama-cpp-python 0.3.38 не обрезает сам (GGML_ASSERT при >n_ctx).
        self.max_tokens = max(16, self.n_ctx_effective - 4)
        self.batch_size = max(1, int(getattr(cfg.embedding, "batch_size", 64) or 64))
        self.last_seconds = 0.0
        self.load_seconds = 0.0
        self._llm = None

    def load(self) -> None:
        if self._llm is not None:
            return
        try:
            import llama_cpp  # type: ignore
        except Exception as exc:  # noqa: BLE001 — отсутствие рантайма это причина
            raise GGUFError(
                f"llama-cpp-python недоступен: {type(exc).__name__}: {exc}"
            ) from exc
        pooling_map = {
            "none": int(getattr(llama_cpp, "LLAMA_POOLING_TYPE_NONE", 0)),
            "mean": int(getattr(llama_cpp, "LLAMA_POOLING_TYPE_MEAN", 1)),
            "cls": int(getattr(llama_cpp, "LLAMA_POOLING_TYPE_CLS", 2)),
            "last": int(getattr(llama_cpp, "LLAMA_POOLING_TYPE_LAST", 3)),
        }
        started = time.perf_counter()
        try:
            self._llm = llama_cpp.Llama(
                model_path=str(self.model_path),
                embedding=True,
                n_ctx=self.n_ctx_effective,
                n_threads=self.n_threads,
                n_gpu_layers=self.n_gpu_layers,
                pooling_type=pooling_map.get(self.pooling, pooling_map["mean"]),
                verbose=False,
            )
        except Exception as exc:  # noqa: BLE001 — загрузка модели не удалась
            raise GGUFError(
                f"GGUF-модель '{self.model_path}' не загружена: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
        self.load_seconds = time.perf_counter() - started

    def _prefix(self, role: str) -> str:
        if not self.role_prefixes:
            return ""
        label = str(self.labels.get("query" if role == "query" else "doc") or "")
        if not label or label == NO_ROLE_LABEL:
            return ""
        return label + " "

    def encode(self, texts: list[str], role: str = "doc") -> list[list[float]]:
        if not texts:
            return []
        self.load()
        prefix = self._prefix(role)
        inputs: list[str] = []
        try:
            for text in texts:
                value = "" if text is None else str(text)
                if not value.strip():
                    value = " "
                value = prefix + value
                tokens = self._llm.tokenize(value.encode("utf-8"), add_bos=True)
                if len(tokens) > self.max_tokens:
                    value = self._llm.detokenize(tokens[: self.max_tokens]).decode(
                        "utf-8", errors="ignore"
                    )
                    if not value.strip():
                        value = " "
                inputs.append(value)
        except Exception as exc:  # noqa: BLE001 — токенизация не удалась
            raise GGUFError(
                f"токенизация GGUF-моделью не удалась: {type(exc).__name__}: {exc}"
            ) from exc
        started = time.perf_counter()
        out: list[list[float]] = []
        try:
            for start in range(0, len(inputs), self.batch_size):
                part = inputs[start : start + self.batch_size]
                vectors = self._llm.embed(part)
                for vec in vectors:
                    if len(vec) != self.expected_dim:
                        raise GGUFError(
                            f"GGUF-модель вернула {len(vec)} измерений, ожидалось "
                            f"{self.expected_dim}"
                        )
                    norm = math.sqrt(sum(float(x) * float(x) for x in vec))
                    if norm <= 1e-12:
                        raise GGUFError("GGUF-модель вернула нулевой вектор")
                    out.append([float(x) / norm for x in vec])
        except GGUFError:
            raise
        except Exception as exc:  # noqa: BLE001 — сбой рантайма называется
            raise GGUFError(
                f"кодирование GGUF-моделью не удалось: {type(exc).__name__}: {exc}"
            ) from exc
        self.last_seconds = time.perf_counter() - started
        return out
