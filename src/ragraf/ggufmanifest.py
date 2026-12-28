"""Манифест GGUF/llama.cpp эмбеддера и проверка совместимости сборок.

Идея `gguf-embedder-manifest` (важность 9/10, издание enterprise, возможность
`gguf-embedder`).

Зачем. Если RAGRAF получит локальный GGUF-эмбеддер через llama.cpp /
llama-server, одного имени модели мало: другой квант, другая сборка llama.cpp,
другой pooling или потерянная projection head дают ту же размерность и тихо
другие векторы (ориентиры — Habr 1122210, 1121328: Q8_0 >= 0.9994, смена
сборки сдвигает косинус до ~0.99934, pooling mean с [D] даёт 0.95). Поэтому
манифест объявляет всё, от чего зависит вектор, а `compatible()` отказывает
смешивать индекс и запрос из разных сборок.

Модуль — чистый контракт: файлов не читает, модель не запускает; операция
`embedder_manifest` (фасад) валидирует манифест, считает отпечаток, сравнивает
с сохранённым в `control.sqlite.meta` и по требованию сохраняет его.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

#: Версия контракта. Чужая версия — проблема, а не «попробуем».
SCHEMA = "ragraf.gguf-embedder-manifest/1"

#: Закрытый список обязательных полей манифеста.
REQUIRED = (
    "schema",
    "model",
    "gguf_sha256",
    "projection_sha256",
    "llama_build",
    "tokenizer",
    "special_tokens",
    "role_labels",
    "pooling_query",
    "pooling_doc",
    "projection",
    "window",
    "dim",
    "quant",
)

#: Допустимые pooling и виды проекции.
POOLINGS = ("mean", "none", "cls", "last")
PROJECTIONS = ("builtin", "external", "none")

#: Поля, по которым индекс и запрос обязаны совпадать: иначе векторы из разных
#: пространств. `schema` сюда не входит — она проверяется валидацией.
COMPAT_FIELDS = tuple(f for f in REQUIRED if f != "schema")

#: Ключ control.sqlite.meta, где живёт сохранённый манифест.
META_KEY = "gguf_manifest"


def _is_sha256(value) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    return all(ch in "0123456789abcdef" for ch in value.lower())


def validate(manifest) -> list[str]:
    """Проблемы манифеста; пустой список — манифест годен."""
    problems: list[str] = []
    if not isinstance(manifest, dict):
        return ["манифест должен быть объектом JSON"]
    for field in REQUIRED:
        if field not in manifest:
            problems.append(f"нет обязательного поля {field}")
    if manifest.get("schema") != SCHEMA:
        problems.append(f"schema: ожидается {SCHEMA!r}, получено {manifest.get('schema')!r}")
    for field in ("model", "llama_build", "tokenizer", "quant"):
        value = manifest.get(field)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{field}: непустая строка обязательна")
    for field in ("gguf_sha256", "projection_sha256"):
        if not _is_sha256(manifest.get(field)):
            problems.append(f"{field}: нужен SHA-256 (64 шестнадцатеричных символа)")
    tokens = manifest.get("special_tokens")
    if (
        not isinstance(tokens, list)
        or not tokens
        or not all(isinstance(t, str) and t for t in tokens)
    ):
        problems.append("special_tokens: непустой список строк обязателен")
    labels = manifest.get("role_labels")
    if not isinstance(labels, dict) or not all(
        isinstance(labels.get(k), str) and labels.get(k) for k in ("query", "doc")
    ):
        problems.append("role_labels: объект с непустыми query и doc обязателен")
    if manifest.get("pooling_query") not in POOLINGS:
        problems.append(f"pooling_query: одно из {POOLINGS}")
    if manifest.get("pooling_doc") not in POOLINGS:
        problems.append(f"pooling_doc: одно из {POOLINGS}")
    if manifest.get("projection") not in PROJECTIONS:
        problems.append(f"projection: одно из {PROJECTIONS}")
    for field in ("window", "dim"):
        value = manifest.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            problems.append(f"{field}: положительное целое обязательно")
    return problems


def canonical(manifest: dict) -> str:
    """Каноническая запись обязательных полей: JSON с сортировкой ключей."""
    part = {field: manifest.get(field) for field in REQUIRED}
    return json.dumps(part, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fingerprint(manifest: dict) -> str:
    """Отпечаток манифеста: sha256 канонической записи."""
    return hashlib.sha256(canonical(manifest).encode("utf-8")).hexdigest()


def compatible(index_manifest, query_manifest) -> dict:
    """Совместимы ли сборка индекса и сборка запроса; отличия поимённо."""
    if not isinstance(index_manifest, dict) or not isinstance(query_manifest, dict):
        return {
            "compatible": False,
            "differences": [
                {"field": "*", "index": None, "query": None, "reason": "манифест не объект"}
            ],
            "same_fingerprint": False,
        }
    differences = []
    for field in COMPAT_FIELDS:
        left = index_manifest.get(field)
        right = query_manifest.get(field)
        if left != right:
            differences.append({"field": field, "index": left, "query": right})
    fp_index = fingerprint(index_manifest)
    fp_query = fingerprint(query_manifest)
    return {
        "compatible": not differences,
        "differences": differences,
        "same_fingerprint": fp_index == fp_query,
        "fingerprint_index": fp_index,
        "fingerprint_query": fp_query,
    }


def refusal(compat: dict) -> str:
    """Текст отказа смешивать сборки; пусто при совместимости."""
    if compat.get("compatible"):
        return ""
    names = ", ".join(str(d.get("field")) for d in compat.get("differences") or [])
    return (
        "отказ: индекс и запрос собраны разными сборками эмбеддера "
        f"(расходятся: {names}) — смешивание запрещено, переиндексируйте "
        "одной сборкой"
    )


def load_manifest(value: str) -> tuple[dict | None, str]:
    """Прочитать манифест из JSON-строки или пути к файлу.

    Возвращает (манифест | None, причина ошибки). Различает «не JSON» и
    «файла нет»: первое — форма значения, второе — причина словами.
    """
    raw = str(value or "").strip()
    if not raw:
        return None, "манифест не передан"
    if raw.startswith("{") or raw.startswith("["):
        try:
            data = json.loads(raw)
        except ValueError as exc:
            return None, f"JSON не разобран: {exc}"
        return (
            (data, "") if isinstance(data, dict) else (None, "манифест должен быть объектом JSON")
        )
    path = Path(raw)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return None, f"файл манифеста не прочитан: {type(exc).__name__}: {exc}"
    try:
        data = json.loads(text)
    except ValueError as exc:
        return None, f"JSON в файле не разобран: {exc}"
    return (data, "") if isinstance(data, dict) else (None, "манифест должен быть объектом JSON")


def sha256_file(path: Path | str) -> str:
    """SHA-256 файла артефакта (GGUF или projection head); ошибка — пустая строка."""
    digest = hashlib.sha256()
    try:
        with Path(path).open("rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                digest.update(block)
    except OSError:
        return ""
    return digest.hexdigest()


def read_meta(conn, key: str = META_KEY) -> dict:
    """Сохранённый манифест из control.sqlite.meta; битая запись — {}."""
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    except Exception:  # noqa: BLE001
        return {}
    if row is None:
        return {}
    try:
        data = json.loads(row[0])
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_meta(conn, manifest: dict, key: str = META_KEY) -> None:
    """Записать манифест в control.sqlite.meta (JSON)."""
    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)",
        (key, json.dumps(manifest, ensure_ascii=False, sort_keys=True)),
    )
    conn.commit()
