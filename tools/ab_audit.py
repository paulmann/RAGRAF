#!/usr/bin/env python
"""Гейт полноты журнала A/B v2 (ab-v2-journal-complete).

ЗАЧЕМ. Замер A/B MD.Viewer.Windows (23.12.2026) показал: `ragraf.calls=20` в
отчёте руки B не сходилось с 12 строками `usage_call`, а non-query CLI
(`ensure`, `index`, `catalog`, `usage`) в журнал не писались вовсе. Если
журнал сравнительного прогона неполон, сравнение двух рук недоказуемо.
Этот скрипт — обязательный гейт фикстуры из двух рук: он говорит, годится
ли журнал для сравнения, и называет каждую находку.

ВХОД. Каталог фикстуры с руками: подкаталог на руку (`A/`, `B/`), в каждой:
  * `measure.jsonl` — журнал замера (`measure.record`; обязателен для
    применимой руки; каталог-рука без него, где RAGRAF не заявлен, —
    `not_applicable`, не провал: у руки A без RAGRAF его нет по определению);
  * `summary.json` — сводка прогона: `calls_total`, `chars_total`
    (необязательно `tokens_total`; `null` = «не назван», как отсутствие) —
    сверяется пересчётом из JSONL;
  * `control.sqlite` — журнал `usage_call`/`usage_session` (необязателен):
    проверяются колонки A/B v2 и заполненность `phase`/`query_id`;
  * `phases.jsonl` — события фаз (необязателен): считаются ТОЛЬКО парные
    start/end одной фазы; `end` без `start` и `start` без `end` перечисляются
    отдельно; фазы с 0 вызовов/0 с при непустой работе — предупреждение;
  * `metrics.json` — ручная сводка (необязателен): сверяется с журналом
    (`ragraf.calls`, `facts_with_file_line`, `ops_used`, `phases`, `builds`,
    `files.created`) — подмена числа ловится находкой.

ПРОВЕРКИ на каждую руку:
  1. 100 % строк `measure.jsonl` имеют непустые `phase` и `query_id`;
  2. non-query CLI присутствуют: есть строка op из ensure/index/catalog/usage;
  3. `journal_completeness >= 0.95`;
  4. `summary.json` (если есть) сходится с JSONL: calls_total == число строк,
     chars_total == сумма chars, tokens_total (если назван, не null) == сумма
     tokens;
  5. `control.sqlite` (если есть): в usage_call и usage_session есть колонки
     phase/query_id, в usage_call также accepted/hits/exit; 100 % строк
     usage_call имеют непустые phase и query_id.
  6. query-id-conformance-gate: отдельно от полноты считается доля строк с
     `query_id` формата Qnn (Q01…Q999) или явно помеченных `named:`; «-» и
     пусто — не назван, свободный текст — предупреждение с перечнем
     (`--allow-label` считает свободные метки допустимыми).

СОГЛАСОВАННЫЙ СНИМОК ПО ГРАНИЦЕ ts (`--until-ts <epoch|ISO>`): и JSONL, и
control.sqlite обрезаются по одной и той же границе — строки позже границы не
учитываются ни в одной проверке, поэтому поздняя запись не заставляет руки
расходиться. Строка без разобранного ts при заданной границе в снимок не
входит.

КОД ВОЗВРАТА: 0 — все руки прошли; 1 — есть находки (печатаются);
2 — аргументы/фикстура не годятся.

Запуск:
  python tools/ab_audit.py <каталог фикстуры> [--json] [--until-ts T]
                           [--allow-label]
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = Path(__file__).resolve().parent
# src — ПЕРЕД tools: иначе `import ragraf` находит tools/ragraf.py (скрипт),
# а не пакет.
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(TOOLS) not in sys.path:
    sys.path.append(str(TOOLS))

from ragraf import measure as measure_mod  # noqa: E402
import ab_metrics  # noqa: E402

#: Команды CLI, которые пишут строку замера сами (не через фасад).
NON_QUERY_OPS = ("ensure", "index", "catalog", "usage")
#: Порог полноты журнала A/B v2 (приёмка карточки).
COMPLETENESS_MIN = 0.95
#: Колонки A/B v2 в control.sqlite.
AB_COLUMNS = ("phase", "query_id", "accepted", "hits", "exit")
#: Файлы, по любому из которых подкаталог считается рукой фикстуры.
ARM_MARKERS = ("measure.jsonl", "summary.json", "metrics.json",
               "control.sqlite", "phases.jsonl", "journal.jsonl")
#: Допуск сравнения фаз metrics.json с парными интервалами (округления до 1 с).
PHASE_TOLERANCE_SEC = 1.5


def _non_empty(value) -> bool:
    return bool(str(value or "").strip())


def ts_epoch(value) -> float | None:
    """ts строки замера (ISO-строка или число) → epoch. None — не разобрано."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    try:
        return float(text)
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None


def parse_boundary(value: str | None) -> float | None:
    """Граница снимка `--until-ts`: epoch или ISO-время. Кривое — отказ."""
    if value is None or not str(value).strip():
        return None
    epoch = ts_epoch(value)
    if epoch is None:
        raise ValueError(f"граница ts не разобрана: {value!r}")
    return epoch


def filter_rows(rows: list[dict], until_ts: float | None) -> list[dict]:
    """Согласованный снимок: строки с ts <= границы (сравнение по epoch).

    Строка без разобранного ts при заданной границе в снимок не входит:
    её место на оси времени неизвестно, и приписать её какой-либо руке нельзя.
    """
    if until_ts is None:
        return rows
    out = []
    for row in rows:
        epoch = ts_epoch(row.get("ts"))
        if epoch is not None and epoch <= until_ts:
            out.append(row)
    return out


def _audit_sqlite(path: Path, findings: list[str], stats: dict,
                  until_ts: float | None = None) -> None:
    """Проверить control.sqlite руки на колонки и заполненность A/B v2."""
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
    except Exception as exc:  # noqa: BLE001
        findings.append(f"control.sqlite не открыт: {type(exc).__name__}: {exc}")
        return
    try:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        for table, required in (("usage_call", AB_COLUMNS),
                                ("usage_session", ("phase", "query_id"))):
            if table not in tables:
                findings.append(f"control.sqlite: нет таблицы {table}")
                continue
            cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
            missing = [c for c in required if c not in cols]
            if missing:
                findings.append(
                    f"control.sqlite: в {table} нет колонок A/B v2: "
                    + ", ".join(missing))
        if "usage_call" in tables:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(usage_call)")}
            if "phase" in cols and "query_id" in cols:
                rows = conn.execute(
                    "SELECT phase, query_id, ts FROM usage_call"
                    if "ts" in cols else
                    "SELECT phase, query_id, NULL AS ts FROM usage_call"
                ).fetchall()
                if until_ts is not None:
                    rows = [r for r in rows
                            if ts_epoch(r["ts"]) is not None
                            and ts_epoch(r["ts"]) <= until_ts]
                empty = sum(1 for r in rows
                            if not _non_empty(r["phase"])
                            or not _non_empty(r["query_id"]))
                stats["usage_call_rows"] = len(rows)
                stats["usage_call_empty_ab"] = empty
                if rows and empty:
                    findings.append(
                        f"control.sqlite: у {empty} из {len(rows)} строк "
                        "usage_call пусты phase или query_id")
    except Exception as exc:  # noqa: BLE001
        findings.append(f"control.sqlite не прочитан: {type(exc).__name__}: {exc}")
    finally:
        conn.close()


def _phases_report(arm_dir: Path, rows: list[dict] | None,
                   warnings: list[str]) -> dict | None:
    """Разбор phases.jsonl руки (если файл есть) + предупреждения."""
    path = arm_dir / "phases.jsonl"
    if not path.exists():
        return None
    try:
        events = measure_mod.read(path)
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"phases.jsonl не прочитан: {type(exc).__name__}: {exc}")
        return None
    report = ab_metrics.parse_phases(events, rows or [])
    warnings.extend(report.get("warnings") or [])
    return report


def _crosscheck_metrics(arm_dir: Path, rows: list[dict], findings: list[str],
                        warnings: list[str], phases: dict | None) -> None:
    """Сверить ручной metrics.json с пересчётом из журналов (если файл есть)."""
    metrics_path = arm_dir / "metrics.json"
    if not metrics_path.exists():
        return
    try:
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        finding = f"metrics.json не прочитан: {type(exc).__name__}: {exc}"
        findings.append(finding)
        return
    if not isinstance(metrics, dict):
        findings.append("metrics.json: ожидался объект")
        return
    recomputed = ab_metrics.compute_arm(arm_dir)
    ragraf = metrics.get("ragraf")
    if isinstance(ragraf, dict):
        calls = len(rows)
        if "calls" in ragraf and ragraf["calls"] is not None \
                and int(ragraf["calls"]) != calls:
            findings.append(
                f"metrics.json: ragraf.calls={ragraf['calls']} != строк "
                f"measure.jsonl {calls}")
        recomputed_facts = int(recomputed.get("facts_with_file_line") or 0)
        if "facts_with_file_line" in ragraf \
                and ragraf["facts_with_file_line"] is not None:
            claimed = ragraf["facts_with_file_line"]
            if int(claimed) != recomputed_facts:
                findings.append(
                    f"metrics.json: ragraf.facts_with_file_line={claimed} != "
                    f"SUM(facts_with_span) по журналу {recomputed_facts}")
        if "distinct_ops" in ragraf and ragraf["distinct_ops"] is not None \
                and int(ragraf["distinct_ops"]) != recomputed["distinct_ops"]:
            findings.append(
                f"metrics.json: ragraf.distinct_ops={ragraf['distinct_ops']} != "
                f"пересчёт {recomputed['distinct_ops']}")
        if isinstance(ragraf.get("ops_used"), dict) and ragraf["ops_used"]:
            if dict(ragraf["ops_used"]) != recomputed["ops_used"]:
                findings.append(
                    "metrics.json: ragraf.ops_used расходится с measure.jsonl")
    tool_calls = metrics.get("tool_calls")
    if isinstance(tool_calls, dict) and tool_calls.get("ragraf") is not None:
        if int(tool_calls["ragraf"]) != len(rows):
            findings.append(
                f"metrics.json: tool_calls.ragraf={tool_calls['ragraf']} != "
                f"строк measure.jsonl {len(rows)}")
    # Фазы: metrics.json против ПАРНЫХ интервалов (а не «конца без начала»).
    if phases and isinstance(metrics.get("phases"), dict):
        paired = phases.get("paired_seconds") or {}
        for key, claimed in metrics["phases"].items():
            name = str(key).upper()
            if name not in paired or claimed is None:
                continue
            actual = float(paired[name])
            if abs(float(claimed) - actual) > PHASE_TOLERANCE_SEC:
                findings.append(
                    f"metrics.json: phases.{key}={claimed} != парный интервал "
                    f"{actual:.3f} с (расхождение {abs(float(claimed) - actual):.1f} с)")
    # Сборки: metrics.json против журналов *.log.
    builds = recomputed.get("builds") or {}
    if builds.get("source") == "logs" and isinstance(metrics.get("builds"), dict):
        claimed = metrics["builds"].get("attempts")
        if claimed is not None and int(claimed) != int(builds.get("attempts") or 0):
            findings.append(
                f"metrics.json: builds.attempts={claimed} != сборок в логах "
                f"{builds.get('attempts')}")
    # Добавленные файлы: metrics.json против git (если git найден).
    git_info = recomputed.get("git") or {}
    files = metrics.get("files")
    if git_info.get("added") is not None and isinstance(files, dict) \
            and files.get("created") is not None:
        if int(files["created"]) != int(git_info["added"]):
            findings.append(
                f"metrics.json: files.created={files['created']} != добавлено "
                f"файлов git {git_info['added']}")


def audit_arm(arm_dir: Path, until_ts: float | None = None,
              allow_label: bool = False) -> dict:
    """Проверить одну руку. Возвращает {'arm', 'ok', 'findings', 'warnings', 'stats'}.

    `until_ts` — граница согласованного снимка: и JSONL, и control.sqlite
    обрезаются по одной и той же границе ts, поэтому записи, сделанные позже,
    не заставляют две руки расходиться.
    """
    findings: list[str] = []
    warnings: list[str] = []
    stats: dict = {"arm": arm_dir.name, "rows": 0, "ops": {},
                   "until_ts": until_ts}
    measure_path = arm_dir / "measure.jsonl"
    if not measure_path.exists():
        # Рука без measure.jsonl — законная, если RAGRAF в ней не заявлен
        # (рука A «без RAGRAF»): not_applicable с причиной, не провал.
        # Если же metrics.json заявляет RAGRAF — это находка.
        claims = False
        metrics = None
        mpath = arm_dir / "metrics.json"
        if mpath.exists():
            try:
                metrics = json.loads(mpath.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                metrics = None
        if isinstance(metrics, dict) and isinstance(metrics.get("ragraf"), dict):
            r = metrics["ragraf"]
            claims = bool(r.get("enabled")) or int(r.get("calls") or 0) > 0
        if claims:
            findings.append(
                "metrics.json заявляет RAGRAF (enabled/calls), но measure.jsonl нет")
            return {"arm": arm_dir.name, "ok": False, "not_applicable": False,
                    "findings": findings, "warnings": warnings, "stats": stats}
        phases = _phases_report(arm_dir, None, warnings)
        if phases:
            stats["phases"] = phases
        return {"arm": arm_dir.name, "ok": True, "not_applicable": True,
                "reason": ("RAGRAF не заявлен и measure.jsonl отсутствует — "
                           "not_applicable (рука без RAGRAF)"),
                "findings": findings, "warnings": warnings, "stats": stats}
    try:
        rows_all = measure_mod.read(measure_path)
    except Exception as exc:  # noqa: BLE001
        findings.append(f"measure.jsonl не прочитан: {type(exc).__name__}: {exc}")
        return {"arm": arm_dir.name, "ok": False, "not_applicable": False,
                "findings": findings, "warnings": warnings, "stats": stats}
    rows = filter_rows(rows_all, until_ts)
    stats["rows_all"] = len(rows_all)
    stats["rows"] = len(rows)
    if not rows:
        findings.append("measure.jsonl пуст: записей 0")
        return {"arm": arm_dir.name, "ok": False, "not_applicable": False,
                "findings": findings, "warnings": warnings, "stats": stats}
    # 1. 100 % записей имеют phase и query_id.
    missing_phase = sum(1 for r in rows if not _non_empty(r.get("phase")))
    missing_query = sum(1 for r in rows if not _non_empty(r.get("query_id")))
    stats["missing_phase"] = missing_phase
    stats["missing_query_id"] = missing_query
    if missing_phase:
        findings.append(
            f"без phase: {missing_phase} из {len(rows)} записей"
            " (обязательно 0)")
    if missing_query:
        findings.append(
            f"без query_id: {missing_query} из {len(rows)} записей"
            " (обязательно 0)")
    # 2. non-query CLI присутствуют.
    ops = sorted({str(r.get("op") or "") for r in rows
                  if str(r.get("op") or "") in NON_QUERY_OPS})
    stats["ops"]["non_query_present"] = ops
    if not ops:
        findings.append(
            "non-query CLI не найдены: нет ни одной записи "
            "ensure/index/catalog/usage")
    # 3. полнота журнала.
    completeness = measure_mod.journal_completeness(rows)
    stats["journal_completeness"] = completeness
    if completeness is None or completeness < COMPLETENESS_MIN:
        findings.append(
            f"journal_completeness={completeness} < {COMPLETENESS_MIN}")
    # 3b. query-id-conformance-gate: соответствие формату отдельно от полноты.
    qstats = measure_mod.query_id_stats(rows, allow_label=allow_label)
    stats["query_id_conformance"] = qstats["conformance"]
    stats["query_id_conforming"] = qstats["conforming"]
    stats["query_id_missing"] = qstats["missing"]
    stats["query_id_labels"] = qstats["labels"]
    if qstats["missing"]:
        warnings.append(
            f"query_id не назван («-» или пусто): {qstats['missing']} строк "
            f"из {qstats['total']}")
    if qstats["labels"]:
        txt = ", ".join(f"«{k}» ({v})" for k, v in qstats["labels"].items())
        warnings.append(
            f"query_id свободным текстом (не Qnn и не named:): {txt}")
    # 4. summary.json пересчитывается из JSONL без расхождений.
    summary_path = arm_dir / "summary.json"
    if summary_path.exists():
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            findings.append(
                f"summary.json не прочитан: {type(exc).__name__}: {exc}")
        else:
            if not isinstance(summary, dict):
                findings.append("summary.json: ожидался объект")
            else:
                calls = len(rows)
                chars = sum(int(r.get("chars") or 0) for r in rows)
                tokens = sum(int(r.get("tokens") or 0) for r in rows)
                stats["summary_recomputed"] = {
                    "calls_total": calls, "chars_total": chars,
                    "tokens_total": tokens}
                # null — «не назван» (harness токенов не отдал), а не 0 и не
                # повод для TypeError: сравниваем только названные числа.
                for key, actual in (("calls_total", calls),
                                    ("chars_total", chars),
                                    ("tokens_total", tokens)):
                    claimed = summary.get(key) if key in summary else None
                    if claimed is None:
                        continue
                    try:
                        ok_val = int(claimed) == actual
                    except (TypeError, ValueError):
                        ok_val = False
                    if not ok_val:
                        findings.append(
                            f"summary.{key}={claimed} != пересчёт {actual}")
    # 5. control.sqlite (если есть).
    db_path = arm_dir / "control.sqlite"
    if db_path.exists():
        _audit_sqlite(db_path, findings, stats, until_ts)
    # 6. Фазы и сверка metrics.json с журналом.
    phases = _phases_report(arm_dir, rows, warnings)
    if phases:
        stats["phases"] = phases
    _crosscheck_metrics(arm_dir, rows, findings, warnings, phases)
    return {"arm": arm_dir.name, "ok": not findings, "not_applicable": False,
            "findings": findings, "warnings": warnings, "stats": stats}


def find_arms(fixture: Path) -> list[Path]:
    """Руки фикстуры: подкаталоги-руки (по любому файлу-признаку) или сам каталог.

    Рука без measure.jsonl (A/no-ragraf) тоже рука: её пропуск превращал
    фикстуру из двух рук в красную «нужно не меньше двух рук».
    """
    if any((fixture / name).exists() for name in ARM_MARKERS):
        return [fixture]
    if not fixture.is_dir():
        return []
    return sorted(p for p in fixture.iterdir()
                  if p.is_dir() and any((p / name).exists() for name in ARM_MARKERS))


def audit_fixture(fixture: Path, until_ts: float | None = None,
                  allow_label: bool = False) -> dict:
    """Проверить все руки фикстуры. Ни одной руки — находка, а не «пусто»."""
    arms = find_arms(fixture)
    if not arms:
        return {"fixture": str(fixture), "ok": False,
                "arms": [], "findings": [
                    "фикстура: не найдено ни одной руки "
                    "(подкаталога с measure.jsonl)"], "stats": {}}
    results = [audit_arm(p, until_ts, allow_label) for p in arms]
    extra: list[str] = []
    if len(results) < 2:
        extra.append("фикстура должна содержать не меньше двух рук")
    applicable = [r for r in results if not r.get("not_applicable")]
    if results and not applicable:
        extra.append(
            "фикстура: нет ни одной применимой руки (measure.jsonl отсутствует у всех)")
    ok = all(r["ok"] for r in results) and not extra
    return {"fixture": str(fixture), "ok": ok, "arms": results,
            "findings": extra,
            "applicable": [r["arm"] for r in applicable],
            "not_applicable": [
                {"arm": r["arm"], "reason": r.get("reason", "")}
                for r in results if r.get("not_applicable")],
            "stats": {r["arm"]: r["stats"] for r in results}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Гейт полноты журнала A/B v2: фикстура из двух рук")
    parser.add_argument("fixture", help="каталог фикстуры (A/, B/, …)")
    parser.add_argument("--json", action="store_true", help="вывод JSON")
    parser.add_argument("--until-ts", default=None,
                        help="граница согласованного снимка (epoch или ISO); "
                             "строки позже границы не учитываются")
    parser.add_argument("--allow-label", action="store_true",
                        help="считать свободный текст query_id допустимым "
                             "(named), а не предупреждением")
    args = parser.parse_args(argv)
    fixture = Path(args.fixture)
    if not fixture.exists():
        print(f"фикстура не найдена: {fixture}", file=sys.stderr)
        return 2
    try:
        until_ts = parse_boundary(args.until_ts)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    result = audit_fixture(fixture, until_ts, allow_label=args.allow_label)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"фикстура: {result['fixture']} — "
              f"{'ПРОЙДЕНО' if result['ok'] else 'ЕСТЬ НАХОДКИ'}")
        for arm in result["arms"]:
            st = arm["stats"]
            if arm.get("not_applicable"):
                print(f"  рука {arm['arm']}: not_applicable — "
                      f"{arm.get('reason', '')}")
            else:
                print(f"  рука {arm['arm']}: строк {st.get('rows', 0)}, "
                      f"полнота {st.get('journal_completeness')}, "
                      f"соответствие query_id {st.get('query_id_conformance')}, "
                      f"non-query {st.get('ops', {}).get('non_query_present')} — "
                      f"{'ок' if arm['ok'] else 'находки'}")
            for finding in arm["findings"]:
                print(f"    ! {finding}")
            for warning in arm.get("warnings") or []:
                print(f"    ~ {warning}")
        for finding in result["findings"]:
            print(f"  ! {finding}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
