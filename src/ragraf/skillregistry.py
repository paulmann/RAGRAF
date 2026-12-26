"""Реестр источников навыков: корпус, харнессы, явные каталоги — в одном месте.

Зачем реестр. До обмена у навыков был один источник — `<корпус>/docs/skills`, и
вопрос «где ещё лежат навыки» не возникал. Как только навык стал единицей
переноса, источников стало много: каталог AutoClaw, каталог DSH, каталог
MultiTool, каталог Claude Code, явно названный каталог. Список источников и их
корней обязан существовать **один раз** — в `integrations/index.json`, рядом с
конфигурацией клиентов. Второй список в коде разошёлся бы с первым молча: в
интерфейсе источник есть, в экспорте нет (и наоборот).

Чем реестр НЕ является:
  * он не читает тела навыков без нужды — только каталог и `SKILL.md`;
  * он не переименовывает навыки и не разрушает коллизии: два источника с одним
    именем дают ДВА разных URI (`skill://<источник>/<имя>/SKILL.md`), потому что
    имя — метка, а идентификатор — URI (SEP-2640);
  * он не ходит в чужие профили глубже объявленных корней.

Границы: корень `~` разворачивается только в домашний каталог текущей учётной
записи; проектные корни — относительно корня корпуса. Каталог, которого нет,
остаётся в списке с причиной `no_dir`, а не исчезает: «источника нет» и
«источник есть, но пуст» — разные ответы.
"""

from __future__ import annotations

import json
import pathlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from . import skillpack

#: Схема ответа `skill_sources`.
SCHEMA = "ragraf.skillregistry/1"

#: Пространства имён, которые нельзя занимать харнессам: они наши.
RESERVED = {"corpus", "bundle"}

#: Расширение → MIME. Не полный справочник: нужен ровно тот, что клиент
#: показывает человеку, а `octet-stream` честно говорит «бинарь».
MIME = {
    ".md": "text/markdown",
    ".txt": "text/plain",
    ".json": "application/json",
    ".yaml": "application/yaml",
    ".yml": "application/yaml",
    ".toml": "application/toml",
    ".py": "text/x-python",
    ".ps1": "text/plain",
    ".sh": "text/x-shellscript",
    ".js": "text/javascript",
    ".ts": "text/typescript",
    ".html": "text/html",
    ".css": "text/css",
}


class RegistryError(RuntimeError):
    """Отказ реестра с машинным кодом причины."""

    def __init__(self, code: str, message: str = "", detail: dict | None = None):
        self.code = code
        self.message = message or code
        self.detail = detail or {}
        super().__init__(f"{code}: {self.message}")


def mime_of(rel: str) -> str:
    suffix = pathlib.PurePosixPath(rel).suffix.lower()
    return MIME.get(suffix, "application/octet-stream")


@dataclass
class Source:
    """Источник навыков: кто он, где корни и почему недоступен."""

    id: str
    label: str
    kind: str
    roots: list[pathlib.Path] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    native: str = ""
    restart_required: bool = False
    measured_at: str = ""
    note: str = ""
    skills: list[skillpack.Skill] = field(default_factory=list)
    skipped: list[dict[str, Any]] = field(default_factory=list)

    @property
    def available(self) -> bool:
        return bool(self.skills)

    def to_dict(self) -> dict[str, Any]:
        publishable = [s for s in self.skills if s.publishable]
        return {
            "id": self.id,
            "label": self.label,
            "kind": self.kind,
            "roots": [str(p) for p in self.roots],
            "missing_roots": list(self.missing),
            "available": self.available,
            "skills": len(self.skills),
            "publishable": len(publishable),
            "native": self.native,
            "restart_required": self.restart_required,
            "measured_at": self.measured_at,
            "note": self.note,
            "skipped": list(self.skipped),
            "warnings": [
                {"skill": s.name, "code": w.get("code", ""),
                 "path": w.get("path", "")}
                for s in self.skills for w in s.warnings
                if w.get("code") not in ("excluded_by_rule",)
            ],
            "reason": "" if self.available else
                      ("no_dir" if self.missing else "empty"),
        }


def expand(path: str, base: pathlib.Path) -> pathlib.Path:
    """Путь объявления: `~` — домашний каталог, относительный — от базы."""
    raw = str(path or "").strip()
    if raw.startswith("~"):
        return pathlib.Path.home() / raw[2:].replace("\\", "/") if len(raw) > 1 \
            else pathlib.Path.home()
    candidate = pathlib.Path(raw)
    return candidate if candidate.is_absolute() else (base / candidate)


def load_products(index_path: pathlib.Path) -> list[dict[str, Any]]:
    """Продукты из `integrations/index.json`; нет файла — пустой список."""
    try:
        data = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    products = data.get("products")
    return products if isinstance(products, list) else []


class Registry:
    """Собранные источники и операции над их навыками. Только чтение."""

    def __init__(self, sources: list[Source]):
        self.sources = sources

    # ---------------- сборка ----------------

    @classmethod
    def build(cls, corpus_root: str | pathlib.Path, *,
              integrations_path: str | pathlib.Path | None = None,
              extra_dirs: Iterable[str | pathlib.Path] = (),
              project_dir: str | pathlib.Path | None = None,
              include_unavailable: bool = True) -> Registry:
        corpus = pathlib.Path(corpus_root).resolve()
        project = pathlib.Path(project_dir).resolve() if project_dir else corpus
        sources: list[Source] = []

        corpus_dir = corpus / "docs" / "skills"
        source = Source(id="corpus", label="Навыки корпуса", kind="corpus",
                        roots=[corpus_dir], native="skill-md",
                        measured_at="2026-12-09",
                        note="каталог docs/skills индексируемого проекта")
        cls._scan_source(source)
        sources.append(source)

        index = pathlib.Path(integrations_path) if integrations_path else \
            corpus / "integrations" / "index.json"
        used = {"corpus"}
        for product in load_products(index):
            block = product.get("skills") or {}
            slug = str(product.get("slug") or "").strip()
            if not slug or slug in used:
                continue
            used.add(slug)
            roots_block = block.get("roots") or {}
            roots: list[pathlib.Path] = []
            for raw in (roots_block.get("global") or []):
                roots.append(expand(str(raw), project))
            for raw in (roots_block.get("project") or []):
                roots.append(expand(str(raw), project))
            # Дубли путей схлопываются: один каталог — один источник.
            unique: list[pathlib.Path] = []
            for item in roots:
                if all(str(item).lower() != str(other).lower() for other in unique):
                    unique.append(item)
            source = Source(
                id=slug, label=str(product.get("title") or slug), kind="harness",
                roots=unique,
                native=str(block.get("native") or ""),
                restart_required=bool(block.get("restart_required")),
                measured_at=str(block.get("measured_at") or ""),
                note=str(block.get("note") or ""),
            )
            cls._scan_source(source)
            sources.append(source)

        for item in extra_dirs:
            path = pathlib.Path(item)
            if not path.is_absolute():
                path = (pathlib.Path.cwd() / path)
            source = Source(id="dir", label="Явно указанный каталог", kind="dir",
                            roots=[path.resolve()], native="skill-md")
            cls._scan_source(source)
            sources.append(source)

        if not include_unavailable:
            sources = [s for s in sources if s.available]
        return cls(sources)

    @staticmethod
    def _scan_source(source: Source) -> None:
        seen: set[str] = set()
        for root in source.roots:
            if not root.is_dir():
                source.missing.append(str(root))
                continue
            skills, skipped = skillpack.scan_root(root)
            for item in skills:
                # Один навык в двух корнях одного источника — один раз
                # (первый корень выигрывает: он ближе к «своему» профилю).
                if item.name in seen:
                    continue
                seen.add(item.name)
                source.skills.append(item)
            source.skipped.extend(skipped)
        source.skills.sort(key=lambda s: s.name)

    # ---------------- выборка ----------------

    def pairs(self) -> list[tuple[Source, skillpack.Skill]]:
        return [(source, skill) for source in self.sources
                for skill in source.skills]

    def publishable(self) -> list[tuple[Source, skillpack.Skill]]:
        return [(s, k) for s, k in self.pairs() if k.publishable]

    def catalog(self) -> dict[str, Any]:
        """Что есть по источникам: числа, корни, причины и предупреждения."""
        sources = [s.to_dict() for s in self.sources]
        total = sum(int(item["skills"]) for item in sources)
        publishable = sum(int(item["publishable"]) for item in sources)
        return {
            "schema": SCHEMA,
            "sources": sources,
            "total_sources": len(sources),
            "available_sources": sum(1 for s in self.sources if s.available),
            "total_skills": total,
            "publishable_skills": publishable,
            "note": ("навык без описания, с негодным именем или с расхождением "
                     "каталога и frontmatter НЕ публикуется по skill:// — "
                     "причина называна в warnings; перенос файлов при этом "
                     "возможен"),
        }

    def find(self, name: str, source_id: str = "") -> list[tuple[Source, skillpack.Skill]]:
        clean = str(name or "").strip()
        return [(s, k) for s, k in self.pairs()
                if k.name == clean and (not source_id or s.id == source_id)]

    def resolve(self, uri: str) -> tuple[Source, skillpack.Skill]:
        """URI навыка → (источник, навык). Ошибка называет, что именно не так."""
        raw = str(uri or "").strip()
        if not raw.startswith("skill://"):
            raise RegistryError("bad_scheme", "URI навыка должен начинаться "
                                             "с `skill://`", {"uri": raw})
        rest = raw[len("skill://"):].strip("/")
        parts = [p for p in rest.split("/") if p]
        if not parts or parts[-1] != "SKILL.md":
            raise RegistryError("bad_uri", "URI навыка указывает на SKILL.md: "
                                           "`skill://<источник>/<имя>/SKILL.md`",
                                {"uri": raw})
        body = parts[:-1]
        if not body:
            raise RegistryError("bad_uri", "в URI нет имени навыка", {"uri": raw})
        name = body[-1]
        namespace = "/".join(body[:-1])
        candidates = self.pairs()
        if namespace:
            candidates = [(s, k) for s, k in candidates if s.id == namespace]
        else:
            # Без пространства имён ищем по имени: совпадение обязано быть
            # единственным, иначе ответ был бы догадкой.
            candidates = [(s, k) for s, k in candidates if k.name == name]
            if len({s.id for s, _ in candidates}) > 1:
                raise RegistryError(
                    "ambiguous", "навык с таким именем есть в нескольких "
                                 "источниках: назовите источник в URI",
                    {"name": name, "sources": sorted({s.id for s, _ in candidates})})
        for source, skill in candidates:
            if skill.name == name:
                return source, skill
        raise RegistryError(
            "skill_not_found", "навыка с таким URI нет",
            {"uri": raw,
             "available": sorted({f"{s.id}/{k.name}" for s, k in candidates})[:20]})

    def entry(self, uri: str, *, require_publishable: bool = True) -> dict[str, Any]:
        source, skill = self.resolve(uri)
        if require_publishable and not skill.publishable:
            raise RegistryError(
                "skill_not_publishable",
                f"навык не публикуется по skill://: {skill.reason}",
                {"name": skill.name, "source": source.id,
                 "reason": skill.reason,
                 "warnings": [w.get("code", "") for w in skill.warnings]})
        data = skill.entry(source.id)
        data["_meta"]["io.modelcontextprotocol.skills/source"] = source.id
        data["_meta"]["io.modelcontextprotocol.skills/harness"] = source.label
        return data

    def listing(self, namespace: str = "", limit: int = 0,
                offset: int = 0) -> tuple[list[dict[str, Any]], int]:
        """Страница записей для `skills/list`: (записи, следующий offset)."""
        rows = [(s, k) for s, k in self.publishable()
                if not namespace or s.id == namespace]
        width = int(limit or 0)
        start = max(0, int(offset or 0))
        page = rows[start:start + width] if width > 0 else rows[start:]
        next_offset = start + len(page)
        if next_offset >= len(rows):
            next_offset = 0
        return [k.entry(s.id) for s, k in page], next_offset

    def read(self, uri: str) -> dict[str, Any]:
        """Содержимое файла навыка по URI: байты, MIME, размер, хэш."""
        raw = str(uri or "").strip().rstrip("/")
        if not raw.startswith("skill://"):
            raise RegistryError("bad_scheme", "URI должен начинаться с `skill://`",
                                {"uri": raw})
        parts = [p for p in raw[len("skill://"):].split("/") if p]
        if len(parts) < 3:
            raise RegistryError("bad_uri", "URI файла: "
                                            "`skill://<источник>/<имя>/<файл>`",
                                {"uri": raw})
        # Навык ищется по URI его SKILL.md, а файл — уже внутри навыка: так
        # чтение файла не требует второго правильного разбора пути.
        source, skill = self.resolve(f"skill://{parts[0]}/{parts[1]}/SKILL.md")
        rel = "/".join(parts[2:])
        if not skill.publishable:
            raise RegistryError("skill_not_publishable",
                                f"навык не публикуется: {skill.reason}",
                                {"name": skill.name, "reason": skill.reason})
        data = None
        try:
            data = skill.read(rel)
        except skillpack.SkillError as exc:
            raise RegistryError(exc.code, exc.message, exc.detail) from exc
        binary = b"\x00" in data
        payload = {
            "uri": uri,
            "name": rel.rsplit("/", 1)[-1],
            "path": rel,
            "mimeType": mime_of(rel),
            "bytes": len(data),
            "sha256": skillpack.digest(data),
            "source": source.id,
            "binary": binary,
        }
        if binary:
            import base64

            payload["blob"] = base64.b64encode(data).decode("ascii")
        else:
            payload["text"] = data.decode("utf-8", errors="replace")
        return payload

    def directory(self, uri: str) -> list[dict[str, Any]]:
        """Прямые дети каталога навыка, адреса — в том же пространстве имён."""
        raw = str(uri or "").strip().rstrip("/")
        if not raw.startswith("skill://"):
            raise RegistryError("bad_scheme", "URI должен начинаться с `skill://`",
                                {"uri": raw})
        rest = raw[len("skill://"):]
        parts = [p for p in rest.split("/") if p]
        if len(parts) < 2:
            raise RegistryError("bad_uri", "URI каталога: "
                                           "`skill://<источник>/<имя>[/<каталог>]`",
                                {"uri": raw})
        name = parts[1]
        rel = "/".join(parts[2:])
        source, skill = self.resolve(f"skill://{parts[0]}/{name}/SKILL.md")
        out = []
        try:
            children = skill.children(rel)
        except skillpack.SkillError as exc:
            raise RegistryError(exc.code, exc.message, exc.detail) from exc
        for child in children:
            base = f"skill://{source.id}/{skill.name}"
            tail = f"{rel}/{child['name']}" if rel else child["name"]
            out.append({
                "uri": f"{base}/{tail}",
                "name": child["name"],
                "mimeType": ("inode/directory" if child.get("dir")
                             else mime_of(child["name"])),
            })
        return out


def registry_from_config(cfg, *, extra_dirs: Iterable[str] = ()) -> Registry:
    """Реестр по конфигу корпуса: один способ сборки для CLI, MCP и панели."""
    root = pathlib.Path(getattr(cfg, "root", "."))
    return Registry.build(
        root,
        integrations_path=root / "integrations" / "index.json",
        extra_dirs=extra_dirs,
        project_dir=root,
    )
