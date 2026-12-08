"""Словарь понятий корпуса: русская формулировка → идентификатор (W4).

ЗАМЕР 30.11.2026 (корпус CONBAT): два из трёх содержательных вопросов на
русском языке не нашли ожидаемого символа. «политика разряда» приносила
документы вместо класса `DischargePolicy`, «версия прошивки» — вместо
`VER_label`. Причина не в поиске, а в словаре: лексический канал ищет ТЕ ЖЕ
слова, что в запросе, а идентификатор в коде записан латиницей и слитно.

ЧТО ЭТО. Необязательный словарь понятий, который лежит В КОРПУСЕ и написан
человеком, знающим предметную область:

    # synonyms.yaml рядом с конфигом корпуса (или в его корне)
    terms:
      - match: ["политика разряда", "разряд аккумулятора"]
        add:   ["DischargePolicy", "discharge"]
      - match: ["версия прошивки"]
        add:   ["VER_label", "firmware_version"]

ПОЧЕМУ СЛОВАРЬ, А НЕ СТЕММИНГ. Стемминг русских словоформ — догадка о языке:
он не знает, что «разряд» в этом проекте называется `DischargePolicy`, а в
соседнем — `BatteryMode`. Словарь — утверждение о предметной области, и его
можно проверить: каждая пара видна в конфиге корпуса и в ответе
(`synonyms_applied`). Автоматическая нормализация здесь была бы подгонкой
поиска под один корпус, что правилами проекта запрещено.

ГРАНИЦЫ. Словарь только ДОБАВЛЯЕТ слова к запросу и никогда не заменяет
исходные: если совпадения нет, поиск работает как раньше. Ошибка чтения
словаря не роняет поиск — причина называется в ответе.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import util

#: Имена файла словаря: рядом с корпусом или в его служебном каталоге.
FILENAMES = ("synonyms.yaml", "synonyms.yml")


@dataclass
class Concepts:
    """Загруженный словарь: правила и причина, если он не прочитан."""

    rules: list[tuple[list[str], list[str]]] = field(default_factory=list)
    source: str = ""
    error: str = ""

    def expand(self, query: str) -> tuple[str, list[str]]:
        """(добавка к запросу, сработавшие понятия)."""
        text = util.to_posix(query or "").lower().replace("ё", "е")
        if not text or not self.rules:
            return "", []
        added: list[str] = []
        hits: list[str] = []
        for match, words in self.rules:
            for phrase in match:
                needle = str(phrase or "").lower().replace("ё", "е").strip()
                if needle and needle in text:
                    hits.append(str(phrase))
                    for word in words:
                        if word not in added:
                            added.append(word)
                    break
        return " ".join(added), hits


def locate(root: Path) -> Path | None:
    """Где лежит словарь корпуса: корень, затем `.ragraf`."""
    for base in (Path(root), Path(root) / ".ragraf"):
        for name in FILENAMES:
            candidate = base / name
            try:
                if candidate.is_file():
                    return candidate
            except OSError:
                continue
    return None


def load(root: Path) -> Concepts:
    """Прочитать словарь корпуса. Нет файла — пустой словарь без ошибки."""
    path = locate(root)
    if path is None:
        return Concepts()
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover — PyYAML объявлен зависимостью
        return Concepts(source=str(path), error=f"PyYAML недоступен: {exc}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001 — причина называется, поиск продолжается
        return Concepts(source=str(path), error=f"{type(exc).__name__}: {exc}")
    rules: list[tuple[list[str], list[str]]] = []
    raw_terms = data.get("terms") if isinstance(data, dict) else None
    for item in raw_terms or []:
        if not isinstance(item, dict):
            continue
        match = item.get("match")
        add = item.get("add")
        matches = [str(m) for m in (match if isinstance(match, list) else [match]) if m]
        words = [str(w) for w in (add if isinstance(add, list) else [add]) if w]
        if matches and words:
            rules.append((matches, words))
    return Concepts(rules=rules, source=str(path))
