"""Область видимости фактов: scope_id, отказ границы, аудит, recall_many."""
from __future__ import annotations

import os
import pathlib
import sqlite3
import sys
import tempfile
from types import SimpleNamespace

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from ragraf.facts import FactError, FactStore  # noqa: E402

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


def code_of(fn, *args, **kwargs) -> str:
    try:
        fn(*args, **kwargs)
    except FactError as exc:
        return exc.code
    return ""


def new_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    return conn


def test_migration_and_session() -> None:
    conn = new_conn()
    conn.executescript(
        """
        CREATE TABLE fact (
            fact_id TEXT PRIMARY KEY, namespace TEXT NOT NULL, subject TEXT NOT NULL,
            predicate TEXT NOT NULL, object_value TEXT NOT NULL,
            confidence REAL NOT NULL DEFAULT 1.0, tags TEXT NOT NULL DEFAULT '',
            version INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL,
            updated_at REAL NOT NULL, expires_at REAL,
            is_deleted INTEGER NOT NULL DEFAULT 0, path TEXT NOT NULL DEFAULT '',
            rev_id TEXT NOT NULL DEFAULT '', agent TEXT NOT NULL DEFAULT '',
            task TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE fact_history (
            history_id INTEGER PRIMARY KEY AUTOINCREMENT, fact_id TEXT NOT NULL,
            version INTEGER NOT NULL, namespace TEXT NOT NULL, subject TEXT NOT NULL,
            predicate TEXT NOT NULL, object_value TEXT NOT NULL,
            confidence REAL NOT NULL, tags TEXT NOT NULL DEFAULT '',
            created_at REAL NOT NULL, superseded_at REAL NOT NULL, action TEXT NOT NULL
        );
        INSERT INTO fact(fact_id, namespace, subject, predicate, object_value,
            created_at, updated_at)
        VALUES('old1', 'default', 'старый', 'факт', 'значение', 100.0, 100.0);
        """
    )
    store = FactStore(SimpleNamespace(conn=conn, cfg=None))
    migrated = store.recall(now=200.0)
    check(migrated["total"] == 1 and migrated["facts"][0]["scope_id"] == "default",
          "миграция: старый факт получает область default")
    check(store.session_scope == "default",
          "без сессии и среды область сессии — default, не «все»")

    old_env = os.environ.get("RAGRAF_SCOPE")
    try:
        os.environ["RAGRAF_SCOPE"] = "project-env"
        env_store = FactStore(SimpleNamespace(conn=new_conn(), cfg=None))
        check(env_store.session_scope == "project-env",
              "RAGRAF_SCOPE привязывает область процесса к сессии")
        check(env_store.recall()["total"] == 0,
              "recall без scope_id читает только область сессии")
    finally:
        if old_env is None:
            os.environ.pop("RAGRAF_SCOPE", None)
        else:
            os.environ["RAGRAF_SCOPE"] = old_env


def test_isolation_and_cross_audit() -> None:
    conn = new_conn()
    alpha = FactStore(SimpleNamespace(conn=conn, cfg=None),
                      session_scope="alpha", actor="tester")
    beta = FactStore(SimpleNamespace(conn=conn, cfg=None),
                     session_scope="beta", actor="tester")
    a = alpha.store(subject="shared", predicate="owner", value="alpha-value",
                    now=100.0)
    b = beta.store(subject="shared", predicate="owner", value="beta-value",
                   now=101.0)
    check(a["scope_id"] == "alpha" and b["scope_id"] == "beta",
          "одинаковый ключ в разных областях — два разных факта")
    check({f["value"] for f in alpha.recall(now=200.0)["facts"]} == {"alpha-value"},
          "recall области alpha не видит beta")
    check({f["value"] for f in beta.recall(now=200.0)["facts"]} == {"beta-value"},
          "recall области beta не видит alpha")

    try:
        alpha.recall(scope_id="beta", now=200.0)
        check(False, "запрос через границу без причины — отказ")
    except FactError as exc:
        check(exc.code == "scope_violation"
              and "beta-value" not in str(exc.detail),
              "запрос через границу — scope_violation без раскрытия значения",
              str(exc.detail))

    cross = alpha.recall(scope_id="beta", cross_scope="разбор инцидента", now=200.0)
    check([f["value"] for f in cross["facts"]] == ["beta-value"],
          "cross-scope с причиной читает чужую область")
    rows = conn.execute(
        "SELECT actor, session_scope, target_scope, operation, reason"
        " FROM fact_scope_audit ORDER BY scope_audit_id").fetchall()
    check(len(rows) == 1 and tuple(rows[0]) ==
          ("tester", "alpha", "beta", "fact_recall", "разбор инцидента"),
          "cross-scope пишет в аудит: кто, откуда, куда, операция, зачем",
          str([tuple(r) for r in rows]))

    check(code_of(alpha.history, fact_id=b["fact_id"]) == "scope_violation",
          "история чужого факта за границей — scope_violation")
    hist = alpha.history(fact_id=b["fact_id"], scope_id="beta",
                         cross_scope="сверка")
    check(hist["scope_id"] == "beta" and hist["active_version"] == 1,
          "история с cross_scope открывает факт своей области")

    multi = alpha.recall_many(scopes="alpha,beta", cross_scope="сводка", now=200.0)
    blocks = {block["scope_id"]: block for block in multi["blocks"]}
    check(set(blocks) == {"alpha", "beta"} and multi["separate"] is True,
          "recall_many возвращает раздельные блоки")
    check([f["value"] for f in blocks["alpha"]["facts"]] == ["alpha-value"]
          and [f["value"] for f in blocks["beta"]["facts"]] == ["beta-value"],
          "recall_many не смешивает значения областей")
    check(code_of(alpha.recall_many, scopes="alpha,beta", now=200.0)
          == "scope_violation",
          "recall_many с чужой областью без причины — scope_violation")

    check(code_of(alpha.store, subject="other", predicate="p", value="v",
                  scope_id="beta", now=200.0) == "scope_violation",
          "запись в чужую область без причины — scope_violation")
    check(code_of(alpha.store, subject="other", predicate="p", value="v",
                  scope_id="beta", now=200.0) == "scope_violation",
          "повторный отказ границы стабилен")

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-scope-"))
    try:
        check(code_of(alpha.erase, fact_id=b["fact_id"], reason="уборка",
                      confirm=True, backup_dir=tmp, now=300.0) == "scope_violation",
              "стирание чужого факта за границей — scope_violation")
        pre = code_of(alpha.erase, subject="shared", reason="уборка",
                      confirm=False, backup_dir=tmp, now=301.0)
        check(pre == "confirmation_required",
              "стирание своей области просит подтверждение")
        done = alpha.erase(subject="shared", reason="уборка", confirm=True,
                           backup_dir=tmp, now=302.0)
        check(done["scope_id"] == "alpha"
              and done["scope"]["scope_id"] == "alpha",
              "стирание помечает область")
        check(beta.recall(now=400.0)["total"] == 1
              and beta.recall(now=400.0)["facts"][0]["fact_id"] == b["fact_id"],
              "стирание в alpha не трогает beta")
        check(alpha.recall(now=400.0)["total"] == 0,
              "стирание убирает факт своей области")
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def test_declarations() -> None:
    from ragraf import cli, edition, mcp_server
    check("fact_recall_many" in cli.OPS, "CLI: fact_recall_many объявлен")
    names = {item.get("name") for item in mcp_server.TOOLS}
    check("ragraf_fact_recall_many" in names, "MCP: инструмент объявлен")
    check("ragraf_fact_recall_many" in mcp_server._TOOL_META,
          "MCP: метаданные инструмента объявлены")
    src = (REPO / "src" / "ragraf" / "mcp_server.py").read_text(encoding="utf-8")
    check('"ragraf_fact_recall_many": lambda a: f().op_fact_recall_many(' in src,
          "MCP: обработчик подключён")
    baseline = edition.load_baseline()
    ops = []
    for feature in baseline.get("features") or []:
        if feature.get("name") == "memory-facts":
            ops = list(feature.get("operations") or [])
    check("fact_recall_many" in ops, "memory-facts перечисляет fact_recall_many")


def main() -> int:
    print("=" * 70)
    print("ОБЛАСТЬ ВИДИМОСТИ ФАКТОВ (FACT-SCOPE-ISOLATION)")
    print("=" * 70)
    for fn in (test_migration_and_session, test_isolation_and_cross_audit,
               test_declarations):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
