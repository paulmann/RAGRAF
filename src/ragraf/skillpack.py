"""Каноническая модель навыка: манифест с хэшами, лимиты, границы путей.

Зачем отдельный модуль. Навык теперь уезжает из RAGRAF наружу — в MCP-ресурсы
(`skill://`), в другие харнессы, в бандл. Пока навык читался только своим
каталогом, хватало «прочитать файл по имени». Как только он становится единицей
обмена, нужны три вещи, которых у чтения не было:

  * **манифест**: каждый файл навыка с `sha256` и размером. Согласие клиента
    привязано к набору файлов (SEP-2640), поэтому набор обязан быть полным и
    детерминированным: тот же каталог — тот же список, побайтово;
  * **лимиты**: 512 файлов и 16 МиБ на навык. Проверяются ДО чтения, по записи,
    иначе клиент узнаёт о превышении уже скачав часть;
  * **границы**: только файлы внутри каталога навыка, без симлинков и без `..`.
    Навык приходит из чужого дерева (каталог харнесса), и доверять его путям
    нельзя.

Формат навыка здесь не определяется: он делегирован Agent Skills (каталог,
`SKILL.md`, YAML-frontmatter с `name` и `description`). Модуль только читает его
и говорит, годится ли навык к публикации, — с причиной, а не молча.

Чего модуль НЕ делает: не исполняет файлы навыка, не чинит frontmatter, не
переименовывает навык. Навык уезжает теми байтами, которыми лежит: иначе хэши
перестают что-либо значить.
"""

from __future__ import annotations

import hashlib
import os
import pathlib
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

import yaml

#: Схема манифеста навыка (в записи `skills/list` и в `bundle.json`).
SCHEMA = "ragraf.skillpack/1"

#: Лимиты SEP-2640. Не «наши пожелания»: клиент обязан поддерживать навыки до
#: этих значений, а сервер не должен отдавать больше — иначе навык не загрузится
#: ни у кого, и виноватым будет выглядеть клиент.
MAX_FILES = 512
MAX_BYTES = 16 * 1024 * 1024

#: Имя навыка по спецификации Agent Skills: 1–64 символа, строчная латиница,
#: цифры и дефис; без ведущего, хвостового и двойного дефиса.
NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9]|-(?=[a-z0-9])){0,63}$")

#: Имя файла навыка в URI: относительный путь в `/`-форме, без пустых сегментов.
REL_RE = re.compile(r"^(?!\.{1,2}(?:/|$))[^\\:*?\"<>|]+(?:/[^\\:*?\"<>|]+)*$")

#: Файлы, которые не считаются содержимым навыка: служебный мусор дерева.
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", ".mypy_cache", ".ragraf"}

#: Служебные файлы RAGRAF рядом с навыком: учёт копий (`VARIANTS.json`) и метки
#: магазина. В них лежат МАШИННО-ЛОКАЛЬНЫЕ пути владельца, поэтому в манифест они
#: не входят и наружу не уезжают; исключение НАЗЫВАЕТСЯ в предупреждениях, а не
#: применяется молча.
EXCLUDE_NAMES = {"VARIANTS.json", "_store_meta.json", ".DS_Store", "Thumbs.db"}
EXCLUDE_SUFFIXES = (".bak", ".tmp", ".swp")
EXCLUDE_INFIX = (".bak-", ".bak.")

#: Расширения, у которых содержимое считается текстом для сверки с секретами.
TEXT_SUFFIXES = {
    ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".csv",
    ".py", ".ps1", ".sh", ".js", ".ts", ".tsx", ".jsx", ".sql", ".html",
    ".css", ".xml", ".php", ".rb", ".go", ".rs", ".java", ".cs",
}


class SkillError(RuntimeError):
    """Отказ модели навыка с машинным кодом причины."""

    def __init__(self, code: str, message: str = "", detail: dict | None = None):
        self.code = code
        self.message = message or code
        self.detail = detail or {}
        super().__init__(f"{code}: {self.message}")


@dataclass
class SkillFile:
    """Файл навыка: относительный путь, размер и хэш СЫРЫХ байт."""

    path: str
    bytes: int
    sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "bytes": self.bytes, "sha256": self.sha256}


@dataclass
class Skill:
    """Навык как единица обмена: каталог, frontmatter, манифест, границы."""

    name: str
    root: pathlib.Path
    frontmatter: dict[str, Any]
    description: str
    files: list[SkillFile] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    publishable: bool = True
    reason: str = ""

    # ---------------- производные величины ----------------

    @property
    def total_bytes(self) -> int:
        return sum(item.bytes for item in self.files)

    @property
    def body_path(self) -> pathlib.Path:
        return self.root / "SKILL.md"

    def digest_of(self, rel: str) -> str:
        for item in self.files:
            if item.path == rel:
                return item.sha256
        raise SkillError("file_not_listed", "файла нет в манифесте навыка",
                         {"name": self.name, "file": rel})

    # ---------------- чтение и навигация ----------------

    def _resolve(self, rel: str) -> pathlib.Path:
        """Файл внутри навыка: без `..`, без абсолютных путей, без выхода."""
        clean = str(rel or "").replace("\\", "/").strip()
        if not clean:
            raise SkillError("empty_path", "путь файла навыка пуст")
        if clean.startswith("/") or re.match(r"^[a-zA-Z]:", clean):
            raise SkillError("path_jail", "путь файла навыка абсолютный",
                             {"path": clean})
        target = (self.root / clean).resolve()
        try:
            target.relative_to(self.root.resolve())
        except ValueError:
            raise SkillError("path_jail", "путь вне каталога навыка",
                             {"name": self.name, "path": clean}) from None
        return target

    def read(self, rel: str) -> bytes:
        """Прочитать файл навыка; чтение вне манифеста — отказ."""
        self.digest_of(str(rel).replace("\\", "/"))
        target = self._resolve(rel)
        if not target.is_file():
            raise SkillError("file_not_found", "файла нет на диске",
                             {"name": self.name, "file": rel})
        return target.read_bytes()

    def children(self, rel: str = "") -> list[dict[str, Any]]:
        """Прямые дети каталога: файлы и подкаталоги (для `directory/read`)."""
        base = "" if not rel else str(rel).replace("\\", "/").strip("/")
        if base:
            # Каталог должен существовать внутри навыка.
            target = self._resolve(base)
            if not target.is_dir():
                raise SkillError("not_a_directory", "это не каталог",
                                 {"name": self.name, "path": base})
        prefix = f"{base}/" if base else ""
        seen: dict[str, dict[str, Any]] = {}
        for item in self.files:
            if not item.path.startswith(prefix):
                continue
            rest = item.path[len(prefix):]
            if not rest:
                continue
            head, _, tail = rest.partition("/")
            if tail:
                seen.setdefault(head, {"name": head, "dir": True})
            else:
                seen.setdefault(head, {"name": head, "dir": False,
                                       "bytes": item.bytes,
                                       "sha256": item.sha256})
        return [seen[key] for key in sorted(seen)]

    # ---------------- запись в терминах протокола ----------------

    def entry(self, namespace: str = "") -> dict[str, Any]:
        """Запись навыка для `skills/list` и `skills/get` (SEP-2640).

        `uri` — ресурс `SKILL.md`; последний сегмент пути равен имени навыка.
        `resources` полон: перечислены ВСЕ файлы, включая сам `SKILL.md`.
        Абсолютные пути наружу не отдаются: клиенту они не нужны, а машина
        автора не должна уезжать в чужой контекст.
        """
        prefix = f"{namespace.strip('/')}/" if namespace.strip("/") else ""
        base = f"skill://{prefix}{self.name}"
        resources = []
        for item in self.files:
            resources.append({
                "uri": f"{base}/{item.path}",
                "digest": f"sha256:{item.sha256}",
                "size": item.bytes,
            })
        meta = {
            "io.modelcontextprotocol.skills/namespace": prefix.rstrip("/") or "",
            "io.modelcontextprotocol.skills/description_bytes": len(self.description),
        }
        if self.warnings:
            meta["ragraf/warnings"] = [w.get("code", "") for w in self.warnings]
        return {
            "uri": f"{base}/SKILL.md",
            "frontmatter": self.frontmatter,
            "resources": resources,
            "_meta": meta,
        }

    def summary(self, namespace: str = "") -> dict[str, Any]:
        """Короткая запись для каталога и отчёта: без полного манифеста."""
        return {
            "name": self.name,
            "uri": f"skill://"
                   f"{namespace.strip('/') + '/' if namespace.strip('/') else ''}"
                   f"{self.name}/SKILL.md",
            "description": self.description,
            "files": len(self.files),
            "bytes": self.total_bytes,
            "publishable": self.publishable,
            "reason": self.reason,
            "warnings": [w.get("code", "") for w in self.warnings],
        }


# ---------------------------------------------------------------------------
# Чтение каталога навыка
# ---------------------------------------------------------------------------


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def name_problem(name: str) -> str:
    """Пустая строка — имя годится; иначе причина отказа по правилам Agent Skills."""
    clean = str(name or "")
    if not clean:
        return "имя пусто"
    if len(clean) > 64:
        return "имя длиннее 64 символов"
    if clean != clean.lower():
        return "имя содержит заглавные буквы"
    if not NAME_RE.match(clean):
        return ("имя: только строчная латиница, цифры и дефис, без ведущего, "
                "хвостового и двойного дефиса")
    return ""


def slug(text: str) -> str:
    """Безопасное имя каталога: нижний регистр, дефисы, без двойных дефисов.

    Нужно для экспорта в харнессы, где идентификатор навыка — имя каталога
    (opencode): «Git Release» из frontmatter туда не годится.
    """
    low = str(text or "").strip().lower()
    low = re.sub(r"[^a-z0-9]+", "-", low).strip("-")
    low = re.sub(r"-{2,}", "-", low)
    return low[:64].strip("-") or "skill"


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Frontmatter YAML из начала файла: (словарь, остаток текста).

    Ошибка разбора — причина, а не пустой словарь: навык без читаемого
    frontmatter не публикуется, и вызывающий должен узнать почему.
    """
    stripped = text.lstrip("\ufeff")
    if not stripped.startswith("---"):
        raise SkillError("frontmatter_missing",
                         "SKILL.md не начинается с frontmatter (`---`)")
    lines = stripped.splitlines()
    end = None
    for index in range(1, len(lines)):
        if lines[index].strip() in ("---", "..."):
            end = index
            break
    if end is None:
        raise SkillError("frontmatter_unterminated",
                         "frontmatter не закрыт строкой `---`")
    block = "\n".join(lines[1:end])
    try:
        data = yaml.safe_load(block) or {}
    except yaml.YAMLError as exc:
        raise SkillError("frontmatter_invalid", f"frontmatter не разбирается: {exc}") from exc
    if not isinstance(data, dict):
        raise SkillError("frontmatter_not_mapping",
                         "frontmatter — не словарь ключ-значение")
    body = "\n".join(lines[end + 1:])
    return data, body


def _excluded(name: str) -> bool:
    """Служебный ли файл: учёт копий, резервная копия, мусор ОС."""
    if name in EXCLUDE_NAMES:
        return True
    lowered = name.lower()
    if lowered.endswith(EXCLUDE_SUFFIXES):
        return True
    if any(marker in lowered for marker in EXCLUDE_INFIX):
        return True
    return False


def _walk(root: pathlib.Path, warnings: list[dict[str, Any]]
          ) -> list[SkillFile]:
    """Обход каталога навыка: детерминированный порядок, без симлинков."""
    out: list[SkillFile] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        rel_dir = pathlib.Path(dirpath).relative_to(root)
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in dirnames:
            candidate = pathlib.Path(dirpath) / name
            if candidate.is_symlink():
                warnings.append({"code": "symlink_skipped", "path":
                                 str(rel_dir / name).replace("\\", "/")})
        dirnames[:] = [d for d in dirnames
                       if not (pathlib.Path(dirpath) / d).is_symlink()]
        for name in sorted(filenames):
            item = pathlib.Path(dirpath) / name
            rel = str(rel_dir / name).replace("\\", "/").lstrip("./")
            if _excluded(name):
                warnings.append({"code": "excluded_by_rule", "path": rel})
                continue
            if item.is_symlink():
                warnings.append({"code": "symlink_skipped", "path": rel})
                continue
            if not item.is_file():
                continue
            try:
                data = item.read_bytes()
            except OSError as exc:
                warnings.append({"code": "unreadable", "path": rel,
                                 "detail": type(exc).__name__})
                continue
            out.append(SkillFile(path=rel, bytes=len(data), sha256=digest(data)))
    return sorted(out, key=lambda item: item.path)


def scan_skill(root: str | pathlib.Path) -> Skill:
    """Прочитать каталог как навык. Отсутствие `SKILL.md` — не навык, а причина."""
    path = pathlib.Path(root).resolve()
    if not path.is_dir():
        raise SkillError("not_found", "каталога навыка нет", {"root": str(root)})
    body = path / "SKILL.md"
    if not body.is_file():
        raise SkillError("not_a_skill", "в каталоге нет SKILL.md",
                         {"root": str(root)})
    warnings: list[dict[str, Any]] = []
    text = body.read_text(encoding="utf-8", errors="replace")
    skill = Skill(name=path.name, root=path, frontmatter={}, description="")
    try:
        front, _ = parse_frontmatter(text)
        skill.frontmatter = front
        description = front.get("description")
        skill.description = str(description).strip() if description else ""
    except SkillError as exc:
        warnings.append({"code": exc.code, "detail": exc.message})
        skill.publishable = False
        skill.reason = exc.code

    skill.files = _walk(path, warnings)
    skill.warnings = warnings

    # Лимиты считаются по манифесту и называются числами.
    if len(skill.files) > MAX_FILES:
        skill.publishable = False
        skill.reason = skill.reason or "limits_exceeded"
        warnings.append({"code": "too_many_files", "files": len(skill.files),
                         "limit": MAX_FILES})
    if skill.total_bytes > MAX_BYTES:
        skill.publishable = False
        skill.reason = skill.reason or "limits_exceeded"
        warnings.append({"code": "too_large", "bytes": skill.total_bytes,
                         "limit": MAX_BYTES})

    # Имя: каталог и frontmatter обязаны совпадать, иначе URI перестаёт быть
    # адресом (последний сегмент пути = имя по SEP-2640).
    problem = name_problem(skill.name)
    if problem:
        skill.publishable = False
        skill.reason = skill.reason or "bad_name"
        warnings.append({"code": "bad_name", "detail": problem})
    declared = str(skill.frontmatter.get("name") or "").strip()
    if declared and declared != skill.name:
        skill.publishable = False
        skill.reason = skill.reason or "name_mismatch"
        warnings.append({"code": "name_mismatch",
                         "detail": f"каталог «{skill.name}», "
                                   f"frontmatter «{declared}»"})
    if not skill.description:
        # Навык без описания не показывается модели (opencode) и не
        # рекламируется клиенту (SEP): это не ошибка, но и не публикация.
        skill.publishable = False
        skill.reason = skill.reason or "no_description"
        warnings.append({"code": "no_description"})
    if not skill.publishable and not skill.reason:
        skill.reason = "not_publishable"
    return skill


def scan_root(root: str | pathlib.Path) -> tuple[list[Skill], list[dict[str, Any]]]:
    """Все навыки каталога: (навыки, отказы по каталогам без SKILL.md)."""
    path = pathlib.Path(root)
    skills: list[Skill] = []
    skipped: list[dict[str, Any]] = []
    if not path.is_dir():
        return skills, skipped
    for item in sorted(path.iterdir()):
        if not item.is_dir() or item.name in SKIP_DIRS:
            continue
        try:
            skills.append(scan_skill(item))
        except SkillError as exc:
            skipped.append({"name": item.name, "code": exc.code,
                            "detail": exc.message})
    return skills, skipped


def file_text(skill: Skill, rel: str, limit: int = 256 * 1024) -> str:
    """Текст файла для сверки с секретами: только текстовые расширения."""
    if pathlib.PurePosixPath(rel).suffix.lower() not in TEXT_SUFFIXES:
        return ""
    data = skill.read(rel)
    if len(data) > limit:
        return ""
    return data.decode("utf-8", errors="replace")


def expected(names: Iterable[str]) -> dict[str, str]:
    """Служебная мелочь для отчётов: имя → пустая строка (совместимость)."""
    return {name: "" for name in names}
