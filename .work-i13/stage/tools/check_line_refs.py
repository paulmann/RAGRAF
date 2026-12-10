#!/usr/bin/env python3
"""Проверка ссылок «файл:строка» в документах текущего состояния.

Класс дефекта измерен 25.10.2026 (ПРОМТ-И13) и он не про опечатку. Ссылка
`tools/Invoke-ProjectDoctrine.ps1:2386` вела в ПУСТУЮ строку (свойства двинули
код, номер остался), `src/ragraf/cli.py:336-356` — в запись прогона вместо отказа
`slice`, `store.py:122-131` — в загрузку sqlite-vec вместо DDL таблицы `node`.
Файл существует, номер строки в пределах файла, разошёлся ОБЪЕКТ — поэтому
глазами это не видно, а «документ указывает в пустоту» стоит доверия к факту.

Проверяются два свойства, и они разные по силе:

1. Адресуемость — путь содержит каталог и существует, строка в пределах файла.
   Ловит удалённый файл и уехавший номер.
2. Попадание в объект — для пар, объявленных в PAIRS: в документе есть
   утверждение (якорь), ссылка в этом абзаце ведёт в объявленный файл, и в
   указанном диапазоне встречается ожидаемый признак. Это ловит главный дефект:
   номер живой, объект чужой.

Область — ЯВНЫЙ список документов текущего состояния. Исторические отчёты
прежних этапов сохраняют свои адреса намеренно (переписывать историю нельзя) и
не проверяются; иллюстративные примеры объявлены в ILLUSTRATIVE с причиной.

Коды возврата: 0 — всё верно, 1 — есть находки, 2 — проверять нечего
(ноль осмотренных ссылок). Код 2 обязателен: «ноль ссылок» не должен выглядеть
как PASS.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parents[1]

# Документы текущего состояния: те, по которым агент принимает решение.
# Список явный, а не «все .md»: исторические отчёты (docs/04_research,
# docs/06_reports, editions/legacy-*) держат адреса своих ревизий.
SCOPE = (
    "AGENTS.md",
    "AGENTS-TRAPS.md",
    "docs/AGENTS-context.md",
    "docs/02_architecture/ARCHITECTURE.md",
    "docs/02_architecture/TZ.md",
    "docs/02_architecture/ACCEPTANCE.md",
    "docs/03_implementation/HARNESS_INTEGRATION.md",
    "docs/03_implementation/AUTOCLAW_INTEGRATION.md",
    "docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md",
    "docs/03_implementation/INTEGRATION.md",
    "docs/03_implementation/SECRETS-VAULT.md",
    "docs/03_implementation/LICENSING.md",
    "docs/03_implementation/RELEASE-SOURCES.md",
    "docs/skills/ragraf-core/SKILL.md",
    "docs/skills/ragraf-core/reference/repair.md",
    "docs/skills/ragraf-core/reference/operations.md",
    "docs/skills/ragraf-secrets/SKILL.md",
    "harness/skills/ragraf-core/SKILL.md",
    "harness/skills/ragraf-core/reference/repair.md",
    "harness/skills/ragraf-core/reference/operations.md",
)

# Путь:строка или путь:строка-строка. Обратная кавычка перед путём — обычная
# запись в этих документах, поэтому она в lookbehind не исключается.
REF = re.compile(
    r"(?<![\w/\\])"
    r"((?:[\w.\-]+[/\\])*[\w.\-]+\.(?:py|ps1|psm1|md|yaml|yml|json|toml|sql|sh|cs|php|cff))"
    r":(\d+)(?:-(\d+))?"
)
# Продолжение ссылки на той же строке: «(`src/ragraf/watch.py:189`, `:623`)».
CONTINUATION = re.compile(r"`\s*:(\d+)(?:-(\d+))?`")

# Пары «утверждение → объект». Проверяется не написание, а попадание: в абзаце,
# начинающемся с якоря, ссылка на объявленный файл обязана указывать на место,
# где встречается ожидаемый признак. Номер строки при этом может меняться —
# меняется и адрес, но признак остаётся, и расхождение становится находкой.
PAIRS = (
    # §4 инварианты AGENTS.md — «правило → место в коде».
    dict(doc="AGENTS.md", anchor="1. **Самоисключение", path="src/ragraf/config.py",
         marker="**/.ragraf/**"),
    dict(doc="AGENTS.md", anchor="2. **Исключения конфига добавляются", path="src/ragraf/config.py",
         marker="DEFAULT_EXCLUDES"),
    dict(doc="AGENTS.md", anchor="3. **Сопоставление шаблонов регистрозависимо", path="src/ragraf/util.py",
         marker="def prune_dir"),
    dict(doc="AGENTS.md", anchor="4. **Контрольная сумма корпуса", path="src/ragraf/corpus.py",
         marker="def corpus_hash"),
    dict(doc="AGENTS.md", anchor="4. **Контрольная сумма корпуса", path="src/ragraf/watch.py",
         marker="corpus.scan("),
    dict(doc="AGENTS.md", anchor="4. **Контрольная сумма корпуса", path="src/ragraf/indexer.py",
         marker="corpus.scan("),
    dict(doc="AGENTS.md", anchor="5. **Выбор «главной» копии", path="src/ragraf/dedupe.py",
         marker="def choose_keeper"),
    dict(doc="AGENTS.md", anchor="6. **PRAGMA соединения", path="src/ragraf/store.py",
         marker="busy_timeout=10000"),
    dict(doc="AGENTS.md", anchor="7. **Активная ревизия выбирается", path="src/ragraf/watch.py",
         marker="rev_id DESC"),
    dict(doc="AGENTS.md", anchor="8. **Журнал расхождений — append-only", path="src/ragraf/store.py",
         marker="CREATE TABLE IF NOT EXISTS drift_entry"),
    dict(doc="AGENTS.md", anchor="9. **Ротация ревизий историю не удаляет", path="src/ragraf/revisions.py",
         marker="state = 'rotated'"),
    dict(doc="AGENTS.md", anchor="9. **Ротация ревизий историю не удаляет", path="src/ragraf/revisions.py",
         marker="def next_rev_id"),
    dict(doc="AGENTS.md", anchor="10. **Размерность 384", path="src/ragraf/config.py",
         marker="фиксирована (384)"),
    dict(doc="AGENTS.md", anchor="10. **Размерность 384", path="src/ragraf/store.py",
         marker="FLOAT[384]"),
    dict(doc="AGENTS.md", anchor="11. **Реестр пишется", path="src/ragraf/cli.py",
         marker="record_index_run"),
    dict(doc="AGENTS.md", anchor="11. **Реестр пишется", path="src/ragraf/ensure.py",
         marker="record_index_run"),
    dict(doc="AGENTS.md", anchor="11. **Реестр пишется", path="src/ragraf/admin_server.py",
         marker="record_index_run"),
    dict(doc="AGENTS.md", anchor="11. **Реестр пишется", path="src/ragraf/watch.py",
         marker="def record_index_run"),
    dict(doc="AGENTS.md", anchor="11. **Реестр пишется", path="src/ragraf/catalog.py",
         marker="def record_run"),
    # §3 и §10: контракт ответа, ресурсы и подсказки сервера, число проверок.
    dict(doc="AGENTS.md", anchor="например `slice` при", path="src/ragraf/cli.py",
         marker="OP_REQUIRES_CPG"),
    dict(doc="AGENTS.md", anchor="индекс корпуса строится в каталоге", path="src/ragraf/config.py",
         marker="def ragraf_dir"),
    dict(doc="AGENTS.md", anchor="у сервера есть MCP-ресурсы", path="src/ragraf/mcp_server.py",
         marker="STATUS_URI"),
    dict(doc="AGENTS.md", anchor="у сервера есть MCP-ресурсы", path="src/ragraf/mcp_server.py",
         marker='"name": "ragraf-check"'),
    dict(doc="AGENTS.md", anchor="у сервера есть MCP-ресурсы", path="src/ragraf/mcp_server.py",
         marker="structuredContent"),
    dict(doc="AGENTS.md", anchor="Внешний процесс есть только у слоя CPG", path="src/ragraf/cpg.py",
         marker="def find_java"),
    dict(doc="AGENTS.md", anchor="Внешний процесс есть только у слоя CPG", path="src/ragraf/cpg.py",
         marker="capability=degraded"),
    dict(doc="AGENTS.md", anchor="попадает (`src/ragraf/edition.py", path="src/ragraf/edition.py",
         marker="features_available.append"),
    dict(doc="AGENTS.md", anchor="Деградация вместо падения", path="src/ragraf/joern_server.py",
         marker="class JoernServerUnavailable"),
    dict(doc="AGENTS.md", anchor="добавляет `src` в `sys.path`", path="tools/ragraf.py",
         marker="sys.path.insert"),
    dict(doc="AGENTS.md", anchor="версия стояла в трёх местах", path="src/ragraf/__init__.py",
         marker="__version__ = "),
    dict(doc="AGENTS.md", anchor="версия стояла в трёх местах", path="pyproject.toml",
         marker="attr"),
    dict(doc="AGENTS.md", anchor="версия стояла в трёх местах", path="community/CITATION.cff",
         marker="version:"),
    dict(doc="AGENTS.md", anchor="Токен админ-панели генерируется", path="src/ragraf/admin_server.py",
         marker="TokenStore()"),
    dict(doc="AGENTS.md", anchor="Токен админ-панели генерируется", path="src/ragraf/admin_server.py",
         marker="токен доступа"),
    dict(doc="AGENTS.md", anchor="`$script:CheckFunctions.Count`", path="tools/Invoke-ProjectDoctrine.ps1",
         marker="CheckFunctions = @("),
    dict(doc="docs/AGENTS-context.md", anchor="сколько правил реально подключено",
         path="tools/Invoke-ProjectDoctrine.ps1", marker="CheckFunctions = @("),
    # §4.4 контекста и ловушка 21 трапов: список OPS и таблица node.
    dict(doc="docs/AGENTS-context.md", anchor="списке `OPS`", path="src/ragraf/cli.py",
         marker="OPS = ["),
    dict(doc="AGENTS-TRAPS.md", anchor="столько же имён в списке `OPS`", path="src/ragraf/cli.py",
         marker="OPS = ["),
    dict(doc="AGENTS-TRAPS.md", anchor="колонки `chunk_id` НЕТ", path="src/ragraf/store.py",
         marker="CREATE TABLE IF NOT EXISTS node"),
    dict(doc="docs/AGENTS-context.md", anchor="Шесть из них работают без конфига",
         path="src/ragraf/cli.py", marker='"secrets",'),
)

# Иллюстративные адреса: пример доказательства из чужого проекта, а не адрес
# этого. Объявлены с причиной, иначе проверка либо падала бы на них вечно,
# либо (хуже) молча их пропускала.
ILLUSTRATIVE = (
    dict(doc="docs/02_architecture/ARCHITECTURE.md", ref="src/Pipeline/PipelineEngine.php:120",
         reason="пример ребра stated из полигона PHP, а не адрес этого проекта"),
)


def _read(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def collect_refs(lines: list[str]) -> list[tuple[int, str, int, int | None]]:
    """Все ссылки документа: (строка документа, путь, первая, последняя)."""
    found: list[tuple[int, str, int, int | None]] = []
    for lineno, line in enumerate(lines, 1):
        last_path = ""
        for match in REF.finditer(line):
            last_path = match.group(1)
            last = int(match.group(3)) if match.group(3) else None
            found.append((lineno, last_path, int(match.group(2)), last))
        if last_path:
            for cont in CONTINUATION.finditer(line):
                last = int(cont.group(2)) if cont.group(2) else None
                found.append((lineno, last_path, int(cont.group(1)), last))
    return found


def paragraph(lines: list[str], anchor: str) -> tuple[int, int] | None:
    """Абзац, начинающийся с якоря: от строки якоря до пустой строки."""
    start = None
    for index, line in enumerate(lines):
        if anchor in line:
            start = index
            break
    if start is None:
        return None
    end = start
    while end < len(lines) and lines[end].strip():
        end += 1
    return start + 1, end  # 1-based включительно


def main() -> int:
    parser = argparse.ArgumentParser(description="проверка ссылок «файл:строка»")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="корень проекта")
    parser.add_argument("--json", action="store_true", help="машинный ответ")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    failures: list[dict] = []
    refs_total = 0
    docs_seen = 0
    illustrative_seen = 0
    cache: dict[Path, list[str]] = {}

    for doc in SCOPE:
        path = root / doc
        if not path.exists():
            failures.append(dict(doc=doc, line=0, ref="", kind="missing_document",
                                 detail="документ из списка отсутствует"))
            continue
        docs_seen += 1
        lines = _read(path)
        for lineno, rel, first, last in collect_refs(lines):
            refs_total += 1
            ref_text = f"{rel}:{first}" + (f"-{last}" if last else "")
            if any(item["doc"] == doc and item["ref"] == ref_text for item in ILLUSTRATIVE):
                illustrative_seen += 1
                continue
            target = root / rel.replace("\\", "/")
            if not target.exists():
                failures.append(dict(doc=doc, line=lineno, ref=ref_text, kind="missing_file",
                                     detail="файла нет по указанному пути"))
                continue
            body = cache.get(target)
            if body is None:
                body = _read(target)
                cache[target] = body
            lastn = last if last else first
            if first < 1 or lastn < first or lastn > len(body):
                failures.append(dict(doc=doc, line=lineno, ref=ref_text, kind="out_of_range",
                                     detail=f"строк в файле {len(body)}"))
                continue

    pairs_checked = 0
    pairs_failed = 0
    for pair in PAIRS:
        path = root / pair["doc"]
        if not path.exists():
            continue
        lines = _read(path)
        span = paragraph(lines, pair["anchor"])
        if span is None:
            pairs_checked += 1
            pairs_failed += 1
            failures.append(dict(doc=pair["doc"], line=0, ref=pair["path"], kind="stale_pair",
                                 detail=f"утверждение «{pair['anchor']}» в документе не найдено"))
            continue
        lo, hi = span
        wanted = pair["path"].replace("/", "\\")
        ranges = [(first, last if last else first)
                  for lineno, rel, first, last in collect_refs(lines[lo - 1:hi])
                  if rel.replace("/", "\\") == wanted
                  or rel.replace("\\", "/") == pair["path"]]
        pairs_checked += 1
        if not ranges:
            pairs_failed += 1
            failures.append(dict(doc=pair["doc"], line=lo, ref=pair["path"], kind="pair_unresolved",
                                 detail=f"утверждение «{pair['anchor']}» не ссылается на {pair['path']}"))
            continue
        target = root / pair["path"]
        body = cache.get(target)
        if body is None:
            body = _read(target) if target.exists() else []
            cache[target] = body
        hit = False
        for first, last in ranges:
            if first < 1 or last > len(body):
                continue
            if any(pair["marker"] in line for line in body[first - 1:last]):
                hit = True
                break
        if not hit:
            pairs_failed += 1
            failures.append(dict(doc=pair["doc"], line=lo, ref=pair["path"], kind="wrong_object",
                                 detail=(f"утверждение «{pair['anchor']}» ведёт в {pair['path']}, "
                                         f"но признака «{pair["marker"]}» в указанных строках нет")))

    stale_declarations = 0
    for item in ILLUSTRATIVE:
        path = root / item["doc"]
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if item["ref"] not in text:
            stale_declarations += 1
            failures.append(dict(doc=item["doc"], line=0, ref=item["ref"], kind="stale_declaration",
                                 detail=(f"объявленная иллюстративной ссылка исчезла из документа: "
                                         f"объявление устарело ({item['reason']})")))

    failed = len(failures)
    ok = failed == 0 and refs_total > 0
    payload = dict(ok=ok, documents=docs_seen, refs=refs_total, failed=failed,
                   pairs=pairs_checked, pairs_failed=pairs_failed,
                   illustrative=illustrative_seen, stale_declarations=stale_declarations,
                   failures=failures)

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"[check_line_refs] документов: {docs_seen}, ссылок: {refs_total}, "
              f"неверных: {failed}")
        print(f"  пары «утверждение → объект»: проверено {pairs_checked}, провалено {pairs_failed}")
        print(f"  иллюстративных объявлено: {illustrative_seen}, "
              f"устаревших объявлений: {stale_declarations}")
        for item in failures:
            print(f"  - {item['doc']}:{item['line']}  {item['ref']}"
                  f"  [{item['kind']}]  {item['detail']}")

    if refs_total == 0:
        print("НЕ ИЗМЕРЕНО: ни одной ссылки не найдено — обход разошёлся с документами",
              file=sys.stderr)
        return 2
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
