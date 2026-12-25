#!/usr/bin/env python
"""Метрики A/B из журналов, а не из ручного скрипта (ab-metrics-from-journal).

ЗАЧЕМ. Ручной make-metrics.ps1 руки B круга 2 записал `ragraf.facts_with_file_line=0`
при SUM(facts_with_span)=813 в control.sqlite, `builds 0/0` при 16 сборках в
логах, `files.created=0` при 27 добавленных файлах git, а `phases.report=502 с`
получил из «конца без начала» (парные интервалы дают 20,8 с). У руки A — свои
нули при живых данных. Отчёт A/B собирается из того же журнала, что и ответы:
этот инструмент считает блок metrics из measure.jsonl + control.sqlite +
phases.jsonl + логов + git, а tools/ab_audit.py сверяет с ним заявленные
metrics.json и падает при расхождении.

ВХОД — каталог руки (`C:/GIT/…/.work/ab` или каталог фикстуры):
  measure.jsonl   журнал замера (ragraf.measure.record) — calls, chars_total,
                  tokenы (и способ), ops_used, distinct_ops;
  control.sqlite  журнал usage_call — usage_call_rows, facts_with_file_line =
                  SUM(facts_with_span), calls_with_span, replaces (заявлено /
                  подтверждено), replacing_output_chars;
  phases.jsonl    события фаз start/end — ТОЛЬКО парные интервалы start→end по
                  одной фазе; «конец без начала» и «начало без конца» отдельно;
  *.log           счётчик сборок (`» build`) и провалов (`FAILED —`);
  git (если найден) — коммиты и добавленные файлы от --base (или base_commit
                  из metrics.json) до HEAD.
Опции: --logs DIR, --phases FILE, --git REPO, --base SHA, --json.
Только чтение: ни один файл руки не изменяется.

КОД ВОЗВРАТА: 0 — метрики посчитаны; 2 — каталог не найден.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from ragraf import measure as measure_mod  # noqa: E402

#: Фаза с «нулём вызовов» и почти нулевой длительностью при непустой работе —
#: признак ретроспективно закрытой пары (замер круга 2: P2/P3 по 0,6 мс).
PHASE_ZERO_SEC = 1.0
#: Сколько секунд без вызовов RAGRAF внутри фазы считается поводом для
#: предупреждения (замер круга 2: после последнего вызова 12:15:26 работа шла
#: до 12:34 — 18,6 мин без индекса).
PHASE_NO_CALL_WARN_SEC = 300.0


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 — отсутствие/битый файл не ошибка метрик
        return None


def read_rows(path: Path) -> list[dict]:
    """Строки JSONL; отсутствие файла — пустой список."""
    if not path.exists():
        return []
    try:
        return measure_mod.read(path)
    except Exception:  # noqa: BLE001 — битая строка называлась бы в аудите
        return []


def parse_ts(value) -> float | None:
    """ISO-строка/число → epoch. None — не разобрано."""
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


def parse_phases(events: list[dict], measure_rows: list[dict] | None = None,
                 threshold: float = PHASE_NO_CALL_WARN_SEC) -> dict:
    """Фазы A/B: парные интервалы и отдельно — несогласованные события.

    Парный интервал — start и end ОДНОЙ фазы. «End без начала» не берёт
    старый start (из-за этого REPORT выходил 502 с вместо 20,8 с). Для
    диагностики рядом даётся последовательное чтение (открытая фаза
    закрывается следующим событием): на фикстуре A `start P1 → end P2` даёт
    P1 975,5 с и отдельно end_without_start(P2).
    """
    events = list(events or [])
    measure_rows = list(measure_rows or [])
    paired: Counter = Counter()
    open_start: dict[str, list[float]] = {}
    start_without_end: list[dict] = []
    end_without_start: list[dict] = []
    parsed: list[tuple[str, str, float, dict]] = []
    for ev in events:
        ph = str(ev.get("phase") or "")
        kind = str(ev.get("event") or "")
        ts = parse_ts(ev.get("ts"))
        if ts is None:
            end_without_start.append({"phase": ph, "ts": ev.get("ts"),
                                      "note": "ts не разобран"}) if kind == "end" else None
            continue
        parsed.append((kind, ph, ts, ev))
        if kind == "start":
            open_start.setdefault(ph, []).append(ts)
        elif kind == "end":
            stack = open_start.get(ph) or []
            if stack:
                st = stack.pop()
                paired[ph] += ts - st
            else:
                end_without_start.append({"phase": ph, "ts": ev.get("ts")})
    for ph, stack in sorted(open_start.items()):
        for ts in stack:
            start_without_end.append({"phase": ph, "ts": _iso(ts)})

    # Последовательное чтение: одна открытая фаза в каждый момент.
    sequential: list[dict] = []
    cur: tuple[str, float] | None = None
    for kind, ph, ts, ev in parsed:
        if kind == "start":
            if cur is not None:
                sequential.append({"phase": cur[0], "start": _iso(cur[1]),
                                   "end": _iso(ts),
                                   "seconds": round(ts - cur[1], 3),
                                   "note": "закрыта следующим start"})
            cur = (ph, ts)
        else:
            if cur is None:
                continue  # уже перечислено в end_without_start
            sequential.append({"phase": cur[0], "start": _iso(cur[1]),
                               "end": _iso(ts),
                               "seconds": round(ts - cur[1], 3),
                               "note": ("" if cur[0] == ph
                                        else f"закрыта end фазы {ph}")})
            cur = None
    seq_by_phase: Counter = Counter()
    for item in sequential:
        seq_by_phase[item["phase"]] += float(item["seconds"] or 0.0)

    first_ts = parsed[0][2] if parsed else None
    last_ts = parsed[-1][2] if parsed else None
    wall = round(last_ts - first_ts, 3) if (first_ts is not None
                                             and last_ts is not None) else None
    seq_sum = round(sum(seq_by_phase.values()), 3)
    covered = seq_sum if wall is not None else None
    uncovered = (round(wall - seq_sum, 3)
                 if (wall is not None and wall - seq_sum > 0.0005) else 0.0)

    calls = Counter(str(r.get("phase") or "") for r in measure_rows)
    event_phases: list[str] = []
    for _, ph, _, _ in parsed:
        if ph and ph not in event_phases:
            event_phases.append(ph)
    warnings: list[str] = []
    if measure_rows:
        for ph in event_phases:
            n_calls = calls.get(ph, 0)
            dur = float(seq_by_phase.get(ph, 0.0))
            if n_calls == 0 and dur <= PHASE_ZERO_SEC:
                warnings.append(
                    f"фаза {ph}: 0 вызовов, {dur:.3f} с при непустой работе")
            elif n_calls == 0 and dur > threshold:
                warnings.append(f"фаза {ph}: 0 вызовов за {dur:.0f} с")
        call_ts = sorted(t for t in (parse_ts(r.get("ts")) for r in measure_rows)
                         if t is not None)
        for item in sequential:
            st = parse_ts(item.get("start"))
            en = parse_ts(item.get("end"))
            if st is None or en is None:
                continue
            inside = [t for t in call_ts if st <= t <= en]
            if inside and en - max(inside) > threshold:
                warnings.append(
                    f"фаза {item['phase']}: {en - max(inside):.0f} с без вызовов "
                    "после последнего вызова")
        if call_ts and last_ts is not None and last_ts - call_ts[-1] > threshold:
            warnings.append(
                f"после последнего вызова замера до конца событий: "
                f"{last_ts - call_ts[-1]:.0f} с без вызовов")
    return {
        "paired_seconds": {k: round(v, 3) for k, v in sorted(paired.items())},
        "paired_sum": round(sum(paired.values()), 3),
        "sequential_seconds": {k: round(v, 3) for k, v in sorted(seq_by_phase.items())},
        "sequential_sum": seq_sum,
        "sequential": sequential,
        "end_without_start": end_without_start,
        "start_without_end": start_without_end,
        "wall_seconds": wall,
        "covered_seconds": covered,
        "uncovered_seconds": uncovered,
        "calls_by_phase": {ph: int(calls.get(ph, 0)) for ph in event_phases},
        "measure_calls": len(measure_rows),
        "warnings": warnings,
        "rules": {
            "paired": "start и end одной фазы; end без start не берёт старый start",
            "zero_phase_warn_sec": PHASE_ZERO_SEC,
            "no_call_warn_sec": threshold,
        },
    }


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="milliseconds")


def parse_logs(logs_dir: Path) -> dict:
    """Счётчик сборок по логам: `» build`, `» test`, `» publish`, `FAILED —`."""
    if not logs_dir.exists():
        return {}
    logs = sorted(logs_dir.glob("*.log"), key=lambda p: p.stat().st_mtime)
    if not logs:
        return {}
    attempts = tests = publications = 0
    failed_logs: list[str] = []
    items = []
    for path in logs:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        b = text.count("» build")
        t = text.count("» test")
        pub = text.count("» publish")
        attempts += b
        tests += t
        publications += pub
        if "FAILED —" in text:
            failed_logs.append(path.name)
        items.append({"file": path.name, "builds": b, "tests": t,
                      "publish": pub, "failed": "FAILED —" in text})
    return {
        "attempts": attempts,
        "failures": len(failed_logs),
        "failed_logs": failed_logs,
        "test_attempts": tests,
        "publish_attempts": publications,
        "logs": items,
        "source": "*.log: «» build» — попытки сборки; «FAILED —» — провал",
    }


def _open_sqlite(path: Path):
    try:
        return sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except Exception:  # noqa: BLE001
        try:
            return sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
        except Exception:  # noqa: BLE001
            return None


def control_metrics(db_path: Path) -> dict:
    """Числа из control.sqlite (usage_call): факты со span, replaces, вызовы."""
    out: dict = {}
    if not db_path.exists():
        return out
    conn = _open_sqlite(db_path)
    if conn is None:
        return {"error": "control.sqlite не открыт"}
    try:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "usage_call" not in tables:
            return {"error": "нет таблицы usage_call"}
        cols = {r[1] for r in conn.execute("PRAGMA table_info(usage_call)")}
        row = conn.execute(
            """SELECT COUNT(*) AS calls,
                      SUM(CASE WHEN error IS NOT NULL AND error <> '' THEN 1 ELSE 0 END) AS errors,
                      SUM(COALESCE(fact_count, 0)) AS facts_total,
                      SUM(COALESCE(facts_with_span, 0)) AS facts_with_file_line,
                      SUM(CASE WHEN COALESCE(facts_with_span, 0) > 0 THEN 1 ELSE 0 END) AS calls_with_span,
                      SUM(COALESCE(result_chars, 0)) AS result_chars_total,
                      SUM(CASE WHEN COALESCE(replaces, 0) = 1 THEN 1 ELSE 0 END) AS replaces_flag,
                      SUM(CASE WHEN COALESCE(replaces, 0) = 1
                                AND COALESCE(facts_with_span, 0) > 0 THEN 1 ELSE 0 END) AS replaces_verified,
                      SUM(CASE WHEN COALESCE(replaces, 0) = 1
                                AND COALESCE(facts_with_span, 0) > 0
                               THEN COALESCE(result_chars, 0) ELSE 0 END) AS replacing_output_chars,
                      SUM(CASE WHEN COALESCE(replaces, 0) = 1
                               THEN COALESCE(result_chars, 0) ELSE 0 END) AS replacing_chars_flag
                 FROM usage_call""").fetchone()
        names = ("calls", "errors", "facts_total", "facts_with_file_line",
                 "calls_with_span", "result_chars_total", "replaces_flag",
                 "replaces_verified", "replacing_output_chars",
                 "replacing_chars_flag")
        for i, name in enumerate(names):
            out[name] = int(row[i] or 0)
        out["usage_call_rows"] = out["calls"]
        out["usage_call"] = out["calls"]
        # Заявленная замена (replaces_claimed), у старых строк — прежний replaces.
        try:
            if "replaces_claimed" in cols:
                q = conn.execute(
                    "SELECT SUM(CASE WHEN COALESCE(replaces_claimed, replaces, 0) = 1"
                    " THEN 1 ELSE 0 END),"
                    " SUM(CASE WHEN COALESCE(replaces_claimed, replaces, 0) = 1"
                    " THEN COALESCE(result_chars, 0) ELSE 0 END)"
                    " FROM usage_call").fetchone()
            else:
                q = conn.execute(
                    "SELECT SUM(CASE WHEN COALESCE(replaces, 0) = 1 THEN 1 ELSE 0 END),"
                    " SUM(CASE WHEN COALESCE(replaces, 0) = 1"
                    " THEN COALESCE(result_chars, 0) ELSE 0 END)"
                    " FROM usage_call").fetchone()
            out["replaces_claimed"] = int(q[0] or 0)
            out["replacing_output_chars_claimed"] = int(q[1] or 0)
        except Exception:  # noqa: BLE001
            out["replaces_claimed"] = out["replaces_flag"]
            out["replacing_output_chars_claimed"] = out["replacing_chars_flag"]
        # query_id: полнота и соответствие формату — отдельно.
        try:
            qrows = [{"query_id": r[0]} for r in conn.execute(
                "SELECT query_id FROM usage_call")]
            qs = measure_mod.query_id_stats(qrows)
            out["query_id_conformance"] = qs["conformance"]
            out["query_id_missing"] = qs["missing"]
            out["query_id_labels"] = qs["labels"]
        except Exception:  # noqa: BLE001 — старый журнал без колонки
            pass
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        conn.close()
    return out


def _find_git_root(start: Path) -> Path | None:
    """Подняться от каталога руки к корню репозитория (.git файл или папка)."""
    p = start.resolve()
    for _ in range(6):
        if (p / ".git").exists():
            return p
        if p.parent == p:
            break
        p = p.parent
    return None


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120)


def git_metrics(repo: Path, base: str) -> dict:
    """Коммиты и изменённые файлы от base до HEAD (только чтение)."""
    out: dict = {"repo": str(repo), "base": base}
    try:
        proc = _git(repo, "rev-parse", "HEAD")
        if proc.returncode != 0:
            return {"repo": str(repo), "error": (proc.stderr or "").strip()[:200]}
        out["head"] = proc.stdout.strip()
        if not base:
            return out
        proc = _git(repo, "rev-list", "--count", f"{base}..HEAD")
        out["commits"] = int(proc.stdout.strip() or 0) if proc.returncode == 0 else 0
        proc = _git(repo, "diff", "--name-status", f"{base}..HEAD")
        counts = Counter()
        for line in (proc.stdout or "").splitlines():
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            status = parts[0][:1]
            counts[{"A": "added", "M": "modified", "D": "deleted",
                    "R": "renamed", "C": "copied"}.get(status, status)] += 1
        out.update(counts)
        out.setdefault("added", 0)
        out.setdefault("modified", 0)
        out.setdefault("deleted", 0)
        out["changed"] = sum(counts.values())
    except Exception as exc:  # noqa: BLE001 — git не обязателен
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


def compute_arm(arm_dir, *, logs_dir=None, phases_path=None,
                git_repo=None, base=None) -> dict:
    """Собрать блок metrics руки из журналов. Только чтение."""
    arm_dir = Path(arm_dir)
    rows = read_rows(arm_dir / "measure.jsonl")
    metrics_json = _read_json(arm_dir / "metrics.json") or {}
    calls = len(rows)
    chars_total = sum(int(r.get("chars") or 0) for r in rows)
    tokens_total = sum(int(r.get("tokens") or 0) for r in rows)
    methods = sorted({str(r.get("tokens_method") or "") for r in rows
                      if r.get("tokens_method")})
    tokens_method = (methods[0] if len(methods) == 1
                     else ("mixed:" + ",".join(methods) if methods else None))
    ops_used = dict(sorted(Counter(str(r.get("op") or "") for r in rows).items()))
    phase_sources = dict(sorted(Counter(
        str(r.get("phase_source") or "none") for r in rows).items()))
    query_sources = dict(sorted(Counter(
        str(r.get("query_id_source") or "none") for r in rows).items()))
    measure_q = measure_mod.query_id_stats(rows)

    ctrl = control_metrics(arm_dir / "control.sqlite")
    phases_file = Path(phases_path) if phases_path else (arm_dir / "phases.jsonl")
    phases = None
    if phases_file.exists():
        events = read_rows(phases_file)
        phases = parse_phases(events, rows)

    logs = parse_logs(Path(logs_dir) if logs_dir else arm_dir)

    repo = Path(git_repo) if git_repo else _find_git_root(arm_dir)
    use_base = base or str(metrics_json.get("base_commit") or "")
    git_info = git_metrics(repo, use_base) if repo else {}

    out: dict = {
        "arm": arm_dir.name,
        "arm_dir": str(arm_dir),
        "inputs": {
            "measure": (arm_dir / "measure.jsonl").exists(),
            "control": (arm_dir / "control.sqlite").exists(),
            "phases": phases_file.exists(),
            "logs": bool(logs),
            "git": bool(git_info),
            "metrics_json": bool(metrics_json),
        },
        "calls": calls,
        "usage_call": ctrl.get("usage_call"),
        "usage_call_rows": ctrl.get("usage_call_rows"),
        "chars_total": chars_total,
        "tokens": tokens_total,
        "tokens_total": tokens_total,
        "tokens_method": tokens_method,
        "ops_used": ops_used,
        "distinct_ops": len(ops_used),
        "facts_total": ctrl.get("facts_total", 0),
        "facts_with_file_line": ctrl.get("facts_with_file_line", 0),
        "calls_with_span": ctrl.get("calls_with_span", 0),
        "result_chars_total": ctrl.get("result_chars_total", 0),
        "errors": ctrl.get("errors", 0),
        "replaces": {
            "claimed": ctrl.get("replaces_claimed", ctrl.get("replaces_flag", 0)),
            "verified": ctrl.get("replaces_verified", 0),
            "claimed_chars": ctrl.get("replacing_output_chars_claimed",
                                      ctrl.get("replacing_chars_flag", 0)),
            "verified_chars": ctrl.get("replacing_output_chars", 0),
        },
        "query_id_conformance": measure_q["conformance"],
        "query_id_missing": measure_q["missing"],
        "query_id_labels": measure_q["labels"],
        "phase_sources": phase_sources,
        "query_id_sources": query_sources,
        "phases": phases,
        "builds": ({"attempts": logs.get("attempts", 0),
                    "failures": logs.get("failures", 0),
                    "source": "logs"} if logs else
                   {"attempts": 0, "failures": 0, "source": "нет логов"}),
        "logs": logs or None,
        "git": git_info or None,
        "notes": [
            "facts_with_file_line = SUM(facts_with_span) из usage_call",
            "replacing_output_chars = SUM(result_chars) WHERE replaces=1 AND facts_with_span>0",
            "фазы: только парные start/end; end без start — отдельно",
        ],
    }
    if ctrl.get("error"):
        out["control_error"] = ctrl["error"]
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Метрики A/B из журналов: measure.jsonl + control.sqlite + phases + логи + git")
    parser.add_argument("arm_dir", help="каталог руки (с measure.jsonl)")
    parser.add_argument("--logs", default=None, help="каталог *.log (по умолчанию arm_dir)")
    parser.add_argument("--phases", default=None, help="файл phases.jsonl (по умолчанию в arm_dir)")
    parser.add_argument("--git", default=None, help="репозиторий для коммитов/добавленных файлов")
    parser.add_argument("--base", default=None, help="базовый коммит (по умолчанию base_commit из metrics.json)")
    parser.add_argument("--json", action="store_true", help="вывод JSON")
    args = parser.parse_args(argv)
    arm = Path(args.arm_dir)
    if not arm.exists():
        print(f"каталог руки не найден: {arm}", file=sys.stderr)
        return 2
    data = compute_arm(arm, logs_dir=args.logs, phases_path=args.phases,
                       git_repo=args.git, base=args.base)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    print(f"рука {data['arm']}: вызовов {data['calls']}, символов {data['chars_total']}, "
          f"токенов {data['tokens_total']} ({data['tokens_method']})")
    print(f"  операций: {data['distinct_ops']} — {data['ops_used']}")
    print(f"  usage_call: {data['usage_call']}; факты {data['facts_total']}, "
          f"со ссылкой {data['facts_with_file_line']}, вызовов со span {data['calls_with_span']}")
    rep = data["replaces"]
    print(f"  замены: заявлено {rep['claimed']} ({rep['claimed_chars']} симв.), "
          f"подтверждено {rep['verified']} ({rep['verified_chars']} симв.)")
    if data.get("phases"):
        ph = data["phases"]
        print(f"  фазы парно: {ph['paired_seconds']} (сумма {ph['paired_sum']} с; "
              f"wall {ph['wall_seconds']} с)")
        for w in ph.get("warnings") or []:
            print(f"    ~ {w}")
    if data.get("builds"):
        print(f"  сборки: {data['builds'].get('attempts')} "
              f"(провалов {data['builds'].get('failures')})")
    if data.get("git"):
        g = data["git"]
        print(f"  git: коммитов {g.get('commits')}, добавлено {g.get('added')}, "
              f"изменено {g.get('modified')}, удалено {g.get('deleted')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
