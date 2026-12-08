#!/usr/bin/env python3
"""Состояние git-бота: прогоны CI и алерты безопасности по коммиту.

Зачем отдельный инструмент. «Гит бот не ругается» — это утверждение о
СОСТОЯНИИ репозитория, а не о тексте лога. Проверять его глазами в браузере
значит либо забыть, либо принять зелёный значок за отсутствие алертов: у
Dependabot, CodeQL и сканирования секретов свои разделы, и ни один из них не
виден в списке прогонов.

Инструмент читает четыре источника через `gh api` и отвечает тремя кодами:

    0 — чисто: провалов и опасных алертов нет;
    1 — есть находки (печатаются с номером и ссылкой);
    2 — проверить не удалось (нет gh, нет прав, прогон ещё идёт).

Код 2 — НЕ «чисто». Прогон, который ещё идёт, не считается успехом: проверка
повторяется, а не объявляется пройденной. Это тот же инвариант, что у остальных
проверок проекта: молчащий инструмент хуже отсутствующего.

Токен не печатается и не передаётся: `gh` берёт его из своего хранилища.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from typing import Any

FAILED_CONCLUSIONS = {
    "failure",
    "timed_out",
    "startup_failure",
    "action_required",
    "cancelled",
}
DANGEROUS_SEVERITIES = {"critical", "high"}


def gh_api(path: str) -> tuple[Any | None, str]:
    """Прочитать раздел GitHub API. Возвращает (данные, причина отказа)."""
    gh = shutil.which("gh")
    if not gh:
        return None, "gh не найден в PATH"
    try:
        proc = subprocess.run(
            [gh, "api", "-H", "Accept: application/vnd.github+json", path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    except Exception as exc:  # noqa: BLE001 — причина называется, а не глотается
        return None, f"gh api не запустился ({type(exc).__name__}: {exc})"
    if proc.returncode != 0:
        lines = [line for line in (proc.stderr or "").splitlines() if line.strip()]
        tail = lines[-1] if lines else f"код {proc.returncode}"
        return None, tail
    try:
        return json.loads(proc.stdout or "null"), ""
    except json.JSONDecodeError as exc:
        return None, f"ответ gh api не JSON ({exc})"


def collect_runs(repo: str, commit: str) -> tuple[list[dict], str]:
    path = f"repos/{repo}/actions/runs?per_page=20"
    if commit:
        path += f"&head_sha={commit}"
    data, problem = gh_api(path)
    if data is None:
        return [], problem
    runs = (data or {}).get("workflow_runs") or []
    return list(runs), ""


def resolve_commit(repo: str, commit: str) -> tuple[str, str]:
    """Полный sha из короткого. Возвращает (sha, причина отказа).

    Замер 04.12.2026: `--commit 77a70c1` дал «прогонов 0, провалов 0» при четырёх
    прогонах по тому же коммиту (`gh run list` их показывает). Причина: GitHub
    сопоставляет `head_sha` только с полным сорокасимвольным значением, а
    короткий молча не совпадает ни с чем — и ноль читается как «CI не запускался».
    Поэтому короткий приводится к полному отдельным запросом, а отказ приведения
    называется причиной, а не вылазит нулём.
    """
    commit = (commit or "").strip()
    if not commit or len(commit) >= 40:
        return commit, ""
    data, problem = gh_api(f"repos/{repo}/commits/{commit}")
    if data is None:
        return "", f"короткий sha {commit} не разрешён: {problem}"
    sha = str((data or {}).get("sha") or "")
    if len(sha) < 40:
        return "", f"короткий sha {commit} не разрешён: ответ без полного sha"
    return sha, ""


def collect_alerts(repo: str, kind: str) -> tuple[list[dict], str]:
    paths = {
        "dependabot": f"repos/{repo}/dependabot/alerts?state=open&per_page=100",
        "code-scanning": f"repos/{repo}/code-scanning/alerts?state=open&per_page=100",
        "secret-scanning": f"repos/{repo}/secret-scanning/alerts?state=open&per_page=100",
    }
    data, problem = gh_api(paths[kind])
    if data is None:
        return [], problem
    if isinstance(data, dict):  # secret-scanning отдаёт объект при пустом списке
        return list(data.get("data") or []), ""
    return list(data or []), ""


def severity_of(alert: dict) -> str:
    rule = alert.get("rule") or {}
    advisory = alert.get("security_advisory") or {}
    return str(
        alert.get("security_severity_level")
        or advisory.get("severity")
        or rule.get("severity")
        or rule.get("security_severity_level")
        or "unknown"
    ).lower()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="owner/name")
    parser.add_argument("--commit", default="", help="коммит публикации (sha)")
    parser.add_argument("--json", action="store_true", help="печать сырого отчёта")
    args = parser.parse_args()

    report: dict[str, Any] = {"repo": args.repo, "commit": args.commit,
                              "runs": {}, "alerts": {}, "findings": [],
                              "unknown": [], "unavailable": []}

    # Короткий sha не сопоставляется с `head_sha` — ноль прогонов был бы ложью.
    args.commit, sha_problem = resolve_commit(args.repo, args.commit)
    report["commit"] = args.commit

    runs, run_problem = (([], "") if sha_problem
                         else collect_runs(args.repo, args.commit))
    if sha_problem:
        report["unknown"].append(f"прогоны CI: {sha_problem}")
    elif run_problem:
        report["unknown"].append(f"прогоны CI: {run_problem}")
    else:
        failed = [run for run in runs
                  if str(run.get("conclusion") or "") in FAILED_CONCLUSIONS]
        pending = [run for run in runs
                   if not run.get("conclusion")]
        report["runs"] = {
            "total": len(runs),
            "failed": len(failed),
            "pending": len(pending),
            "items": [
                {
                    "name": run.get("name"),
                    "conclusion": run.get("conclusion"),
                    "url": run.get("html_url"),
                }
                for run in failed
            ],
        }
        for run in failed:
            report["findings"].append(
                f"CI: «{run.get('name')}» — {run.get('conclusion')}: {run.get('html_url')}"
            )
        if pending:
            report["unknown"].append(
                f"прогоны CI: {len(pending)} ещё идут — успехом не считаются"
            )
        if not runs:
            report["unknown"].append("прогоны CI: по коммиту не найдено ни одного прогона")

    for kind in ("dependabot", "code-scanning", "secret-scanning"):
        alerts, problem = collect_alerts(args.repo, kind)
        if problem:
            # «Не включено» и «не удалось прочитать» — разные факты. Первое —
            # состояние настройки репозитория (на приватном тарифе CodeQL и
            # сканирование секретов недоступны), его нельзя выдавать за сбой,
            # иначе инструмент всегда красный и его перестают читать. Второе —
            # именно сбой проверки, и он остаётся кодом 2.
            lowered = problem.lower()
            if "not enabled" in lowered or "disabled" in lowered:
                report["unavailable"].append(f"{kind}: {problem}")
            else:
                report["unknown"].append(f"{kind}: {problem}")
            continue
        dangerous = [a for a in alerts if severity_of(a) in DANGEROUS_SEVERITIES]
        report["alerts"][kind] = {
            "open": len(alerts),
            "dangerous": len(dangerous),
            "items": [
                {
                    "number": a.get("number"),
                    "severity": severity_of(a),
                    "summary": (a.get("security_advisory") or {}).get("summary")
                    or (a.get("dependency") or {}).get("package", {}).get("name")
                    or (a.get("rule") or {}).get("description")
                    or "",
                    "url": a.get("html_url"),
                }
                for a in dangerous
            ],
        }
        for alert in dangerous:
            if kind == "secret-scanning":
                report["findings"].append(
                    f"секреты: открытый алерт #{alert.get('number')}: {alert.get('html_url')}"
                )
            else:
                report["findings"].append(
                    f"{kind}: {severity_of(alert)} — #{alert.get('number')} "
                    f"{(alert.get('security_advisory') or {}).get('summary') or ''} "
                    f"{alert.get('html_url')}"
                )

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"репозиторий: {args.repo}")
        print(f"коммит: {args.commit or '(последние прогоны)'}")
        runs_info = report["runs"]
        if runs_info:
            print(f"CI: прогонов {runs_info['total']}, провалов {runs_info['failed']}, "
                  f"в работе {runs_info['pending']}")
        for kind, info in report["alerts"].items():
            print(f"{kind}: открытых {info['open']}, опасных {info['dangerous']}")
        for item in report["findings"]:
            print(f"[FAIL] {item}")
        for item in report["unavailable"]:
            print(f"[N/A] {item}")
        for item in report["unknown"]:
            print(f"[UNKNOWN] {item}")

    if report["findings"]:
        print("ИТОГ: есть находки — git-бот ругается")
        return 1
    if report["unknown"]:
        print("ИТОГ: проверить не удалось полностью — это не «чисто»")
        return 2
    if report["unavailable"]:
        print("ИТОГ: в доступной части чисто; недоступное названо выше и за проверенное не выдаётся")
        return 0
    print("ИТОГ: чисто")
    return 0


if __name__ == "__main__":
    sys.exit(main())
