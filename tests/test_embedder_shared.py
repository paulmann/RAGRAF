"""Проверка: модель эмбеддингов одна на ПРОЦЕСС, а не одна на фасад.

Замер, ради которого свойство появилось (11.12.2026, задание много-корпусного
режима §2): первый поиск по корпусу стоил 0,85–1,5 с и +550 МБ, потому что
`Facade.__init__` создаёт `Embedder`, а тот поднимал СВОЮ `TextEmbedding` на
каждый экземпляр. Десять корпусов давали 2,2 ГБ, восемь потоков — 6,9 ГБ.

Проверяется поведением, а не обещанием в docstring: подменяется модуль
`fastembed` и считаются фактические создания модели и пробные кодирования.
Настоящая модель для этого не нужна — проверка идёт на всех машинах, в том
числе без скачанных весов.

Приманки (без них проверка ничего не стоит):
  * второй экземпляр НЕ создаёт вторую модель — счётчик созданий равен 1;
  * проверка размерности выполняется ОДИН раз, а не при каждом получении;
  * ошибка загрузки НЕ кэшируется: после сбоя следующий экземпляр загружает;
  * модель с неверной размерностью в кэш не попадает;
  * разные каталоги кэша — разные модели (иначе `RAGRAF_MODEL_CACHE` не имеет
    силы, и первый каталог молча выигрывает у второго).
"""

from __future__ import annotations

import sys
import tempfile
import threading
import types
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import embeddings as emb  # noqa: E402
from ragraf.config import load  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


#: Поддельная модель: считает создания и пробные кодирования.
class FakeModel:
    made = 0
    probes = 0
    fail_next = 0
    dim = 384

    def __init__(self, model_name: str, cache_dir: str) -> None:
        type(self).made += 1
        if type(self).fail_next > 0:
            type(self).fail_next -= 1
            raise RuntimeError("сеть недоступна (приманка)")
        self.model_name = model_name
        self.cache_dir = cache_dir

    def embed(self, texts):
        type(self).probes += 1
        for _ in texts:
            yield [0.0] * type(self).dim


def install_fake() -> None:
    module = types.ModuleType("fastembed")
    module.TextEmbedding = FakeModel  # type: ignore[attr-defined]
    sys.modules["fastembed"] = module


def reset(made: int = 0, probes: int = 0, fail_next: int = 0) -> None:
    """Чистое состояние: общий кэш пуст, счётчики сброшены."""
    with emb._MODELS_LOCK:
        emb._MODELS.clear()
    FakeModel.made = made
    FakeModel.probes = probes
    FakeModel.fail_next = fail_next


def cache_dir_with_marker(base: Path, model: str) -> Path:
    """Каталог кэша, в котором `cached()` увидит модель (маркер-каталог).

    `Embedder.cached()` не читает сеть и не распаковывает модель: он ищет
    каталог, в имени которого есть хвост имени модели. Проверке этого
    достаточно — она про кэш процесса, а не про загрузку весов.
    """
    base.mkdir(parents=True, exist_ok=True)
    needle = model.replace("/", "--").split("--")[-1].lower()
    (base / f"{needle}").mkdir(parents=True, exist_ok=True)
    return base


MODEL = "fake/Fake-Embed-384"
cfg = load(str(REPO / "config" / "ragraf.yaml"))
cfg.embedding.model = MODEL
cfg.embedding.dim = 384
cfg.embedding.use_gpu = False

print("=" * 78)
print("1. ДВА ЭКЗЕМПЛЯРА — ОДНА МОДЕЛЬ")
print("=" * 78)
with tempfile.TemporaryDirectory(prefix="ragraf-emb-a-") as raw:
    import os

    os.environ["RAGRAF_MODEL_CACHE"] = str(cache_dir_with_marker(Path(raw), MODEL))
    reset()
    install_fake()
    first = emb.Embedder(cfg, allow_download=True)
    second = emb.Embedder(cfg, allow_download=True)
    model_a = first._load()
    model_b = second._load()
    check(FakeModel.made == 1, "модель загружена ОДИН раз на два экземпляра",
          f"созданий: {FakeModel.made}")
    check(model_a is model_b, "оба экземпляра держат один объект модели")
    check(first.shared_with_process() and second.shared_with_process(),
          "принадлежность общему кэшу наблюдаема у обоих")
    check(FakeModel.probes == 1, "проверка размерности выполнена один раз",
          f"пробных кодирований: {FakeModel.probes}")

    print()
    print("=" * 78)
    print("2. КЛЮЧ ВКЛЮЧАЕТ КАТАЛОГ КЭША")
    print("=" * 78)
    with tempfile.TemporaryDirectory(prefix="ragraf-emb-b-") as raw2:
        os.environ["RAGRAF_MODEL_CACHE"] = str(cache_dir_with_marker(Path(raw2), MODEL))
        third = emb.Embedder(cfg, allow_download=True)
        model_c = third._load()
        check(FakeModel.made == 2, "другой каталог кэша — вторая модель",
              f"созданий: {FakeModel.made}")
        check(model_c is not model_a, "модели из разных каталогов не один объект")
        check(not third.shared_with_process() is False, "третий экземпляр тоже из кэша процесса")

print()
print("=" * 78)
print("3. ОШИБКА ЗАГРУЗКИ НЕ КЭШИРУЕТСЯ")
print("=" * 78)
with tempfile.TemporaryDirectory(prefix="ragraf-emb-c-") as raw:
    import os

    os.environ["RAGRAF_MODEL_CACHE"] = str(cache_dir_with_marker(Path(raw), MODEL))
    reset(fail_next=1)
    install_fake()
    broken = emb.Embedder(cfg, allow_download=True)
    raised = ""
    try:
        broken._load()
    except emb.EmbeddingUnavailable as exc:
        raised = str(exc)
    check(bool(raised), "первая загрузка отказала", raised)
    check(len(emb._MODELS) == 0, "отказ НЕ попал в общий кэш", f"записей: {len(emb._MODELS)}")
    healthy = emb.Embedder(cfg, allow_download=True)
    model = healthy._load()
    check(model is not None and len(emb._MODELS) == 1,
          "следующий экземпляр загрузил модель (кэш не отравлен)")

print()
print("=" * 78)
print("4. НЕВЕРНАЯ РАЗМЕРНОСТЬ В КЭШ НЕ ПОПАДАЕТ")
print("=" * 78)
with tempfile.TemporaryDirectory(prefix="ragraf-emb-d-") as raw:
    import os

    os.environ["RAGRAF_MODEL_CACHE"] = str(cache_dir_with_marker(Path(raw), MODEL))
    reset()
    install_fake()
    FakeModel.dim = 100
    try:
        wrong = emb.Embedder(cfg, allow_download=False)
        raised = ""
        try:
            wrong._load()
        except emb.EmbeddingUnavailable as exc:
            raised = str(exc)
        check("100" in raised and "384" in raised,
              "размерность названа числом в отказе", raised)
        check(len(emb._MODELS) == 0, "модель с чужой размерностью не закэширована")
    finally:
        FakeModel.dim = 384

print()
print("=" * 78)
print("5. ЧТЕНИЕ БЕЗ МОДЕЛИ В КЭШЕ НЕ СКАЧИВАЕТ")
print("=" * 78)
with tempfile.TemporaryDirectory(prefix="ragraf-emb-e-") as raw:
    import os

    empty = Path(raw) / "empty"
    empty.mkdir()
    os.environ["RAGRAF_MODEL_CACHE"] = str(empty)
    reset()
    install_fake()
    reader = emb.Embedder(cfg, allow_download=False)
    raised = ""
    try:
        reader._load()
    except emb.EmbeddingUnavailable as exc:
        raised = str(exc)
    check(bool(raised), "чтение без модели в кэше отказало с причиной", raised)
    check(FakeModel.made == 0, "модель не создавалась (сеть не тронута)",
          f"созданий: {FakeModel.made}")
    check(len(emb._MODELS) == 0, "кэш процесса остался пуст")
    # Та же приманка с другой стороны: кэш появился — чтение работает.
    cache_dir_with_marker(empty, MODEL)
    again = emb.Embedder(cfg, allow_download=False)
    check(again._load() is not None, "после появления кэша чтение получило модель")

print()
print("=" * 78)
print("6. ГОНКА ЧЕТЫРЁХ ПОТОКОВ")
print("=" * 78)
with tempfile.TemporaryDirectory(prefix="ragraf-emb-f-") as raw:
    import os

    os.environ["RAGRAF_MODEL_CACHE"] = str(cache_dir_with_marker(Path(raw), MODEL))
    reset()
    install_fake()
    results: list[object] = []
    errors: list[str] = []
    barrier = threading.Barrier(4)

    def worker() -> None:
        local = emb.Embedder(cfg, allow_download=True)
        try:
            barrier.wait(timeout=10)
            results.append(local._load())
        except Exception as exc:  # noqa: BLE001 — причина называется в отчёте
            errors.append(f"{type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    check(not errors, "ни один поток не упал", "; ".join(errors))
    check(len(results) == 4 and all(item is results[0] for item in results),
          "все четыре потока получили ОДИН объект модели")
    check(FakeModel.made <= 2, "лишних загрузок не больше одной (гонка старта)",
          f"созданий: {FakeModel.made}")

print()
print("=" * 78)
print(f"ИТОГ: {PASS} пройдено, {FAIL} провалено")
print("=" * 78)
raise SystemExit(0 if FAIL == 0 else 1)
