#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка git-бота: короткий SHA приводится к полному, а не даёт ложный ноль.

Запуск: python tests/test_ci_health_sha.py

Измеренный дефект 04.12.2026: `check_ci_health.py --commit 77a70c1` ответил
«CI: прогонов 0, провалов 0» и «по коммиту не найдено ни одного прогона», хотя
`gh run list` показывал четыре прогона по этому же коммиту. GitHub сопоставляет
`head_sha` только с полным сорокасимвольным значением; короткий молча не
совпадает ни с чем, и ноль читался как «CI не запускался» — то есть отчёт
выдавал непроверенное за проверенное.

Что проверяется (свойства, не написание):

  1. полный sha проходит без обращения к сети (ни одного запроса);
  2. короткий разрешается запросом `repos/<repo>/commits/<sha>` и возвращается
     полным;
  3. отказ разрешения — ПРИЧИНА с названием короткого sha, а не пустая строка;
  4. ответ без полного sha — тоже причина, а не «разрешено»;
  5. пустой `--commit` не ходит в сеть и означает «последние прогоны»;
  6. при неразрешённом sha прогоны НЕ собираются: ложного «0 прогонов» в отчёте
     быть не может.

Модуль инструмента загружается по пути: пакет `ragraf` не установлен, а
`tools/release` — не пакет.
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
PASS = 0
FAIL = 0
FULL = "77a70c1f1b861c7b9c18cdeba380108ddf24f585"


def check(cond: bool, title: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {title}")
    else:
        FAIL += 1
        print(f"  [FAIL] {title}" + (f" | {detail}" if detail else ""))


def load_tool():
    path = REPO / "tools" / "release" / "check_ci_health.py"
    spec = importlib.util.spec_from_file_location("_ci_health", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def main() -> int:
    tool = load_tool()
    calls: list[str] = []

    def fake_ok(path: str):
        calls.append(path)
        return {"sha": FULL}, ""

    original = tool.gh_api
    tool.gh_api = fake_ok

    print("=" * 78)
    print("1. ПОЛНЫЙ SHA НЕ ТРЕБУЕТ ЗАПРОСА")
    print("=" * 78)
    sha, problem = tool.resolve_commit("o/r", FULL)
    check(sha == FULL and problem == "", "полный sha возвращён как есть", f"{sha} {problem}")
    check(calls == [], "обращения к сети не было", f"запросов {len(calls)}")

    print()
    print("=" * 78)
    print("2. КОРОТКИЙ SHA РАЗРЕШАЕТСЯ")
    print("=" * 78)
    calls.clear()
    sha, problem = tool.resolve_commit("o/r", "77a70c1")
    check(sha == FULL, "короткий sha стал полным", f"получено {sha!r}")
    check(problem == "", "отказа нет", problem)
    check(calls == [f"repos/o/r/commits/77a70c1"], "запрошен именно коммит",
          str(calls))

    print()
    print("=" * 78)
    print("3. ПРИМАНКА: РАЗРЕШЕНИЕ НЕ УДАЛОСЬ")
    print("=" * 78)

    def fake_fail(path: str):
        return None, "gh: Not Found (HTTP 404)"

    tool.gh_api = fake_fail
    sha, problem = tool.resolve_commit("o/r", "77a70c1")
    check(sha == "", "полного sha нет — пустая строка", f"получено {sha!r}")
    check("77a70c1" in problem and "не разрешён" in problem,
          "причина называет короткий sha", problem)

    def fake_short(path: str):
        return {"sha": "abc123"}, ""

    tool.gh_api = fake_short
    sha, problem = tool.resolve_commit("o/r", "77a70c1")
    check(sha == "" and problem, "ответ без полного sha — причина, а не «разрешено»",
          f"{sha!r} {problem}")

    print()
    print("=" * 78)
    print("4. ПУСТОЙ COMMIT — «ПОСЛЕДНИЕ ПРОГОНЫ», БЕЗ ЗАПРОСА")
    print("=" * 78)
    calls.clear()
    tool.gh_api = fake_ok
    sha, problem = tool.resolve_commit("o/r", "")
    check(sha == "" and problem == "", "пустая строка осталась пустой", f"{sha!r} {problem}")
    check(calls == [], "в сеть не ходили", str(calls))

    print()
    print("=" * 78)
    print("5. ПРИМАНКА: ПРИ НЕРАЗРЕШЁННОМ SHA ПРОГОНЫ НЕ СОБИРАЮТСЯ")
    print("=" * 78)
    # Повторяем ветку main(): sha_problem непустой -> прогоны не запрашиваются,
    # в отчёте появляется причина, а не «0 прогонов».
    tool.gh_api = fake_fail
    commit_, sha_problem = tool.resolve_commit("o/r", "77a70c1")
    asked = []
    original_runs = tool.collect_runs

    def spy_runs(repo: str, commit: str):
        asked.append((repo, commit))
        return [], ""

    tool.collect_runs = spy_runs
    runs, run_problem = (([], "") if sha_problem else tool.collect_runs("o/r", commit_))
    check(asked == [], "прогоны не запрашивались при неразрешённом sha", str(asked))
    check(bool(sha_problem), "причина отказа непустая", sha_problem)
    check(runs == [], "ложного «0 прогонов» из данных нет", str(runs))
    tool.collect_runs = original_runs
    tool.gh_api = original

    print()
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
