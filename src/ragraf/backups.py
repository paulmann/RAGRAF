"""Резервные копии хранилища секретов: расписание, структура папок, дедупликация.

Зачем отдельный модуль
    Хранилище (`catalog/secrets.sqlite` + `catalog/secrets.key`) — единственная
    копия значений доступа на машине. Потеря любого из двух файлов означает
    потерю всех записей: база без ключа не читается, ключ без базы бесполезен.
    Поэтому копия делается АРХИВОМ, где лежат оба файла и манифест с их хэшами:
    одна копия — один восстанавливаемый объект.

Структура, заданная владельцем (11.12.2026)
    <корень>/<тип>/<год>/<месяц>/   — для daily, weekly, monthly
    <корень>/<тип>/<год>/           — для yearly (месяц не применяется)
    Типы: daily, weekly, monthly, yearly. У каждого свой срок: сутки, ISO-неделя,
    календарный месяц, календарный год.

Почему копия пишется не всегда
    Простой продукт не должен плодить одинаковые файлы: если содержимое не
    изменилось с прошлой копии ЭТОГО типа, файл не пишется, а период отмечается
    как отработанный. Сравнение идёт по sha256 архива, а архив детерминирован
    (время в него не входит, дата файла — только в имени), поэтому одинаковое
    содержимое даёт одинаковый хэш.

Границы, названные прямо
    * копия содержит МАСТЕР-КЛЮЧ: без него архив бесполезен, с ним — это все
      значения целиком. Каталог копий обязан защищаться так же, как `catalog/`;
    * если ключ берётся из переменной окружения (`RAGRAF_SECRETS_KEY`), в архив
      он не попадает: манифест это называет, а восстановление потребует той же
      переменной;
    * копируется только хранилище секретов. Реестр, настройки и индексы — не
      секреты и восстанавливаются иначе.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from . import paths
from . import util

#: Типы копий в порядке частоты. Значение — имена каталогов и настроек.
KINDS: tuple[str, ...] = ("daily", "weekly", "monthly", "yearly")

#: Имена файлов внутри архива.
DB_NAME = "secrets.sqlite"
KEY_NAME = "secrets.key"
MANIFEST_NAME = "manifest.json"

#: Сколько последних файлов показывать в состоянии (панель не должна грузить
#: тысячи имён: за год ежедневных копий бывает 365).
RECENT_LIMIT = 5

#: Фиксированная дата записей в архиве: без неё одинаковое содержимое давало бы
#: разные байты, и дедупликация не работала бы.
FIXED_STAMP = (1980, 1, 1, 0, 0, 0)


def _catalogue() -> Path:
    return paths.catalog_dir()


def default_root() -> Path:
    """Куда писать по умолчанию: `%HOME%/Backups.RAGRAF`."""
    return Path.home() / "Backups.RAGRAF"


def vault_files() -> tuple[Path, Path]:
    """Пути базы и ключа хранилища (могут не существовать)."""
    return _catalogue() / "secrets.sqlite", _catalogue() / "secrets.key"


def state_path() -> Path:
    return _catalogue() / "backup_state.json"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def period_of(kind: str, now: datetime) -> str:
    """Ключ периода: копия за этот период уже есть — второй не нужно."""
    if kind == "daily":
        return now.strftime("%Y-%m-%d")
    if kind == "weekly":
        year, week, _ = now.isocalendar()
        return f"{year}-W{week:02d}"
    if kind == "monthly":
        return now.strftime("%Y-%m")
    if kind == "yearly":
        return now.strftime("%Y")
    raise ValueError(f"неизвестный тип копии: {kind}")


def target_dir(root: Path, kind: str, now: datetime) -> Path:
    """Каталог копии: тип/год[/месяц]; у годовой месяц не применяется."""
    base = root / kind / f"{now.year:04d}"
    if kind != "yearly":
        base = base / f"{now.month:02d}"
    return base


def target_name(now: datetime) -> str:
    return f"secrets-{now.strftime('%Y-%m-%dT%H-%M-%S')}.zip"


def _snapshot_db(source: Path, destination: Path) -> None:
    """Согласованная копия SQLite: через backup API, а не копированием файла.

    Копирование файла при открытом WAL даёт базу без последних записей;
    `Connection.backup` переносит состояние под блокировкой чтения.
    """
    # `with sqlite3.connect(...)` — это транзакция, а НЕ закрытие соединения;
    # на Windows открытое соединение держит файл, и его нельзя прочитать.
    import contextlib

    with contextlib.closing(sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True,
                                            timeout=30)) as src:
        with contextlib.closing(sqlite3.connect(str(destination))) as dst:
            src.backup(dst)


def build_payload() -> tuple[bytes, dict[str, Any]]:
    """Собрать архив копии в память. Возвращает байты и манифест."""
    db, key = vault_files()
    if not db.is_file():
        raise FileNotFoundError(f"хранилище не найдено: {db}")

    temporary = Path(tempfile.mkdtemp(prefix="ragraf-backup-")) / DB_NAME
    _snapshot_db(db, temporary)
    db_bytes = temporary.read_bytes()
    temporary.unlink(missing_ok=True)

    key_bytes = b""
    key_source = "file"
    if key.is_file():
        key_bytes = key.read_bytes()
    elif os.environ.get("RAGRAF_SECRETS_KEY"):
        key_source = "env"
    else:
        key_source = "missing"

    manifest: dict[str, Any] = {
        "schema": 1,
        "ragraf": __version__,
        "files": {DB_NAME: sha256_bytes(db_bytes)},
        "key_source": key_source,
    }
    if key_bytes:
        manifest["files"][KEY_NAME] = sha256_bytes(key_bytes)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        def put(name: str, data: bytes) -> None:
            info = zipfile.ZipInfo(name, date_time=FIXED_STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            bundle.writestr(info, data)

        put(DB_NAME, db_bytes)
        if key_bytes:
            put(KEY_NAME, key_bytes)
        put(MANIFEST_NAME, json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                                      indent=2).encode("utf-8"))
    return buffer.getvalue(), manifest


@dataclass
class BackupState:
    kinds: dict[str, dict[str, Any]] = field(default_factory=dict)
    checked_at: str = ""

    @classmethod
    def load(cls, path: Path | None = None) -> "BackupState":
        raw = util.read_json(path or state_path(), default={}) or {}
        kinds = raw.get("kinds") if isinstance(raw.get("kinds"), dict) else {}
        state = cls(kinds={str(k): dict(v) for k, v in kinds.items() if isinstance(v, dict)},
                    checked_at=str(raw.get("checked_at") or ""))
        return state

    def save(self, path: Path | None = None) -> None:
        target = path or state_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": 1, "checked_at": self.checked_at, "kinds": self.kinds}
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8", newline="\n")
        temporary.replace(target)


def due_kinds(now: datetime, state: BackupState, enabled: list[str]) -> list[str]:
    """Какие типы пора делать: период сменился, либо копия этого типа исчезла."""
    out: list[str] = []
    for kind in enabled:
        entry = state.kinds.get(kind) or {}
        if entry.get("period") != period_of(kind, now):
            out.append(kind)
            continue
        recorded = str(entry.get("path") or "")
        if recorded and not Path(recorded).is_file():
            out.append(kind)
    return out


def settings_values(now: datetime | None = None) -> dict[str, Any]:
    """Действующие настройки копий с подставленным корнем по умолчанию."""
    from . import settings as settings_mod

    values = settings_mod.SettingsStore().load()
    root = str(values.get("backup_path") or "").strip()
    return {
        "root": Path(root) if root else default_root(),
        "root_is_default": not bool(root),
        "enabled": [kind for kind in KINDS if bool(values.get(f"backup_{kind}", True))],
        "values": values,
    }


def run(force: bool = False, kinds: list[str] | None = None,
        now: datetime | None = None) -> dict[str, Any]:
    """Сделать копии, которым пора. Возвращает отчёт для CLI и панели."""
    moment = now or datetime.now()
    config = settings_values(moment)
    root: Path = config["root"]
    enabled = [kind for kind in (kinds or config["enabled"]) if kind in KINDS]
    if not enabled:
        return {"ok": False, "reason": "все типы копий выключены в настройках",
                "written": [], "skipped": []}

    state = BackupState.load()
    state.checked_at = moment.isoformat(timespec="seconds")
    pending = enabled if force else due_kinds(moment, state, enabled)
    if not pending:
        state.save()
        return {"ok": True, "reason": "ни один тип не подошёл по сроку",
                "written": [], "skipped": [], "root": str(root)}

    payload, manifest = build_payload()
    digest = sha256_bytes(payload)
    written: list[str] = []
    skipped: list[dict[str, str]] = []
    for kind in pending:
        entry = state.kinds.get(kind) or {}
        recorded = str(entry.get("path") or "")
        same = digest == entry.get("digest") and recorded and Path(recorded).is_file()
        if same and not force:
            # Содержимое не изменилось: файл не пишем, период закрываем.
            entry["period"] = period_of(kind, moment)
            entry["checked_at"] = moment.isoformat(timespec="seconds")
            state.kinds[kind] = entry
            skipped.append({"kind": kind, "reason": "содержимое не изменилось",
                            "path": recorded})
            continue
        folder = target_dir(root, kind, moment)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / target_name(moment)
        temporary = target.with_suffix(".part")
        temporary.write_bytes(payload)
        temporary.replace(target)
        written.append(str(target))
        state.kinds[kind] = {
            "period": period_of(kind, moment),
            "digest": digest,
            "path": str(target),
            "bytes": len(payload),
            "at": moment.isoformat(timespec="seconds"),
        }
    state.save()
    return {"ok": True, "root": str(root), "digest": digest, "written": written,
            "skipped": skipped, "manifest": manifest}


def recent_files(root: Path, limit: int = RECENT_LIMIT) -> list[dict[str, Any]]:
    """Последние копии по каждому типу: имя, размер, дата."""
    out: list[dict[str, Any]] = []
    for kind in KINDS:
        base = root / kind
        if not base.is_dir():
            continue
        files = sorted(base.rglob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
        for path in files[:limit]:
            stat = path.stat()
            out.append({"kind": kind, "path": str(path), "bytes": stat.st_size,
                        "at": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds")})
    return out


def status(now: datetime | None = None) -> dict[str, Any]:
    """Состояние для панели: настройки, сроки, последние файлы."""
    moment = now or datetime.now()
    config = settings_values(moment)
    root: Path = config["root"]
    state = BackupState.load()
    db, key = vault_files()
    kinds: list[dict[str, Any]] = []
    for kind in KINDS:
        entry = dict(state.kinds.get(kind) or {})
        entry.update({
            "kind": kind,
            "enabled": kind in config["enabled"],
            "period_now": period_of(kind, moment),
            "due": kind in due_kinds(moment, state, [kind]),
            "folder": str(target_dir(root, kind, moment)),
        })
        kinds.append(entry)
    return {
        "root": str(root),
        "root_is_default": config["root_is_default"],
        "root_exists": root.is_dir(),
        "vault": {"db": str(db), "db_exists": db.is_file(),
                  "key": str(key), "key_exists": key.is_file(),
                  "db_bytes": db.stat().st_size if db.is_file() else 0},
        "kinds": kinds,
        "recent": recent_files(root),
        "checked_at": state.checked_at,
        "now": moment.isoformat(timespec="seconds"),
    }


def restore(archive: Path, target: Path | None = None, force: bool = False) -> dict[str, Any]:
    """Восстановить хранилище из архива. Текущее состояние сохраняется рядом."""
    archive = Path(archive)
    if not archive.is_file():
        return {"ok": False, "reason": f"архива нет: {archive}"}
    folder = Path(target) if target else _catalogue()
    folder.mkdir(parents=True, exist_ok=True)

    try:
        bundle = zipfile.ZipFile(archive)
    except (zipfile.BadZipFile, OSError) as exc:
        # Битый контейнер называет причину, а не падает исключением: иначе
        # восстановление в аварийный момент выглядело бы поломкой продукта.
        return {"ok": False, "reason": f"архив повреждён: {type(exc).__name__}: {exc}"}

    with bundle:
        names = set(bundle.namelist())
        if MANIFEST_NAME not in names:
            return {"ok": False, "reason": "в архиве нет manifest.json"}
        try:
            manifest = json.loads(bundle.read(MANIFEST_NAME).decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            return {"ok": False, "reason": f"manifest.json не разобран: {exc}"}
        expected = manifest.get("files") or {}
        for name in (DB_NAME, KEY_NAME):
            if name in names and name in expected:
                if sha256_bytes(bundle.read(name)) != expected[name]:
                    return {"ok": False,
                            "reason": f"хэш {name} не совпадает с манифестом"}
        # Текущее состояние не затирается молча: сначала копия рядом.
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        safeguard = folder / f"before-restore-{stamp}"
        moved: list[str] = []
        for name in (DB_NAME, KEY_NAME):
            current = folder / name
            if current.is_file():
                safeguard.mkdir(parents=True, exist_ok=True)
                shutil.copy2(current, safeguard / name)
                moved.append(name)
        for name in (DB_NAME, KEY_NAME):
            if name not in names:
                continue
            if name == KEY_NAME and not force and (folder / name).is_file():
                # Ключ на месте: подменять его без явного согласия нельзя —
                # с чужим ключом база станет нечитаемой.
                return {"ok": False,
                        "reason": "ключ уже существует; для замены нужен force",
                        "safeguard": str(safeguard) if moved else ""}
            (folder / name).write_bytes(bundle.read(name))
    return {"ok": True, "restored": [str(folder / DB_NAME), str(folder / KEY_NAME)],
            "safeguard": str(safeguard) if moved else "", "manifest": manifest}
