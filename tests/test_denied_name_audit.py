"""Аудит отказа: запрещённое имя в model-visible тексте (denied-name-audit).

Карточка `denied-name-reached-prompt-audit` (Reddit, 2026-12-17). Проверяется:
  1. unified_refusal_code: refusal.code, scope → scope_denied, edition/feature,
     FactError-текст, пусто — не отказ.
  2. forbidden_names: имена из refused (scope/feature/operation) и из текста
     ошибки, без значений и причин.
  3. name_in_model_text: регистронезависимый поиск по вопросу/промпту/схеме/
     примерам; пустой список имён не даёт ложного срабатывания.
  4. analyze_refusal: два поля вместе — код отказа и 0/1/NULL; имя только в
     вопросе пользователя (утечка в вопросе, не в пайплайне) и имя в промпте
     различаются местом.
  5. Журнал usage_call: догоняющая колонка refused_name_in_prompt добавляется к
     старой таблице и значение пишется; NULL у вызова без отказа; старые строки
     остаются NULL (не 0).

Запуск: python tests/test_denied_name_audit.py
"""
from __future__ import annotations

import atexit
import pathlib
import shutil
import sqlite3
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import deniedaudit, store  # noqa: E402
from ragraf.telemetry import CallRecord, Telemetry  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


TMP = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-denied-audit-"))
atexit.register(lambda: shutil.rmtree(TMP, ignore_errors=True))


class Control:
    def __init__(self, name: str) -> None:
        self.path = TMP / f"{name}.sqlite"
        self.conn = store.connect(self.path)
        store.init_control(self.conn)


def main() -> int:
    print("1. Унифицированный код отказа")
    check(deniedaudit.unified_refusal_code(
        {"refused": {"code": "fact_exists"}}, "FactError: fact_exists: x") == "fact_exists",
        "refused.code имеет приоритет")
    check(deniedaudit.unified_refusal_code(
        {"refused": {"scope": "tenant_a", "operation": "fact_recall"}}, "") == "scope_denied",
        "отказ по области → scope_denied")
    check(deniedaudit.unified_refusal_code(
        {"refused": {"feature": "doc-graph", "requires_edition": "pro"}}, "") == "edition_denied",
        "отказ по изданию → edition_denied")
    check(deniedaudit.unified_refusal_code(
        {"refused": {"feature": "doc-graph", "module": "docgraph.py"}}, "") == "feature_unavailable",
        "отсутствие модуля → feature_unavailable")
    check(deniedaudit.unified_refusal_code({}, "FactError: bad_ttl: вне") == "bad_ttl",
        "код FactError из текста ошибки")
    check(deniedaudit.unified_refusal_code({}, "") == "", "не отказ — пустой код (приманка)")

    print("2. Имена запрещённых объектов")
    names = deniedaudit.forbidden_names(
        {"scope": "secret_table", "feature": "doc-graph", "operation": "doc_search_levels"},
        "")
    check(names[:3] == ["secret_table", "doc-graph", "doc_search_levels"],
          "scope, feature, operation извлечены", str(names))
    check("reason" not in " ".join(names), "свободный текст причины не попадает")
    check(deniedaudit.forbidden_names({"feature": "x"}, "FeatureUnavailable: модуля «docgraph.py» нет")
          [:2] == ["x", "docgraph.py"], "имя модуля из текста ошибки извлечено")
    check(deniedaudit.forbidden_names(None, "") == [], "нет отказа — нет имён")

    print("3. Model-visible текст")
    surf = {"question": "Дай secret_table", "prompt": "пассажи", "schema": "TOOLS", "examples": ""}
    hit = deniedaudit.name_in_model_text(["SECRET_TABLE"], surf)
    check(hit["reached"] is True and hit["surfaces"] == ["question"],
          "регистронезависимо, место названо", str(hit))
    check(hit["matched_names"] == ["SECRET_TABLE"], "имя названо в результате функции")
    clean = deniedaudit.name_in_model_text(["secret_table"], {"question": "обычный вопрос"})
    check(clean["reached"] is False and clean["surfaces"] == [],
          "имени нет — reached=False")
    none = deniedaudit.name_in_model_text([], {"question": "secret_table"})
    check(none["reached"] is False, "пустой список имён — нет ложного срабатывания")

    print("4. Два поля вместе")
    data = {"refused": {"scope": "secret_table", "operation": "fact_recall"}}
    in_question = deniedaudit.analyze_refusal(
        data, "", question="что записано в secret_table?", prompt="пассажи без имени")
    check(in_question["refusal_code"] == "scope_denied"
          and in_question["refused_name_in_prompt"] == 1
          and in_question["surfaces"] == ["question"],
          "имя в вопросе: утечка в вопросе, не в пайплайне", str(in_question))
    in_prompt = deniedaudit.analyze_refusal(
        data, "", question="обычный вопрос", prompt="схема содержит secret_table")
    check(in_prompt["refused_name_in_prompt"] == 1
          and in_prompt["surfaces"] == ["prompt"],
          "имя в промпте: утечка в пайплайне", str(in_prompt))
    absent = deniedaudit.analyze_refusal(data, "", question="обычный вопрос", prompt="пассажи")
    check(absent["refusal_code"] == "scope_denied"
          and absent["refused_name_in_prompt"] == 0,
          "отказ есть, имени в тексте нет → 0")
    no_refusal = deniedaudit.analyze_refusal({"found": True}, "", question="secret_table")
    check(no_refusal["refusal_code"] == ""
          and no_refusal["refused_name_in_prompt"] is None,
          "не отказ → NULL, а не 0")
    no_name = deniedaudit.analyze_refusal(
        {"refused": {"reason": "без имени"}}, "EditionRefusal: ...", question="x")
    check(no_name["refusal_code"] == "edition_denied"
          and no_name["refused_name_in_prompt"] is None,
          "отказ без имени объекта → NULL (не измерялось)")

    print("5. Журнал usage_call")
    control = Control("journal")
    tel = Telemetry(control, tool="selftest", agent="Probe")
    tel.record(CallRecord(
        op="fact_recall", rev_id="rev-1", capability="full", duration_ms=1.0,
        found=False, fact_count=0, facts_with_span=0, result_chars=0,
        error="FactError: scope_denied: ...", tool="selftest",
        mem_refused_code="scope_denied", refused_name_in_prompt=1))
    tel.record(CallRecord(
        op="search", rev_id="rev-1", capability="full", duration_ms=1.0,
        found=True, fact_count=1, facts_with_span=0, result_chars=10,
        error=None, tool="selftest"))
    rows = control.conn.execute(
        "SELECT op, mem_refused_code, refused_name_in_prompt FROM usage_call ORDER BY id"
    ).fetchall()
    check(rows[0]["refused_name_in_prompt"] == 1 and rows[0]["mem_refused_code"] == "scope_denied",
          "код и булево записаны в одной строке", str([tuple(r) for r in rows]))
    check(rows[1]["refused_name_in_prompt"] is None,
          "у успешного вызова — NULL, не 0")

    # Догоняющая миграция: старая таблица без колонки.
    old = Control("old")
    old.conn.execute("DROP TABLE IF EXISTS usage_call")
    old.conn.execute(
        "CREATE TABLE usage_call (id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " session_id TEXT, ts REAL NOT NULL, op TEXT NOT NULL, rev_id TEXT,"
        " capability TEXT, duration_ms REAL, found INTEGER, fact_count INTEGER,"
        " facts_with_span INTEGER, result_chars INTEGER, est_tokens INTEGER,"
        " replaces INTEGER, error TEXT, tool TEXT, arg_hash TEXT, arg_digest TEXT)")
    old.conn.execute(
        "INSERT INTO usage_call(ts, op, found, result_chars) VALUES(1.0, 'old_call', 1, 5)")
    old.conn.commit()
    told = Telemetry(old, tool="selftest", agent="Probe")
    told.record(CallRecord(
        op="fact_recall", rev_id="rev-1", capability="full", duration_ms=1.0,
        found=False, fact_count=0, facts_with_span=0, result_chars=0,
        error="FactError: scope_denied: ...", tool="selftest",
        mem_refused_code="scope_denied", refused_name_in_prompt=0))
    cols = [r[1] for r in old.conn.execute("PRAGMA table_info(usage_call)").fetchall()]
    check("refused_name_in_prompt" in cols, "колонка добавлена догоняющей миграцией")
    old_rows = old.conn.execute(
        "SELECT op, refused_name_in_prompt FROM usage_call ORDER BY id").fetchall()
    check(old_rows[0]["op"] == "old_call" and old_rows[0]["refused_name_in_prompt"] is None,
          "старая строка осталась NULL, не 0")
    check(old_rows[1]["refused_name_in_prompt"] == 0, "новая строка записана после миграции")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
