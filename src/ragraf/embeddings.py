"""Локальные эмбеддинги без torch (ONNX через fastembed).

Модель релиза 1: sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 (384),
решение заказчика.

Слой изолирован: при отсутствии модели/библиотеки векторная часть отключается,
лексический поиск продолжает работать (архитектура §15 — «не скачалась модель»).

О сертификатах: в сети с MITM-прокси (корпоративный SSL-инспектор) стандартный
модуль ssl не находит корневой сертификат, и загрузка модели падает с
CERTIFICATE_VERIFY_FAILED. Здесь подключается системное хранилище сертификатов
Windows (truststore) — проверка подлинности НЕ ослабляется.
"""

from __future__ import annotations

import threading
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from .compute import ComputeStatus
from .config import ProjectConfig

#: Модели, уже поднятые в ЭТОМ процессе: ключ — (имя модели, каталог кэша).
#:
#: Зачем общий кэш. Замер 11.12.2026 (задание много-корпусного режима, §2):
#: первый поиск по корпусу стоил 0,85–1,5 с и +550 МБ, потому что
#: `Facade.__init__` создаёт `Embedder`, а `Embedder` поднимал СВОЮ
#: `TextEmbedding` на каждый экземпляр. Десять корпусов давали десять моделей
#: (2,2 ГБ), восемь потоков — 6,9 ГБ. Модель неизменна после загрузки, поэтому
#: она одна на процесс, а не одна на фасад.
#:
#: Ключ включает каталог кэша: `RAGRAF_MODEL_CACHE` переопределяет его, и две
#: модели из разных каталогов — разные объекты (иначе первая затёрла бы выбор
#: второй). `allow_download` в ключ НЕ входит: он решает, можно ли создавать
#: модель, а не какую именно.
_MODELS: dict[tuple[str, str], object] = {}
_MODELS_LOCK = threading.Lock()

#: Незавершённые загрузки: ключ → событие «модель готова».
#:
#: Без этого гонка старта давала СТОЛЬКО моделей, сколько потоков её просят:
#: каждый видел пустой словарь и создавал свою (замер в проверке: четыре
#: потока — четыре модели, то есть те же 4 × 550 МБ, ради устранения которых
#: этап и делался). Держать один замок на всю загрузку нельзя: она тянет
#: сотни мегабайт из сети, и остальные корпуса ждали бы её в блокировке.
#: Поэтому строит ОДИН поток, остальные ждут события и получают готовую модель.
_LOADING: dict[tuple[str, str], threading.Event] = {}

#: Предел ожидания чужой загрузки: после него поток пробует сам, а не висит.
_LOADING_WAIT_SEC = 600.0


def _use_system_trust_store() -> bool:
    """Подключить системное хранилище сертификатов (Windows) для HTTPS.

    Зачем: в сети с SSL-инспекцией стандартный ssl-модуль Python не видит корневой
    сертификат, и загрузка модели падает с CERTIFICATE_VERIFY_FAILED.
    Модуль truststore берёт корни из хранилища ОС — проверка подлинности при этом
    сохраняется полностью (не подменяется на unverified-контекст).
    """
    try:
        import truststore  # type: ignore

        truststore.inject_into_ssl()
        return True
    except Exception:
        return False


class EmbeddingUnavailable(Exception):
    """Модель или библиотека недоступны. Не ошибка сборки: векторный слой опционален."""


@dataclass
class EmbeddingStatus:
    available: bool
    model: str
    dim: int
    reason: str | None = None


class Embedder:
    """Обёртка над fastembed с ленивой загрузкой модели.

    allow_download=False (по умолчанию для операций ЧТЕНИЯ): модель берётся только из
    кэша. Операции поиска не должны инициировать загрузку — иначе обычный запрос
    агента неожиданно тянет сотни мегабайт из сети.
    """

    def __init__(self, cfg: ProjectConfig, *, allow_download: bool = False) -> None:
        self.cfg = cfg
        self.model_name = cfg.embedding.model
        self.dim = cfg.embedding.dim
        self.allow_download = allow_download
        self._model = None
        self._reason: str | None = None
        # Вычислитель определяется лениво, при первом кодировании: тогда
        # операции чтения, которым векторы не нужны, не тратят время на
        # проверку видеокарты и загрузку библиотек.
        self._backend_name: str = ""
        self._backend = None
        self._compute_status = None
        # embedding-backend-parity: отпечаток бэкенда, которым собран
        # последний вектор (каноническая строка compute.backend_fingerprint).
        self.last_backend_fingerprint: str = ""
        # --- GGUF-эмбеддер (llama.cpp) ---
        # Включённый бэкенд строит манифест по настоящему .gguf-файлу и
        # получает собственное имя модели: `reuse_index` и vec_meta не должны
        # смешивать его векторы с ONNX/torch-векторами.
        self.gguf_enabled = bool(getattr(cfg.embedding, "gguf_enabled", False))
        self.gguf_manifest: dict = {}
        self.gguf_error: str = ""
        self._gguf_backend = None
        if self.gguf_enabled:
            self.model_name = f"{cfg.embedding.model}#gguf"
            try:
                from . import ggufembed

                self.gguf_manifest = ggufembed.manifest_for_config(cfg)
                self.model_name = ggufembed.effective_model_name(cfg)
            except Exception as exc:  # noqa: BLE001 — причина отказа, а не падение
                self.gguf_error = str(exc) or type(exc).__name__

    @property
    def cache_dir(self) -> Path:
        """Общий кэш моделей: не дублируется в каждом корпусе.

        Путь: <домашний каталог>/.ragraf/models (переопределяется RAGRAF_MODEL_CACHE).
        """
        import os

        override = os.environ.get("RAGRAF_MODEL_CACHE")
        base = Path(override) if override else (Path.home() / ".ragraf" / "models")
        base.mkdir(parents=True, exist_ok=True)
        return base

    def cached(self) -> bool:
        """Есть ли модель в кэше (без обращения к сети)."""
        import os

        if self.gguf_enabled:
            try:
                from . import ggufembed

                return ggufembed.resolve_model_path(self.cfg).is_file()
            except Exception:  # noqa: BLE001 — нет модели/пути — значит не в кэше
                return False
        if os.environ.get("RAGRAF_MODEL_CACHE_FORCE"):
            return True
        slug = self.model_name.replace("/", "--")
        needle = slug.split("--")[-1].lower()
        try:
            for entry in self.cache_dir.iterdir():
                if entry.is_dir() and needle[:18] in entry.name.lower():
                    return True
        except OSError:
            return False
        return False

    # ---- состояние ----

    def status(self) -> EmbeddingStatus:
        if self.gguf_enabled:
            reason = self._gguf_unavailable_reason()
            if reason:
                self._reason = reason
                return EmbeddingStatus(False, self.model_name, self.dim, reason)
            return EmbeddingStatus(True, self.model_name, self.dim)
        if self._model is not None:
            return EmbeddingStatus(True, self.model_name, self.dim)
        try:
            self._load()
            return EmbeddingStatus(True, self.model_name, self.dim)
        except EmbeddingUnavailable as exc:
            self._reason = str(exc)
            return EmbeddingStatus(False, self.model_name, self.dim, str(exc))

    def _gguf_unavailable_reason(self) -> str:
        """Почему GGUF-бэкенд сейчас не может кодировать; пусто — может."""
        if self.gguf_error:
            return self.gguf_error
        if not self.gguf_manifest:
            return "GGUF-манифест не построен"
        try:
            from . import ggufembed

            info = ggufembed.runtime_info()
            if not info.get("available"):
                llama = info.get("llama_cpp") or {}
                return "llama-cpp-python недоступен: " + str(
                    llama.get("error") or "модуль не установлен"
                )
            path = ggufembed.resolve_model_path(self.cfg)
            if not path.is_file():
                return f"файл GGUF-модели не найден: {path}"
        except Exception as exc:  # noqa: BLE001 — причина словами важнее типа
            return str(exc) or type(exc).__name__
        return ""

    def artifact_sha256(self) -> str:
        """SHA-256 артефакта модели: у GGUF — из манифеста, иначе пусто."""
        if self.gguf_enabled:
            return str(self.gguf_manifest.get("gguf_sha256") or "")
        return ""

    def available(self) -> bool:
        return self.status().available

    # ---- загрузка ----

    def _model_key(self) -> tuple[str, str]:
        """Ключ общего кэша процесса: имя модели и каталог, откуда она взята."""
        return (self.model_name, str(self.cache_dir))

    def _load(self):
        if self._model is not None:
            return self._model
        key = self._model_key()
        # Цикл вместо двух вложенных веток: после пробуждения состояние могло
        # измениться (модель появилась, владелец упал, идёт другой владелец),
        # и решение принимается заново по факту, а не по догадке.
        while True:
            with _MODELS_LOCK:
                shared = _MODELS.get(key)
                if shared is not None:
                    self._model = shared
                    return shared
                pending = _LOADING.get(key)
                owner = pending is None
                if owner:
                    pending = threading.Event()
                    _LOADING[key] = pending
            if owner:
                try:
                    return self._build_and_publish(key)
                finally:
                    # Событие снимается ВСЕГДА и только СВОИМ владельцем:
                    # отказ не должен оставлять ожидающих в вечном ожидании,
                    # а чужая отметка не должна сниматься чужой рукой.
                    with _MODELS_LOCK:
                        if _LOADING.get(key) is pending:
                            _LOADING.pop(key, None)
                    pending.set()
            pending.wait(timeout=_LOADING_WAIT_SEC)

    def _build_and_publish(self, key: tuple[str, str]):
        """Создать модель, проверить размерность и опубликовать в общем кэше."""
        self._model = None
        if not self.allow_download and not self.cached():
            raise EmbeddingUnavailable(
                f"модель '{self.model_name}' нет в кэше {self.cache_dir}; "
                "операции чтения не скачивают модели — запустите индексацию с --vectors"
            )
        try:
            from fastembed import TextEmbedding  # type: ignore
        except Exception as exc:
            raise EmbeddingUnavailable(f"fastembed недоступен: {type(exc).__name__}") from exc
        _use_system_trust_store()
        try:
            model = TextEmbedding(
                model_name=self.model_name, cache_dir=str(self.cache_dir)
            )
        except Exception as exc:
            raise EmbeddingUnavailable(
                f"модель '{self.model_name}' не загружена: {type(exc).__name__}: {exc}"
            ) from exc
        # Проверка размерности — иначе схема vec0 окажется несовместимой.
        # Выполняется ОДИН раз, до попадания в общий кэш: модель, отдавшая не ту
        # размерность, не должна достаться следующему экземпляру.
        probe = next(iter(model.embed(["проверка размерности"])))
        got = len(probe)
        if got != self.dim:
            raise EmbeddingUnavailable(
                f"модель отдаёт {got} измерений, конфигурация ожидает {self.dim}"
            )
        # Ошибка загрузки выше НЕ кэшируется: иначе один сетевой сбой ломал бы
        # процесс навсегда. В словарь попадает только проверенная модель.
        with _MODELS_LOCK:
            winner = _MODELS.get(key)
            if winner is None:
                _MODELS[key] = model
                winner = model
        self._model = winner
        return winner

    def shared_with_process(self) -> bool:
        """Держит ли экземпляр ровно ту модель, что лежит в общем кэше процесса.

        Отвечает по факту, а не по намерению: сверяется тождество объектов под
        ключом этого экземпляра. Нужен проверкам — «одна модель на процесс»
        должно быть наблюдаемым свойством, а не обещанием в docstring.
        """
        if self._model is None:
            return False
        with _MODELS_LOCK:
            return _MODELS.get(self._model_key()) is self._model

    # ---- кодирование ----

    def embed(self, texts: list[str], role: str = "doc") -> list[list[float]]:
        """Кодировать тексты в векторы.

        Выбор вычислителя происходит здесь, один раз на процесс, и учитывает
        ОБЪЁМ работы:

          * если текстов мало (меньше порога окупаемости), считается на
            процессоре: разовая подготовка видеокарты (15 с) дороже выигрыша;
          * если текстов много — на видеокарте: она в 70 раз быстрее на самом
            кодировании, и подготовка окупается;
          * если видеокарта недоступна — процессор с записью причины.

        Почему порог, а не «всегда видеокарта». Замерено: подготовка видеокарты
        под архитектуру sm_120 занимает 15 с, а кодирование — 0,35 мс на текст.
        На корпусе из 300 чанков выигрыш (0,3 с) меньше платы (15 с),
        то есть видеокарта была бы ВРЕДНА. Поэтому решение зависит от объёма.

        `role` (`doc`|`query`) нужен GGUF-бэкенду, если включены роль-метки:
        у ONNX-модели роль-меток нет, аргумент игнорируется.
        """
        if not texts:
            return []

        if self.gguf_enabled:
            return self._embed_gguf(texts, role=role)

        backend, _skip_reason = self._pick_backend(len(texts))
        if backend is not None:
            try:
                result = backend.encode(texts)
                # Запоминается фактическое время, чтобы состояние показывало
                # реальную скорость, а не только выбранный путь.
                if self._compute_status is not None and result:
                    count = max(1, len(texts))
                    self._compute_status.ms_per_text = round(
                        backend.last_seconds / count * 1000, 3
                    )
                from . import compute as _compute_mod

                self.last_backend_fingerprint = _compute_mod.backend_fingerprint(
                    "torch", device=str(getattr(backend, "device", "cpu") or "cpu"),
                    model=self.model_name)
                return result
            except Exception as exc:
                # Видеокарта отвалилась в процессе: фиксируем причину
                # и считаем на процессоре, а не падаем.
                self._note_fallback(f"вычислитель отказал: {type(exc).__name__}: {exc}")
                self._backend = None
                self._backend_name = ""

        model = self._load()
        batch = max(1, self.cfg.embedding.batch_size)
        out: list[list[float]] = []
        try:
            for start in range(0, len(texts), batch):
                part = texts[start : start + batch]
                for vec in model.embed(part):
                    out.append([float(x) for x in vec])
        except Exception as exc:
            raise EmbeddingUnavailable(f"ошибка кодирования: {type(exc).__name__}: {exc}") from exc
        from . import compute as _compute_mod

        self.last_backend_fingerprint = _compute_mod.backend_fingerprint(
            "onnx", device="cpu", model=self.model_name)
        return out

    def _embed_gguf(self, texts: list[str], role: str = "doc") -> list[list[float]]:
        reason = self._gguf_unavailable_reason()
        if reason:
            raise EmbeddingUnavailable(reason)
        try:
            from . import ggufembed

            if self._gguf_backend is None:
                path = ggufembed.resolve_model_path(self.cfg)
                self._gguf_backend = ggufembed.get_backend(
                    self.cfg, self.gguf_manifest, path
                )
            backend = self._gguf_backend
            vectors = backend.encode(texts, role=role)
        except EmbeddingUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001 — ошибка бэкенда это недоступность
            raise EmbeddingUnavailable(str(exc) or type(exc).__name__) from exc
        if not vectors:
            return []
        backend_device = str(getattr(backend, "device", "cpu") or "cpu")
        self._compute_status = ComputeStatus(
            backend="gguf-gpu" if backend_device != "cpu" else "gguf-cpu",
            device=backend_device,
            available=True,
            reason=self.compute_status().reason,
            ms_per_text=round(backend.last_seconds / max(1, len(texts)) * 1000, 3),
        )
        from . import compute as _compute_mod

        self.last_backend_fingerprint = _compute_mod.backend_fingerprint(
            "gguf",
            device=backend.device,
            model=self.model_name,
            detail=self._gguf_manifest_fp()[:16],
        )
        return vectors

    def _gguf_manifest_fp(self) -> str:
        try:
            from . import ggufmanifest as gm

            return gm.fingerprint(self.gguf_manifest) if self.gguf_manifest else ""
        except Exception:  # noqa: BLE001
            return ""

    def backend_fingerprint(self) -> str:
        """Отпечаток бэкенда: последний собранный вектор или планируемый по настройке."""
        if self.gguf_enabled:
            from . import compute as _compute_mod
            from . import ggufembed

            device = ggufembed.effective_device(
                int(getattr(self.cfg.embedding, "gguf_n_gpu_layers", 0) or 0)
            )
            return _compute_mod.backend_fingerprint(
                "gguf", device=device, model=self.model_name,
                detail=self._gguf_manifest_fp()[:16],
            )
        if self.last_backend_fingerprint:
            return self.last_backend_fingerprint
        from . import compute as _compute_mod

        status = self.compute_status()
        kind = "torch" if str(status.backend).startswith("torch") else "onnx"
        device = str(status.device or "").strip() or ("cuda:0" if kind == "torch" else "cpu")
        if kind == "onnx":
            device = "cpu"
        return _compute_mod.backend_fingerprint(kind, device=device,
                                                model=self.model_name)

    # ---- вычислитель ----

    def _pick_backend(self, text_count: int = 0):
        """Выбрать вычислитель. Возвращает (backend | None, причина отказа).

        Первая проверка — по объёму работы, ДО обращения к видеокарте: если
        текстов мало, незачем тратить 15 с на её подготовку.
        """
        if self._backend is not None:
            return self._backend, ""
        if self._backend_name == "onnx-cpu":
            return None, ""

        emb = self.cfg.embedding
        use_gpu = bool(getattr(emb, "use_gpu", False))
        device_cfg = str(getattr(emb, "device", "auto") or "auto")
        min_texts = int(getattr(emb, "gpu_min_texts", 1000) or 1000)

        if not use_gpu or device_cfg == "cpu":
            self._backend_name = "onnx-cpu"
            self._compute_status = ComputeStatus(
                backend="onnx-cpu", device="cpu", available=True,
                reason="видеокарта выключена в настройках",
            )
            return None, ""

        # Порог окупаемости. Считается только для НОВЫХ текстов: если часть
        # векторов переиспользуется, индексатор передаёт сюда уже остаток.
        if text_count and text_count < min_texts:
            self._backend_name = "onnx-cpu"
            self._compute_status = ComputeStatus(
                backend="onnx-cpu", device="cpu", available=True,
                reason=(f"текстов {text_count}, меньше порога окупаемости "
                        f"{min_texts}: подготовка видеокарты (около 15 с) дороже "
                        f"выигрыша"),
            )
            return None, "мало работы"

        from .compute import TorchBackend, probe_torch

        ok, device, reason, free_mb = probe_torch()
        if not ok:
            self._note_fallback(reason)
            return None, reason

        # Если в настройках задано КОНКРЕТНОЕ устройство, оно должно совпасть
        # с обнаруженным. Проверка нужна потому, что настройка может остаться
        # от другой машины (например `cuda:1`, где второй карты нет), и тогда
        # молчаливое использование первого устройства было бы неправильным:
        # администратор считал бы, что работает выбранное.
        if device_cfg not in ("auto", "gpu"):
            wanted = device_cfg
            if device_cfg.startswith("cuda") and not device.startswith("cuda"):
                self._note_fallback(
                    f"в настройках указано «{wanted}», но видеокарта недоступна"
                )
                return None, "устройство недоступно"
            if device_cfg == "cuda:0":
                device = "cuda:0"
            elif device_cfg.startswith("cuda:"):
                # Устройство с другим номером: проверяется его существование
                # пробным вычислением, иначе получится отказ в середине работы.
                try:
                    import torch  # type: ignore

                    index = int(wanted.split(":", 1)[1])
                    if index >= torch.cuda.device_count():
                        self._note_fallback(
                            f"в настройках указано «{wanted}», но таких устройств "
                            f"только {torch.cuda.device_count()}"
                        )
                        return None, "устройства нет"
                    probe = torch.randn(32, 32, device=wanted)
                    _ = probe @ probe
                    torch.cuda.synchronize()
                    device = wanted
                except Exception as exc:
                    self._note_fallback(
                        f"устройство «{wanted}» не работает: {type(exc).__name__}"
                    )
                    return None, "устройство не работает"

        # Проверка свободной памяти: если видеокарта занята чужой задачей,
        # лучше считать на процессоре, чем получить отказ в середине партии.
        if free_mb is not None and free_mb < 512:
            self._note_fallback(
                f"на видеокарте свободно {free_mb} МБ — мало, считаем на процессоре"
            )
            return None, "мало видеопамяти"

        backend = TorchBackend(
            model_name=self.model_name,
            device=device,
            batch_size=int(getattr(emb, "gpu_batch_size", 128) or 128),
        )
        self._backend = backend
        self._backend_name = "torch-gpu"
        self._compute_status = ComputeStatus(
            backend="torch-gpu", device=device, available=True,
            reason=(f"видеокарта доступна, работы достаточно ({text_count} текстов): "
                    f"{reason}"),
            gpu_name=reason, gpu_free_mb=free_mb,
        )
        return backend, ""

    def _note_fallback(self, reason: str) -> None:
        """Зафиксировать переход на процессор и причину."""
        self._backend_name = "onnx-cpu"
        self._compute_status = ComputeStatus(
            backend="onnx-cpu", device="cpu", available=True, reason=reason,
        )

    def compute_status(self) -> ComputeStatus:
        """Состояние вычислителя: где считаются векторы и почему.

        Показывается в интерфейсе администратора. Вызов не запускает видеокарту
        принудительно: если вычислитель ещё не выбран, возвращается описание
        настроек, а не факт.
        """
        if self.gguf_enabled:
            reason = self._gguf_unavailable_reason()
            if reason:
                return ComputeStatus(backend="gguf-unavailable", device="",
                                     available=False, reason=reason)
            layers = int(getattr(self.cfg.embedding, "gguf_n_gpu_layers", 0) or 0)
            try:
                from . import ggufembed

                device = ggufembed.effective_device(layers)
                runtime = ggufembed.runtime_info()
                version = (runtime.get("llama_cpp") or {}).get("version") or "?"
            except Exception:  # noqa: BLE001
                device = "cpu"
                version = "?"
            manifest = self.gguf_manifest or {}
            labels = manifest.get("role_labels") or {}
            text = (
                f"GGUF: llama_cpp {version}, квант {manifest.get('quant', '?')}, "
                f"pooling {manifest.get('pooling_query', '?')}, "
                f"окно {manifest.get('window', '?')}, "
                f"роль-метки {'да' if labels.get('query') not in (None, '', '(none)') else 'нет'}, "
                f"манифест {self._gguf_manifest_fp()[:12]}"
            )
            if layers > 0 and device == "cpu":
                text += " (GPU-слои запрошены, но сборка llama.cpp без GPU — счёт на CPU)"
            return ComputeStatus(
                backend="gguf-gpu" if device != "cpu" else "gguf-cpu",
                device=device,
                available=True,
                reason=text,
            )
        if self._compute_status is not None:
            return self._compute_status
        emb = self.cfg.embedding
        use_gpu = bool(getattr(emb, "use_gpu", False))
        return ComputeStatus(
            backend="не выбран", device="", available=True,
            reason=("видеокарта разрешена: будет использована при первом кодировании"
                    if use_gpu else "видеокарта выключена в настройках"),
        )

    def embed_one(self, text: str, role: str = "query") -> list[float]:
        vecs = self.embed([text], role=role)
        if not vecs:
            raise EmbeddingUnavailable("пустой результат кодирования")
        return vecs[0]


def truncate_for_embedding(text: str, max_chars: int = 4000) -> str:
    """Ограничение длины входа: у модели есть предел контекста, крупные символы режутся.

    Обрезка с конца сохраняет объявление и начало тела — самое информативное.
    """
    if len(text) <= max_chars:
        return text
    return text[:max_chars]


def batch_iter(items: list, size: int) -> Iterable[list]:
    for i in range(0, len(items), size):
        yield items[i : i + size]
