#!/usr/bin/env python
"""Гейт полноты журнала A/B v2 (ab-v2-journal-complete).

ЗАЧЕМ. Замер A/B MD.Viewer.Windows (23.12.2026) показал: `ragraf.calls=20` в
отчёте руки B не сходилось с 12 строками `usage_call`, а non-query CLI
(`ensure`, `index`, `catalog`, `usage`) в журнал не писались вовсе. Если
журнал сравнительного прогона неполон, сравнение двух рук недоказуемо.
Этот скрипт — обязательный гейт фикстуры из двух рук: он говорит, годится
ли журнал для сравнения, и называет каждую находку.

ВХОД. Каталог фикстуры с руками: подкаталог на руку (`A/`, `B/`), в каждой:
  * `measure.jsonl` — журнал замера (`measure.record`; обязателен);
  * `summary.json` — сводка прогона: `calls_total`, `chars_total`
    (необязательно `tokens_total`) — сверяется пересчётом из JSONL;
  * `control.sqlite` — журнал `usage_call`/`usage_session` (необязателен):
    проверяются колонки A/B v2 и заполненность `phase`/`query_id`.

ПРОВЕРКИ на каждую руку:
  1. 100 % строк `measure.jsonl` имеют непустые `phase` и `query_id`;
  2. non-query CLI присутствуют: есть строка op из ensure/index/catalog/usage;
  3. `journal_completeness >= 0.95`;
  4. `summary.json` (если есть) сходится с JSONL: calls_total == число строк,
     chars_total == сумма chars, tokens_total (если назван) == сумма tokens;
  5. `control.sqlite` (если есть): в usage_call и usage_session есть колонки
     phase/query_id, в usage_call также accepted/hits/exit; 100 % строк
     usage_call имеют непустые phase и query_id.

СОГЛАСОВАННЫЙ СНИМОК ПО ГРАНИЦЕ ts (`--until-ts <epoch|ISO>`): и JSONL, и
control.sqlite обрезаются по одной и той же границе — строки позже границы не
учитываются ни в одной проверке, поэтому поздняя запись не заставляет руки
расходиться. Строка без разобранного ts при заданной границе в снимок не
входит.

КОД ВОЗВРАТА: 0 — все руки прошли; 1 — есть находки (печатаются);
2 — аргументы/фикстура не годятся.

Запуск:
  python tools/ab_audit.py <каталог фикстуры> [--json] [--until-ts T]
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from ragraf import measure as measure_mod  # noqa: E402

#: Команды CLI, которые пишут строку замера сами (не через фасад).
NON_QUERY_OPS = ("ensure", "index", "catalog", "usage")
#: Порог полноты журнала A/B v2 (приёмка карточки).
COMPLETENESS_MIN = 0.95
#: Колонки A/B v2 в control.sqlite.
AB_COLUMNS = ("phase", "query_id", "accepted", "hits", "exit")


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


def audit_arm(arm_dir: Path, until_ts: float | None = None) -> dict:
    """Проверить одну руку. Возвращает {'arm', 'ok', 'findings', 'stats'}.

    `until_ts` — граница согласованного снимка: и JSONL, и control.sqlite
    обрезаются по одной и той же границе ts, поэтому записи, сделанные позже,
    не заставляют две руки расходиться.
    """
    findings: list[str] = []
    stats: dict = {"arm": arm_dir.name, "rows": 0, "ops": {},
                   "until_ts": until_ts}
    measure_path = arm_dir / "measure.jsonl"
    if not measure_path.exists():
        findings.append("нет measure.jsonl")
        return {"arm": arm_dir.name, "ok": False, "findings": findings,
                "stats": stats}
    try:
        rows_all = measure_mod.read(measure_path)
    except Exception as exc:  # noqa: BLE001
        findings.append(f"measure.jsonl не прочитан: {type(exc).__name__}: {exc}")
        return {"arm": arm_dir.name, "ok": False, "findings": findings,
                "stats": stats}
    rows = filter_rows(rows_all, until_ts)
    stats["rows_all"] = len(rows_all)
    stats["rows"] = len(rows)
    if not rows:
        findings.append("measure.jsonl пуст: записей 0")
        return {"arm": arm_dir.name, "ok": False, "findings": findings,
                "stats": stats}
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
                if "calls_total" in summary and \
                        int(summary["calls_total"]) != calls:
                    findings.append(
                        f"summary.calls_total={summary['calls_total']} != "
                        f"строк JSONL {calls}")
                if "chars_total" in summary and \
                        int(summary["chars_total"]) != chars:
                    findings.append(
                        f"summary.chars_total={summary['chars_total']} != "
                        f"сумма chars JSONL {chars}")
                if "tokens_total" in summary and \
                        int(summary["tokens_total"]) != tokens:
                    findings.append(
                        f"summary.tokens_total={summary['tokens_total']} != "
                        f"сумма tokens JSONL {tokens}")
    # 5. control.sqlite (если есть).
    db_path = arm_dir / "control.sqlite"
    if db_path.exists():
        _audit_sqlite(db_path, findings, stats, until_ts)
    return {"arm": arm_dir.name, "ok": not findings, "findings": findings,
            "stats": stats}


def find_arms(fixture: Path) -> list[Path]:
    """Руки фикстуры: подкаталоги с measure.jsonl (или сам каталог)."""
    if (fixture / "measure.jsonl").exists():
        return [fixture]
    if not fixture.is_dir():
        return []
    return sorted(p for p in fixture.iterdir()
                  if p.is_dir() and (p / "measure.jsonl").exists())


def audit_fixture(fixture: Path, until_ts: float | None = None) -> dict:
    """Проверить все руки фикстуры. Ни одной руки — находка, а не «пусто»."""
    arms = find_arms(fixture)
    if not arms:
        return {"fixture": str(fixture), "ok": False,
                "arms": [], "findings": [
                    "фикстура: не найдено ни одной руки "
                    "(подкаталога с measure.jsonl)"], "stats": {}}
    results = [audit_arm(p, until_ts) for p in arms]
    if len(results) < 2:
        extra = ["фикстура должна содержать не меньше двух рук"]
    else:
        extra = []
    ok = all(r["ok"] for r in results) and not extra
    return {"fixture": str(fixture), "ok": ok, "arms": results,
            "findings": extra, "stats": {r["arm"]: r["stats"] for r in results}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Гейт полноты журнала A/B v2: фикстура из двух рук")
    parser.add_argument("fixture", help="каталог фикстуры (A/, B/, …)")
    parser.add_argument("--json", action="store_true", help="вывод JSON")
    parser.add_argument("--until-ts", default=None,
                        help="граница согласованного снимка (epoch или ISO); "
                             "строки позже границы не учитываются")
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
    result = audit_fixture(fixture, until_ts)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"фикстура: {result['fixture']} — "
              f"{'ПРОЙДЕНО' if result['ok'] else 'ЕСТЬ НАХОДКИ'}")
        for arm in result["arms"]:
            st = arm["stats"]
            print(f"  рука {arm['arm']}: строк {st.get('rows', 0)}, "
                  f"полнота {st.get('journal_completeness')}, "
                  f"non-query {st.get('ops', {}).get('non_query_present')} — "
                  f"{'ок' if arm['ok'] else 'находки'}")
            for finding in arm["findings"]:
                print(f"    ! {finding}")
        for finding in result["findings"]:
            print(f"  ! {finding}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
