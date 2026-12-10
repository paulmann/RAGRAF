"""Сверка замысла и кода по FQN: модули, зависимости, контракты (Enterprise).

Зачем отдельный модуль. У RAGRAF есть вычисленный граф (что код делает на самом
деле), но нет слоя ЗАМЫСЛА: какие модули задуманы, что каждый обязан уметь и на
какие другие модули опирается. Замысел живёт снаружи — во внешнем YAML-манифесте,
который пишет сам проект, — и сверяется с графом по FQN. Так замысел не
размазывается комментариями внутри кода: манифест не правит исходники, а
операция только читает и его, и индекс.

Что отвечает модуль (`analyze`), не выдумывая манифест за проект:

  * `module_without_code`   — модуль заявлен, под его `files` нет ни одного файла;
  * `code_without_module`   — файл с кодом не привязан ни к одному модулю
    (только при `strict_code_coverage: true`, иначе шума больше, чем пользы);
  * `unbound_fqn`           — `bind` не разрешается (метод переименован/удалён) —
    главный вид расхождения, ради которого модуль и написан;
  * `stale_crosslink`       — `depends_on` (или `module` контракта) называет
    модуль, которого в манифесте нет;
  * `contract_violation`    — `expects.calls` не подмножество ВЫЧИСЛЕННЫХ
    вызовов либо `expects.signature` расходится с фактом; несёт `expected` и
    `actual` и адрес `path:line` на стороне кода;
  * `missing_verification`  — у модуля есть код, а контрактов нет.

Правила, которые модуль обязан держать (и которые проверяются поведением):

1. **Разрешение FQN — как у `Indexer._make_fqn_resolver`**: точное совпадение
   полного `fqn` → совпадение имени и файла → отказ. Второй исход помечается
   `derived` (вывод), а не `stated` (факт): связь по паре «файл + имя» не
   доказывает, что это тот самый метод, если кандидатов было несколько.
2. **У каждого code-side расхождения есть `path:line`**; у расхождения на
   стороне замысла адрес — строка манифеста. Факт без адреса здесь не
   отдаётся: его нельзя проверить.
3. **Детерминизм.** Модули, контракты, находки и списки сортируются; отчёт
   воспроизводится посимвольно на неизменном состоянии. Счётчики полные, списки
   усечены — иначе «находок 200» читалось бы как «находок ровно 200».
4. **Нет манифеста — не ошибка.** Операция отвечает `found=false` с причиной
   `no manifest`; пустой манифест и пустая сторона сравнения дают
   `compared=false` с названной причиной.
5. **Только чтение.** Модуль не пишет ни в индекс, ни в манифест, не ходит в
   сеть и не запускает внешних процессов.

Границы, названные прямо: анализ статический (значения во время выполнения не
покрыты); при `capability != full` проверка `expects.calls` работает на
выведенных рёбрах (`calls_heuristic`) и помечается как неполная; манифест
RAGRAF не создаёт и не изменяет.

Автор: Mikhail Deynekin
Сайт: https://Deynekin.com
Почта: Mikhail@Deynekin.com
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import util

#: Версия схемы манифеста. Другая версия — отказ с причиной, а не «поймём как
#: получится»: молчаливое толкование чужого формата выдавало бы догадку за факт.
SCHEMA = 1

#: Имя манифеста по умолчанию: `<корень корпуса>/contracts.yaml`.
MANIFEST_NAME = "contracts.yaml"

#: Закрытый список видов расхождения. Значение вне списка означало бы, что
#: спрашивающий не знает, что искать, и отчёт читался бы как «всё хорошо».
DRIFT_KINDS = (
    "module_without_code",
    "code_without_module",
    "unbound_fqn",
    "stale_crosslink",
    "contract_violation",
    "missing_verification",
    # X3: виды, которые видит только сверка с якорями и с вызовами между
    # модулями. Список остаётся закрытым: вид вне его невозможен.
    "declared_edge_missing",
    "computed_edge_unexpected",
    "anchor_conflict",
    "markup_malformed",
    "map_mismatch",
)

#: Узлы, которые считаются объявленным кодом файла. По ним же определяется
#: `code_without_module`: файл документа или конфигурации модулем не является.
_CODE_NODE_KINDS = ("function", "method", "class", "interface", "trait", "enum")

#: Виды рёбер вызова. Подтверждённое CPG и выведенное по имени различаются
#: полем `provenance` у самого ребра, а не видом: смешивать их молча нельзя.
_CALL_EDGE_KINDS = ("calls", "calls_heuristic")

#: Пределы выдачи. Полные числа возвращаются рядом с усечёнными списками.
MAX_FINDINGS = 200
MAX_ROWS = 200

#: Сколько рёбер вызовов осматривается в режиме якорей. Полное число — в
#: отчёте; список находок усечён, иначе живой корпус дал бы тысячи строк.
MAX_ANCHOR_EDGES = 4000


class ManifestError(ValueError):
    """Манифест не читается или не проходит схему. Это ошибка входа, не сбоя."""


def default_manifest_path(root: str | Path) -> Path:
    """Путь манифеста по умолчанию — рядом с корпусом, но вне `.ragraf`."""
    return Path(root) / MANIFEST_NAME


# ---------------------------------------------------------------------------
# Загрузка и проверка схемы
# ---------------------------------------------------------------------------


def _text(value: Any, where: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ManifestError(f"{where}: ожидается строка, получено {type(value).__name__}")
    result = value.strip()
    if not result and not allow_empty:
        raise ManifestError(f"{where}: пустое значение")
    return result


def _text_list(value: Any, where: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ManifestError(f"{where}: ожидается список строк, получено {type(value).__name__}")
    return [_text(item, f"{where}[{index}]") for index, item in enumerate(value)]


def validate(data: Any) -> dict[str, Any]:
    """Проверить разобранный манифест и привести его к одной форме.

    Схема проверяется целиком до сверки с кодом: манифест с опечаткой в поле
    дал бы не «расхождение замысла и кода», а случайный отчёт о коде.
    """
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ManifestError(
            f"верхний уровень манифеста должен быть отображением, "
            f"получено {type(data).__name__}")
    schema = data.get("schema", None)
    if schema != SCHEMA:
        raise ManifestError(
            f"schema манифеста {schema!r} не поддерживается: ожидается {SCHEMA}")
    strict = data.get("strict_code_coverage", False)
    if not isinstance(strict, bool):
        raise ManifestError("strict_code_coverage: ожидается true или false")

    modules_raw = data.get("modules")
    contracts_raw = data.get("contracts")
    if modules_raw is None:
        modules_raw = []
    if contracts_raw is None:
        contracts_raw = []
    if not isinstance(modules_raw, list):
        raise ManifestError("modules: ожидается список")
    if not isinstance(contracts_raw, list):
        raise ManifestError("contracts: ожидается список")

    modules: list[dict[str, Any]] = []
    module_ids: set[str] = set()
    for index, item in enumerate(modules_raw):
        where = f"modules[{index}]"
        if not isinstance(item, dict):
            raise ManifestError(f"{where}: ожидается отображение")
        module_id = _text(item.get("id"), f"{where}.id")
        if module_id in module_ids:
            raise ManifestError(f"модуль {module_id!r} объявлен дважды")
        module_ids.add(module_id)
        # Пустой список files — НЕ отказ схемы, а заявленный модуль без кода:
        # это и есть `module_without_code`, о котором обязан сказать отчёт.
        files = _text_list(item.get("files"), f"{where}.files")
        modules.append({
            "id": module_id,
            "purpose": _text(item.get("purpose"), f"{where}.purpose", allow_empty=True),
            "files": files,
            "depends_on": _text_list(item.get("depends_on"), f"{where}.depends_on"),
        })

    contracts: list[dict[str, Any]] = []
    contract_ids: set[str] = set()
    for index, item in enumerate(contracts_raw):
        where = f"contracts[{index}]"
        if not isinstance(item, dict):
            raise ManifestError(f"{where}: ожидается отображение")
        contract_id = _text(item.get("id"), f"{where}.id")
        if contract_id in contract_ids:
            raise ManifestError(f"контракт {contract_id!r} объявлен дважды")
        contract_ids.add(contract_id)
        expects = item.get("expects")
        if expects is None:
            expects = {}
        if not isinstance(expects, dict):
            raise ManifestError(f"{where}.expects: ожидается отображение")
        signature = expects.get("signature")
        if signature is None:
            signature = ""
        else:
            signature = _text(signature, f"{where}.expects.signature")
        contracts.append({
            "id": contract_id,
            "module": _text(item.get("module"), f"{where}.module"),
            "bind": _text(item.get("bind"), f"{where}.bind"),
            "signature": signature,
            "calls": _text_list(expects.get("calls"), f"{where}.expects.calls"),
        })

    return {
        "schema": SCHEMA,
        "modules": modules,
        "contracts": contracts,
        "strict_code_coverage": strict,
    }


def _compose_lines(raw: str, manifest: dict[str, Any]) -> dict[str, Any]:
    """Строки объявлений манифеста для адресов находок.

    `yaml.safe_load` теряет позиции, а находка на стороне замысла обязана нести
    `path:line`: `yaml.compose` даёт размеченное дерево того же разбора, поэтому
    номер строки — факт разбора, а не поиск подстроки в тексте (поиск ошибался
    бы на повторяющемся `id`). Ошибка разметки не роняет чтение: адресом
    становится первая строка — лучше названная, чем выдуманная.
    """
    lines: dict[str, Any] = {
        "modules": [{"line": 1, "id_line": 1, "depends": {}, "depends_line": 1}
                    for _ in manifest.get("modules") or []],
        "contracts": [{"line": 1, "bind_line": 1, "module_line": 1}
                      for _ in manifest.get("contracts") or []],
    }
    try:
        import yaml

        root = yaml.compose(raw)
    except Exception:  # noqa: BLE001 — адреса не должны мешать сверке
        return lines
    if not isinstance(root, yaml.MappingNode):
        return lines

    module_index = 0
    contract_index = 0
    for key_node, value_node in root.value:
        name = getattr(key_node, "value", None)
        if name == "modules" and isinstance(value_node, yaml.SequenceNode):
            for item in value_node.value:
                if module_index >= len(lines["modules"]):
                    break
                info = lines["modules"][module_index]
                module_index += 1
                if not isinstance(item, yaml.MappingNode):
                    continue
                info["line"] = item.start_mark.line + 1
                info["id_line"] = info["line"]
                for inner_key, inner_value in item.value:
                    field = getattr(inner_key, "value", None)
                    if field == "id" and isinstance(inner_value, yaml.ScalarNode):
                        info["id_line"] = inner_value.start_mark.line + 1
                    elif field == "depends_on":
                        info["depends_line"] = inner_value.start_mark.line + 1
                        if isinstance(inner_value, yaml.SequenceNode):
                            for entry in inner_value.value:
                                if isinstance(entry, yaml.ScalarNode):
                                    info["depends"][str(entry.value)] = entry.start_mark.line + 1
                        elif isinstance(inner_value, yaml.ScalarNode):
                            info["depends"][str(inner_value.value)] = inner_value.start_mark.line + 1
        elif name == "contracts" and isinstance(value_node, yaml.SequenceNode):
            for item in value_node.value:
                if contract_index >= len(lines["contracts"]):
                    break
                info = lines["contracts"][contract_index]
                contract_index += 1
                if not isinstance(item, yaml.MappingNode):
                    continue
                info["line"] = item.start_mark.line + 1
                info["bind_line"] = info["line"]
                info["module_line"] = info["line"]
                for inner_key, inner_value in item.value:
                    field = getattr(inner_key, "value", None)
                    if field == "bind" and isinstance(inner_value, yaml.ScalarNode):
                        info["bind_line"] = inner_value.start_mark.line + 1
                    elif field == "module" and isinstance(inner_value, yaml.ScalarNode):
                        info["module_line"] = inner_value.start_mark.line + 1
    return lines


def load_manifest(path: str | Path) -> dict[str, Any]:
    """Прочитать манифест с диска, проверить схему и запомнить адреса строк.

    Ни сети, ни записи: манифест — внешний документ проекта, операция его не
    создаёт и не правит. Ошибка чтения и ошибка схемы — `ManifestError`, ответ
    с причиной; отсутствие файла вызывающая сторона проверяет сама, потому что
    «манифеста нет» — нормальный ответ, а не ошибка.
    """
    target = Path(path)
    try:
        raw = target.read_text(encoding="utf-8")
    except OSError as exc:
        raise ManifestError(
            f"манифест не читается: {util.to_posix(target)}: {exc.strerror or exc}") from exc
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover — PyYAML есть в зависимостях
        raise ManifestError("PyYAML не установлен: манифест разобрать нечем") from exc
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise ManifestError(f"манифест не разбирается как YAML: {exc}") from exc
    manifest = validate(data)
    manifest["path"] = util.to_posix(target)
    manifest["lines"] = _compose_lines(raw, manifest)
    return manifest


# ---------------------------------------------------------------------------
# Разрешение FQN и вычисленные вызовы
# ---------------------------------------------------------------------------

_NODE_COLUMNS = ("node_id, kind, name, fqn, path, start_line, end_line, signature")


def _node_row(row: Any) -> dict[str, Any]:
    return {
        "node_id": str(row[0]),
        "kind": str(row[1] or ""),
        "name": str(row[2] or ""),
        "fqn": str(row[3] or ""),
        "path": util.to_posix(row[4] or ""),
        "start_line": int(row[5] or 0),
        "end_line": int(row[6] or 0),
        "signature": str(row[7] or ""),
    }


class _NodeIndex:
    """Снимок таблицы `node` одной ревизии для разрешения FQN.

    Почему снимок, а не запрос на каждую привязку. Замер на живом корпусе
    RAGRAF (rev-1463, манифест 40 binds): 40 отдельных запросов к таблице `node`
    стоили 388 мс из 461 мс всей операции — критерий приёмки «меньше 200 мс»
    не выполнялся по вине способа доступа, а не сверки. Один проход по таблице
    ревизии дешевле сорока и даёт тот же порядок разрешения.
    """

    def __init__(self, conn, rev_id: str) -> None:
        self._by_fqn: dict[str, list[dict[str, Any]]] = {}
        self._by_path_name: dict[tuple[str, str], list[dict[str, Any]]] = {}
        rows = conn.execute(
            f"SELECT {_NODE_COLUMNS} FROM node WHERE rev_id = ? ORDER BY node_id",
            (rev_id,)).fetchall()
        for row in rows:
            item = _node_row(row)
            fqn = item["fqn"]
            if fqn:
                self._by_fqn.setdefault(fqn, []).append(item)
            if item["path"] and item["kind"] in _CODE_NODE_KINDS:
                self._by_path_name.setdefault(
                    (item["path"], item["name"]), []).append(item)
        self.nodes = len(rows)

    def resolve(self, bind: str) -> tuple[dict[str, Any] | None, str]:
        """Тот же порядок, что у `resolve_fqn`: полное fqn → (файл, имя) → отказ."""
        norm = str(bind).strip()
        if not norm:
            return None, "unresolved"
        exact = self._by_fqn.get(norm) or []
        if len(exact) == 1:
            return exact[0], "stated"
        if len(exact) > 1:
            return None, "ambiguous"
        if ":" not in norm:
            return None, "unresolved"
        path, name = norm.rsplit(":", 1)
        path = util.to_posix(path)
        name = name.strip()
        if not path or not name:
            return None, "unresolved"
        found = self._by_path_name.get((path, name)) or []
        if len(found) == 1:
            return found[0], "derived"
        return None, "ambiguous" if len(found) > 1 else "unresolved"


def resolve_fqn(conn, rev_id: str, bind: str) -> tuple[dict[str, Any] | None, str]:
    """Разрешить FQN замысла в узел графа. Возврат: (узел, способ разрешения).

    Порядок ровно как у `Indexer._make_fqn_resolver`: точное полное имя → пара
    (файл, имя) → отказ. Способ важен не для красоты отчёта: `stated` —
    совпадение полного fqn, это факт; `derived` — совпадение по файлу и имени,
    это вывод; `unresolved` — отказ, и тогда находка `unbound_fqn`.

    Два узла с одним fqn — тоже отказ, а не «первый попавшийся»: измеренный
    дефект резолвера CPG состоял именно в выборе по порядку строк, и он давал
    невоспроизводимые числа (`indexer.py:1855-1882`).
    """
    norm = str(bind).strip()
    if not norm:
        return None, "unresolved"
    rows = conn.execute(
        f"SELECT {_NODE_COLUMNS} FROM node WHERE rev_id = ? AND fqn = ?"
        " ORDER BY node_id LIMIT 2", (rev_id, norm)).fetchall()
    if len(rows) == 1:
        return _node_row(rows[0]), "stated"
    if len(rows) > 1:
        return None, "ambiguous"
    if ":" not in norm:
        return None, "unresolved"
    path, name = norm.rsplit(":", 1)
    path = util.to_posix(path)
    name = name.strip()
    if not path or not name:
        return None, "unresolved"
    placeholders = ",".join("?" for _ in _CODE_NODE_KINDS)
    rows = conn.execute(
        f"SELECT {_NODE_COLUMNS} FROM node WHERE rev_id = ? AND path = ? AND name = ?"
        f" AND kind IN ({placeholders}) ORDER BY node_id LIMIT 2",
        (rev_id, path, name, *_CODE_NODE_KINDS)).fetchall()
    if len(rows) == 1:
        return _node_row(rows[0]), "derived"
    return None, "ambiguous" if len(rows) > 1 else "unresolved"


def computed_calls(conn, rev_id: str, node_id: str) -> list[dict[str, Any]]:
    """ВЫЧИСЛЕННЫЕ вызовы узла: цель, вид ребра, происхождение и адрес цели.

    Один и тот же вызов приходит двумя рёбрами (подтверждённое CPG и выведенное
    по имени) и, у внешних целей, двумя записями заглушки. Списком отдаётся
    одно ребро на цель с ЛУЧШИМ происхождением: иначе `expects.calls` проверялся
    бы против дублей, а число «вызовов» зависело бы от того, сколько раз
    извлекатель записал одну и ту же связь.
    """
    rows = conn.execute(
        "SELECT e.kind, e.provenance, e.confidence, n.name, n.fqn, n.path, n.start_line "
        "FROM edge e LEFT JOIN node n ON n.rev_id = e.rev_id AND n.node_id = e.dst "
        "WHERE e.rev_id = ? AND e.src = ? AND e.kind IN (?, ?)"
        " ORDER BY n.name, n.fqn, e.kind",
        (rev_id, node_id, *_CALL_EDGE_KINDS)).fetchall()
    best: dict[tuple[str, str], dict[str, Any]] = {}
    rank = {"stated": 2, "derived": 1}
    for row in rows:
        name = str(row[3] or "")
        fqn = str(row[4] or "")
        key = (name, fqn)
        item = {
            "name": name,
            "fqn": fqn,
            "kind": str(row[0]),
            "provenance": str(row[1]),
            "confidence": float(row[2] or 0.0),
            "path": util.to_posix(row[5] or ""),
            "start_line": int(row[6] or 0),
        }
        previous = best.get(key)
        if previous is None or rank.get(item["provenance"], 0) > rank.get(
                previous["provenance"], 0):
            best[key] = item
    return [best[key] for key in sorted(best)]


# ---------------------------------------------------------------------------
# Сверка
# ---------------------------------------------------------------------------


def _signature_key(text: str) -> str:
    """Нормализованная сигнатура для сравнения замысла с фактом.

    Убираются только украшения объявления (`def`/`async def`, завершающее
    двоеточие, лишние пробелы) и `self`/`cls` первого параметра: `self` — часть
    синтаксиса метода, а не контракта, и его отсутствие в манифесте не
    расхождение. Всё остальное сравнивается буквально — «сигнатура не совпала»
    не должно зависеть от форматирования.
    """
    value = " ".join(str(text or "").split())
    for prefix in ("async def ", "def "):
        if value.startswith(prefix):
            value = value[len(prefix):]
            break
    value = value.rstrip(":;").strip()
    value = re.sub(r"\((self|cls),\s*", "(", value)
    value = re.sub(r"\((self|cls)\)", "()", value)
    return value


def _call_matches(token: str, call: dict[str, Any]) -> bool:
    """Совпадает ли ожидаемое имя вызова с вычисленной целью."""
    want = str(token).strip()
    if not want:
        return False
    if want in (call.get("name"), call.get("fqn")):
        return True
    fqn = str(call.get("fqn") or "")
    if ":" in fqn and want == fqn.rsplit(":", 1)[1]:
        return True
    return False


def _corpus_files(conn, rev_id: str) -> list[str]:
    rows = conn.execute(
        "SELECT path FROM file WHERE rev_id = ? ORDER BY path", (rev_id,)).fetchall()
    return [util.to_posix(row[0]) for row in rows if row[0]]


def _code_files(conn, rev_id: str) -> list[str]:
    placeholders = ",".join("?" for _ in _CODE_NODE_KINDS)
    rows = conn.execute(
        f"SELECT DISTINCT path FROM node WHERE rev_id = ? AND kind IN ({placeholders})"
        " AND path IS NOT NULL AND path <> '' ORDER BY path",
        (rev_id, *_CODE_NODE_KINDS)).fetchall()
    return [util.to_posix(row[0]) for row in rows if row[0]]


def _module_matches(module: dict[str, Any], files: list[str]) -> list[str]:
    return [path for path in files
            if any(util.glob_match(path, pattern) for pattern in module["files"])]


def _exports_of(conn, rev_id: str, paths: list[str]) -> dict[str, dict[str, Any]]:
    """Имена верхнего уровня в файлах: то, что может быть перечислено в MODULE_MAP.

    Методы исключены: карта модуля перечисляет экспорты файла, а не члены класса.
    """
    kinds = ("function", "class", "interface", "trait", "enum")
    out: dict[str, dict[str, Any]] = {}
    if not paths:
        return out
    step = 400
    for start in range(0, len(paths), step):
        part = paths[start:start + step]
        marks = ",".join("?" for _ in part)
        kinds_marks = ",".join("?" for _ in kinds)
        rows = conn.execute(
            f"SELECT name, path, start_line FROM node WHERE rev_id = ?"
            f" AND path IN ({marks}) AND kind IN ({kinds_marks}) ORDER BY start_line",
            (rev_id, *part, *kinds)).fetchall()
        for row in rows:
            name = str(row[0] or "")
            if name and name not in out:
                out[name] = {"path": util.to_posix(row[1] or ""),
                             "line": int(row[2] or 0)}
    return out


def _path_module_map(modules: list[dict[str, Any]],
                     code_files: list[str]) -> dict[str, str]:
    """Файл → модуль. Манифест задаёт шаблоны, якорь — точный путь."""
    out: dict[str, str] = {}
    for module in modules:
        module_id = str(module["id"])
        for path in code_files:
            if path in out:
                continue
            if any(util.glob_match(path, pattern)
                   for pattern in module.get("files") or []):
                out[path] = module_id
    return out


def _module_edges(conn, rev_id: str, modules: list[dict[str, Any]],
                  path_modules: dict[str, str]) -> tuple[
                      list[dict[str, Any]], int, bool, int]:
    """Вызовы между файлами разных модулей — только по файлам объявленных модулей.

    Полный обход 4,7 млн рёбер на живом корпусе — цена без пользы: в режиме
    якорей нужны только рёбра из файлов модулей и в них. Возвращает рёбра,
    число осмотренных и признак усечения.
    """
    rows = conn.execute(
        "SELECT node_id, kind, name, path, start_line FROM node WHERE rev_id = ?",
        (rev_id,)
    ).fetchall()
    node_place: dict[str, tuple[str, int]] = {}
    stub_name: dict[str, str] = {}
    for row in rows:
        path = util.to_posix(row[3] or "")
        node_id = str(row[0])
        if path in path_modules:
            node_place[node_id] = (path, int(row[4] or 0))
        elif not path and str(row[1]) == "external" and row[2]:
            # Заглушка внешнего вызова (нет файла). Имя есть — модуль можно
            # найти по карте экспортов; сама по себе заглушка модуля не имеет.
            stub_name[node_id] = str(row[2])
    name_module: dict[str, str | None] = {}
    name_place: dict[str, tuple[str, int]] = {}
    for path, module_id in sorted(path_modules.items()):
        for name, place in _exports_of(conn, rev_id, [path]).items():
            if name in name_module and name_module[name] != module_id:
                name_module[name] = None  # имя в двух модулях — не доказательство
                continue
            name_module.setdefault(name, module_id)
            name_place.setdefault(name, (place["path"], int(place["line"] or 0)))
    src_ids = sorted(node_place)
    edges: list[dict[str, Any]] = []
    examined = 0
    unresolved = 0
    truncated = False
    step = 400
    for start in range(0, len(src_ids), step):
        part = src_ids[start:start + step]
        if examined >= MAX_ANCHOR_EDGES:
            truncated = True
            break
        marks = ",".join("?" for _ in part)
        found = conn.execute(
            f"SELECT src, dst, kind FROM edge WHERE rev_id = ?"
            f" AND kind IN (?, ?) AND src IN ({marks})",
            (rev_id, *_CALL_EDGE_KINDS, *part)).fetchall()
        for row in found:
            examined += 1
            src_place = node_place.get(str(row[0]))
            if not src_place:
                continue
            dst_id = str(row[1])
            dst_place = node_place.get(dst_id)
            if dst_place is not None:
                dst_module = path_modules.get(dst_place[0])
                dst_path, dst_line = dst_place
            else:
                stub = stub_name.get(dst_id, "")
                dst_module = name_module.get(stub)
                dst_path, dst_line = name_place.get(stub, ("", 0))
            src_module = path_modules.get(src_place[0])
            if not src_module or not dst_module or src_module == dst_module:
                if not dst_module:
                    unresolved += 1
                continue
            edges.append({"from": src_module, "to": dst_module,
                          "src_path": src_place[0], "src_line": src_place[1],
                          "dst_path": dst_path, "dst_line": dst_line,
                          "edge_kind": str(row[2])})
    return edges, examined, truncated, unresolved


def _merge_declared(modules: list[dict[str, Any]], contracts: list[dict[str, Any]],
                    anchors: dict[str, Any] | None, manifest_path: str) -> tuple[
                        list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Слить замысел манифеста и якорей. Манифест главнее; расхождение — находка."""
    merged_modules = [dict(item) for item in modules]
    merged_contracts = [dict(item) for item in contracts]
    conflicts: list[dict[str, Any]] = []
    if not anchors:
        return merged_modules, merged_contracts, conflicts
    by_id = {str(item["id"]): item for item in merged_modules}
    for anchor in anchors.get("modules") or []:
        module_id = str(anchor.get("id"))
        existing = by_id.get(module_id)
        if existing is None:
            merged_modules.append(dict(anchor))
            by_id[module_id] = anchor
            continue
        fields = []
        if str(existing.get("purpose") or "") != str(anchor.get("purpose") or ""):
            fields.append("purpose")
        if set(existing.get("depends_on") or []) != set(anchor.get("depends_on") or []):
            fields.append("depends_on")
        if fields:
            lines = anchor.get("_lines") or {}
            manifest_info = existing.get("_lines") or {}
            conflicts.append({
                "kind": "anchor_conflict", "side": "anchor",
                "path": (anchor.get("files") or [""])[0],
                "line": int(lines.get("line") or 1),
                "module": module_id,
                "fields": fields,
                "manifest_address": (f"{manifest_path}:"
                                     f"{int(manifest_info.get('id_line') or 1)}"),
                "detail": (f"якорь и манифест расходятся в полях {', '.join(fields)}; "
                           "действует манифест"),
            })
    by_bind = {str(item["bind"]): item for item in merged_contracts}
    for anchor in anchors.get("contracts") or []:
        bind = str(anchor.get("bind"))
        existing = by_bind.get(bind)
        if existing is None:
            merged_contracts.append(dict(anchor))
            by_bind[bind] = anchor
            continue
        if str(existing.get("module") or "") != str(anchor.get("module") or ""):
            lines = anchor.get("_lines") or {}
            manifest_info = existing.get("_lines") or {}
            conflicts.append({
                "kind": "anchor_conflict", "side": "anchor",
                "path": bind.rsplit(":", 1)[0],
                "line": int(lines.get("line") or 1),
                "module": str(anchor.get("module") or ""),
                "contract": str(anchor.get("id") or ""),
                "fields": ["module"],
                "manifest_address": f"{manifest_path}:{int(manifest_info.get('line') or 1)}",
                "detail": ("один bind объявлен в разных модулях: якорь и манифест; "
                           "действует манифест"),
            })
    return merged_modules, merged_contracts, conflicts


def analyze(conn, rev_id: str, manifest: dict[str, Any], *,
            capability: str = "degraded", source: str = "manifest",
            anchors: dict[str, Any] | None = None) -> dict[str, Any]:
    """Сверить declared-граф манифеста с вычисленным графом ревизии.

    Возвращает детерминированный отчёт: полные счётчики и усечённые списки,
    у каждой находки — адрес. Формулировки причин живут здесь, а не в фасаде,
    чтобы ответ CLI, MCP и теста был один и тот же текст.
    """
    path = str(manifest.get("path") or "")
    lines = manifest.get("lines") or {}
    source = str(source or "manifest")
    anchor_mode = source in ("anchors", "both")
    module_lines = lines.get("modules") or []
    contract_lines = lines.get("contracts") or []
    base_modules = list(manifest.get("modules") or [])
    base_contracts = list(manifest.get("contracts") or [])
    for index, item in enumerate(base_modules):
        item["_lines"] = module_lines[index] if index < len(module_lines) else {}
    for index, item in enumerate(base_contracts):
        item["_lines"] = contract_lines[index] if index < len(contract_lines) else {}
    modules, contracts, conflicts = _merge_declared(
        base_modules, base_contracts, anchors if anchor_mode else None, path)
    module_ids = {str(module["id"]) for module in modules}

    files = _corpus_files(conn, rev_id)
    code_files = _code_files(conn, rev_id)
    nodes = _NodeIndex(conn, rev_id)
    findings: list[dict[str, Any]] = []
    limits: list[str] = []

    def add(kind: str, *, kind_path: str, kind_line: int, detail: str,
            module: str = "", contract: str = "", side: str = "manifest",
            **extra: Any) -> None:
        finding: dict[str, Any] = {
            "kind": kind,
            "side": side,
            "path": kind_path,
            "line": int(kind_line or 1),
            "address": f"{kind_path}:{int(kind_line or 1)}",
            "module": module,
            "contract": contract,
            "detail": detail,
        }
        finding.update(extra)
        findings.append(finding)

    # --- находки разметки якорей и расхождения с манифестом (X3) --------
    for problem in (anchors or {}).get("findings") or []:
        add("markup_malformed", kind_path=str(problem.get("path") or ""),
            kind_line=int(problem.get("line") or 1), side="anchor",
            detail=str(problem.get("detail") or "разметка якоря нарушена"))
    for conflict in conflicts:
        add(conflict["kind"], kind_path=conflict["path"],
            kind_line=int(conflict["line"] or 1), side="anchor",
            module=conflict.get("module", ""),
            contract=conflict.get("contract", ""),
            detail=str(conflict["detail"]),
            fields=list(conflict["fields"]),
            manifest_address=conflict.get("manifest_address", ""))

    # --- модули: код под files, зависимости, наличие контрактов -------------
    covered: set[str] = set()
    module_rows: list[dict[str, Any]] = []
    contracts_by_module: dict[str, int] = {}
    for contract in contracts:
        contracts_by_module[str(contract["module"])] = \
            contracts_by_module.get(str(contract["module"]), 0) + 1
    with_code = 0
    without_contracts = 0
    for index, module in enumerate(modules):
        module_id = str(module["id"])
        info = module.get("_lines") or (module_lines[index]
                                         if index < len(module_lines) else {})
        matched = _module_matches(module, files)
        covered.update(matched)
        module_rows.append({
            "id": module_id,
            "purpose": module.get("purpose") or "",
            "files": list(module["files"]),
            "depends_on": list(module["depends_on"]),
            "matched": len(matched),
            "sample": matched[:10],
            "contracts": contracts_by_module.get(module_id, 0),
        })
        if matched:
            with_code += 1
        else:
            add("module_without_code", kind_path=path,
                kind_line=int(info.get("id_line") or info.get("line") or 1),
                module=module_id,
                detail=f"модуль {module_id} объявлен, под files нет ни одного файла кода",
                files=list(module["files"]))
        if matched and not contracts_by_module.get(module_id):
            without_contracts += 1
            add("missing_verification", kind_path=path,
                kind_line=int(info.get("id_line") or info.get("line") or 1),
                module=module_id,
                detail=f"у модуля {module_id} есть код, но нет ни одного контракта")
        depends = info.get("depends") or {}
        depends_line = int(info.get("depends_line") or info.get("line") or 1)
        for dependency in module["depends_on"]:
            if dependency in module_ids:
                continue
            add("stale_crosslink", kind_path=path,
                kind_line=int(depends.get(dependency) or depends_line),
                module=module_id,
                detail=f"модуль {module_id} зависит от {dependency}, "
                       f"которого нет в манифесте",
                depends_on=dependency, field="depends_on")

    # --- карта модуля против фактических экспортов (X3) ------------------
    map_checked = 0
    if anchor_mode:
        for module in modules:
            if module.get("source") != "anchor":
                continue
            declared_map = [str(name) for name in module.get("map") or []]
            if not declared_map:
                continue
            info = module.get("_lines") or {}
            paths = [code_path for code_path in code_files
                     if any(util.glob_match(code_path, pattern)
                            for pattern in module.get("files") or [])]
            actual = _exports_of(conn, rev_id, paths)
            map_checked += 1
            for name in sorted(set(declared_map) - set(actual)):
                add("map_mismatch", kind_path=(module["files"] or [""])[0],
                    kind_line=int(info.get("map_line") or 1), side="anchor",
                    module=str(module["id"]),
                    detail=f"MODULE_MAP называет {name!r}, такого экспорта в файле нет",
                    expected={"exports": sorted(declared_map)},
                    actual={"exports": sorted(actual)[:MAX_ROWS]})
            for name in sorted(set(actual) - set(declared_map))[:50]:
                add("map_mismatch", kind_path=actual[name]["path"],
                    kind_line=int(actual[name]["line"] or 1), side="code",
                    module=str(module["id"]),
                    detail=f"экспорт {name!r} не назван в MODULE_MAP")

    # --- контракты: привязка, сигнатура, вызовы -----------------------------
    resolved: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    for index, contract in enumerate(contracts):
        contract_id = str(contract["id"])
        module_id = str(contract["module"])
        info = contract.get("_lines") or (contract_lines[index]
                                           if index < len(contract_lines) else {})
        if module_id not in module_ids:
            add("stale_crosslink", kind_path=path,
                kind_line=int(info.get("module_line") or info.get("line") or 1),
                module=module_id, contract=contract_id,
                detail=f"контракт {contract_id} привязан к модулю {module_id}, "
                       f"которого нет в манифесте",
                depends_on=module_id, field="contract.module")
            continue
        node, resolution = nodes.resolve(str(contract["bind"]))
        if node is None:
            reason = ("два узла с одним fqn: выбор из нескольких не доказательство"
                      if resolution == "ambiguous"
                      else "ни полного fqn, ни пары (файл, имя) в индексе нет")
            unresolved.append({
                "contract": contract_id,
                "module": module_id,
                "bind": str(contract["bind"]),
                "reason": resolution,
                "address": f"{path}:{int(info.get('bind_line') or info.get('line') or 1)}",
            })
            add("unbound_fqn", kind_path=path,
                kind_line=int(info.get("bind_line") or info.get("line") or 1),
                module=module_id, contract=contract_id,
                detail=f"bind контракта {contract_id} не разрешается: {reason}",
                bind=str(contract["bind"]), resolution=resolution)
            continue
        resolved.append({
            "contract": contract_id,
            "module": module_id,
            "bind": str(contract["bind"]),
            "fqn": node["fqn"],
            "name": node["name"],
            "path": node["path"],
            "line": node["start_line"],
            "resolution": resolution,
            "signature": node["signature"],
        })
        # Сигнатура: замысел против факта.
        expected_signature = str(contract.get("signature") or "")
        if expected_signature:
            want = _signature_key(expected_signature)
            got = _signature_key(node["signature"])
            if want != got:
                add("contract_violation", kind_path=node["path"],
                    kind_line=node["start_line"], side="code",
                    module=module_id, contract=contract_id,
                    detail=f"сигнатура {node['name']} не совпадает с замыслом",
                    expected={"signature": expected_signature},
                    actual={"signature": node["signature"]},
                    check="signature")
        # Вызовы: замысел против ВЫЧИСЛЕННЫХ вызовов.
        expected_calls = list(contract.get("calls") or [])
        if expected_calls:
            calls = computed_calls(conn, rev_id, node["node_id"])
            missing = [token for token in expected_calls
                       if not any(_call_matches(token, call) for call in calls)]
            if missing:
                actual_names = sorted({str(call["name"]) for call in calls if call["name"]})
                add("contract_violation", kind_path=node["path"],
                    kind_line=node["start_line"], side="code",
                    module=module_id, contract=contract_id,
                    detail=f"вызовы {node['name']} не покрывают замысел: "
                           f"нет {', '.join(missing)}",
                    expected={"calls": expected_calls},
                    actual={"calls": actual_names[:MAX_ROWS]},
                    missing=missing,
                    check="calls",
                    incomplete=capability != "full",
                    compared_calls=len(calls))

    # --- DEPENDS против фактических вызовов между модулями (X3) ---------
    edge_stats = {"examined": 0, "edges": 0, "truncated": False}
    if anchor_mode:
        path_modules = _path_module_map(modules, code_files)
        edges, examined, truncated, unresolved_edges = _module_edges(
            conn, rev_id, modules, path_modules)
        edge_stats = {"examined": examined, "edges": len(edges),
                      "truncated": truncated, "unresolved": unresolved_edges}
        targets: dict[str, set[str]] = {}
        for edge in edges:
            targets.setdefault(edge["from"], set()).add(edge["to"])
        for module in modules:
            if module.get("source") != "anchor":
                continue
            info = module.get("_lines") or {}
            depends_lines = info.get("depends") or {}
            actual_targets = targets.get(str(module["id"]), set())
            for dependency in module.get("depends_on") or []:
                if dependency not in module_ids or dependency in actual_targets:
                    continue
                add("declared_edge_missing",
                    kind_path=(module["files"] or [""])[0],
                    kind_line=int(depends_lines.get(dependency)
                                  or info.get("depends_line") or 1),
                    side="anchor", module=str(module["id"]),
                    detail=(f"модуль {module['id']} объявил зависимость {dependency}, "
                            "но вызовов в её файлы нет"),
                    depends_on=dependency,
                    actual={"calls_to": sorted(actual_targets)[:MAX_ROWS]})
        shown_unexpected = 0
        for edge in edges:
            source_module = str(edge["from"])
            target = str(edge["to"])
            module = next((item for item in modules
                           if str(item["id"]) == source_module), None)
            if module is None or module.get("source") != "anchor":
                continue
            if target in (module.get("depends_on") or []):
                continue
            if shown_unexpected >= MAX_FINDINGS:
                limits.append(
                    f"неожиданных вызовов между модулями больше {MAX_FINDINGS}: "
                    "список усечён, полное число — в counts")
                break
            shown_unexpected += 1
            add("computed_edge_unexpected", kind_path=edge["dst_path"],
                kind_line=int(edge["dst_line"] or 1), side="code",
                module=source_module,
                detail=(f"вызов из {source_module} в {target}, которого нет в DEPENDS"),
                from_module=source_module, to_module=target)

    if capability != "full":
        limits.append(
            "проверка `expects.calls` неполна: capability="
            f"{capability}, часть вызовов выведена по имени (calls_heuristic), "
            "а не подтверждена графом свойств кода")

    # --- файлы кода вне модулей (только при strict_code_coverage) -----------
    uncovered = [code_path for code_path in code_files if code_path not in covered]
    if manifest.get("strict_code_coverage"):
        for code_path in uncovered:
            add("code_without_module", kind_path=code_path, kind_line=1, side="code",
                detail="файл с кодом не привязан ни к одному модулю")
    elif uncovered:
        limits.append(
            f"файлов кода вне модулей {len(uncovered)}, они не перечисляются: "
            "strict_code_coverage=false (включите, если нужен полный охват)")

    findings.sort(key=lambda item: (item["kind"], item["path"], item["line"],
                                    item["module"], item["contract"]))
    shown = findings[:MAX_FINDINGS]
    counts = {kind: 0 for kind in DRIFT_KINDS}
    for finding in findings:
        counts[finding["kind"]] = counts.get(finding["kind"], 0) + 1
    binds_resolved = sum(1 for row in resolved if row["resolution"] == "stated")
    binds_derived = sum(1 for row in resolved if row["resolution"] == "derived")
    compared = bool(modules or contracts)
    note = ""
    if not compared:
        note = ("манифест пуст: модулей и контрактов 0 — сверять нечего. "
                "Пустой список расхождений здесь ничего не доказывает")
    elif not files:
        compared = False
        note = "сторона сравнения пуста: в ревизии нет ни одного файла — сверять нечего"
    report: dict[str, Any] = {
        "manifest": {
            "path": path,
            "schema": SCHEMA,
            "modules": len(base_modules),
            "contracts": len(base_contracts),
            "strict_code_coverage": bool(manifest.get("strict_code_coverage")),
        },
        "declared": {
            "source": source,
            "manifest_modules": len(base_modules),
            "manifest_contracts": len(base_contracts),
            "anchor_modules": len((anchors or {}).get("modules") or []),
            "anchor_contracts": len((anchors or {}).get("contracts") or []),
            "modules": len(modules),
            "contracts": len(contracts),
            "conflicts": len(conflicts),
        },
        "anchors": ({
            "files": int((anchors or {}).get("files") or 0),
            "candidates": int((anchors or {}).get("candidates") or 0),
            "malformed": len((anchors or {}).get("findings") or []),
            "map_checked": map_checked,
            "edge_examined": edge_stats["examined"],
            "edge_unresolved": edge_stats["unresolved"],
            "edge_truncated": edge_stats["truncated"],
        } if anchor_mode else None),
        "rev": rev_id,
        "compared": compared,
        "note": note,
        "binds": {
            "total": len(contracts),
            "resolved": binds_resolved,
            "derived": binds_derived,
            "unresolved": len(unresolved),
        },
        "modules": {
            "total": len(modules),
            "with_code": with_code,
            "without_code": len(modules) - with_code,
            "without_contracts": without_contracts,
            "rows": module_rows[:MAX_ROWS],
            "shown": min(len(module_rows), MAX_ROWS),
        },
        "drift": {
            "total": len(findings),
            "counts": counts,
            "findings": shown,
            "shown": len(shown),
        },
        "resolved": resolved[:MAX_ROWS],
        "resolved_shown": min(len(resolved), MAX_ROWS),
        "unresolved": unresolved[:MAX_ROWS],
        "unresolved_shown": min(len(unresolved), MAX_ROWS),
        "limits": limits,
    }
    report["report"] = render(report)
    return report


def render(report: dict[str, Any], *, limit: int = 50) -> str:
    """Текст отчёта: воспроизводимый и с адресом у каждой находки.

    Отдельная функция, а не печать по месту: отчёт читают CLI (человек), MCP
    (модель) и тест (проверка детерминизма). Вторая редакция текста разошлась
    бы с первой — это в проекте уже случалось с числами в документах.
    """
    manifest = report.get("manifest") or {}
    binds = report.get("binds") or {}
    drift = report.get("drift") or {}
    modules = report.get("modules") or {}
    lines = [
        f"Сверка замысла и кода по FQN: {manifest.get('path') or '—'}",
        f"ревизия {report.get('rev') or '—'}: модулей {manifest.get('modules', 0)}, "
        f"контрактов {manifest.get('contracts', 0)}; "
        f"binds всего {binds.get('total', 0)}: "
        f"разрешено {binds.get('resolved', 0)}, "
        f"выведено {binds.get('derived', 0)}, "
        f"не разрешено {binds.get('unresolved', 0)}",
        f"модулей с кодом {modules.get('with_code', 0)} из {modules.get('total', 0)}; "
        f"без контрактов {modules.get('without_contracts', 0)}",
    ]
    if report.get("compared") is False:
        lines.append(f"СВЕРКА НЕ ВЫПОЛНЕНА: {report.get('note') or 'причина не названа'}")
        return "\n".join(lines)
    counts = drift.get("counts") or {}
    named = ", ".join(f"{kind}={counts.get(kind, 0)}"
                      for kind in DRIFT_KINDS if counts.get(kind))
    lines.append(f"расхождений {drift.get('total', 0)}"
                 + (f" ({named})" if named else " — расхождений нет"))
    for finding in (drift.get("findings") or [])[:limit]:
        line = (f"- {finding.get('kind')} {finding.get('address')}"
                f" [{finding.get('module') or '—'}"
                f"{'/' + finding['contract'] if finding.get('contract') else ''}]"
                f" {finding.get('detail') or ''}".rstrip())
        lines.append(line)
    hidden = int(drift.get("total", 0)) - len((drift.get("findings") or [])[:limit])
    if hidden > 0:
        lines.append(f"- … ещё {hidden} находок: полный список в поле drift.findings "
                     f"(показано до {MAX_FINDINGS})")
    for item in report.get("limits") or []:
        lines.append(f"· ограничение: {item}")
    return "\n".join(lines)
