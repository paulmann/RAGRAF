"""Счёт N наблюдений в памяти фактов (memory-append-only-superseded-n, 7/10, Pro).

Идея 11.12.2026: правило из одного прогона обязано нести N и храниться как
«одно наблюдение» — N=1 гипотеза, не закон; append-only + superseded: каждая
правка — новая ревизия, спор виден; ревизия и N переживают историю.
В RAGRAF append-only и superseded уже есть (fact_history, replace/supersede);
добавляется счёт N: колонки observations в fact/fact_history, append-only
журнал fact_observation, операция fact_observe (N+=1, версия+=1, значение то же).

Проверяется:
  1. store → N=1, single_observation, одно наблюдение в журнале;
  2. observe → v2, N=2, multiple_observations; история хранит прежнюю версию
     с её N (append-only: строки не переписываются и не удаляются);
  3. повторный observe → N=3; CAS expected_version → version_conflict без
     изменений;
  4. replace — новое значение N=1, прежние версии истории несут свои N;
  5. отказы: fact_not_found, fact_gone, provenance_required (stated без
     source_ref), legacy + warning при пустом виде;
  6. derived + N=1 → single_observation; после observe — multiple;
  7. recall/history/export несут observations; erase удаляет журнал;
  8. TTL: observe срок не продлевает, истёкший не воскрешает;
  9. миграция старой базы: колонки и первое наблюдение появляются;
 10. фасад: op_fact_store → op_fact_observe → recall/history; отказ
     fact_not_found — found=false с кодом; Community — EditionRefusal;
 11. CLI факт-наблюдение и схема MCP ragraf_fact_observe.

Набор герметичен: in-memory база фактов, временный проект для фасада,
временная лицензия Pro в temp-каталоге.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import types
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-factobs-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_GATE_STATE"] = str(_STATE / "gate_state.json")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import edition as edition_mod  # noqa: E402
from ragraf import facts as facts_mod  # noqa: E402
from ragraf import signing  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.init_corpus import create_config  # noqa: E402

PASS = 0
FAIL = 0
TOOL = REPO / "tools" / "ragraf.py"


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))


def new_store():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    return facts_mod.FactStore(types.SimpleNamespace(conn=conn)), conn


def base(**extra):
    payload = dict(subject="тема", predicate="свойство", value="значение",
                   source_kind="stated", source_ref="docs/TZ.md:12",
                   confidence=0.9, now=1000.0)
    payload.update(extra)
    return payload


def refusal(fn, *args, **kwargs) -> tuple[str, dict]:
    try:
        fn(*args, **kwargs)
    except facts_mod.FactError as exc:
        return exc.code, exc.detail or {}
    return "", {}


def obs_rows(conn, fact_id: str) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT observation, version, source_ref, note FROM fact_observation"
        " WHERE fact_id = ? ORDER BY obs_id", (fact_id,)).fetchall()]


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_factobs_"))
    try:
        print("=" * 78)
        print("1. STORE → N=1: ОДНО НАБЛЮДЕНИЕ, ГИПОТЕЗА")
        print("=" * 78)
        store, conn = new_store()
        f = store.store(**base())
        check(f.get("observations") == 1 and f.get("strength") == "single_observation",
              "store: N=1, strength=single_observation", str(f.get("strength")))
        check("одно наблюдение" in str(f.get("observation_note"))
              and "гипотеза" in str(f.get("observation_note")),
              "store: note называет гипотезу, а не закон", str(f.get("observation_note")))
        rows = obs_rows(conn, f["fact_id"])
        check(len(rows) == 1 and rows[0]["observation"] == 1
              and rows[0]["version"] == 1 and rows[0]["source_ref"] == "docs/TZ.md:12",
              "журнал наблюдений: одна строка с провенансом", str(rows))
        recalled = store.recall(now=2000.0)["facts"][0]
        check(recalled.get("observations") == 1
              and recalled.get("strength") == "single_observation"
              and "одно наблюдение" in str(recalled.get("observation_note")),
              "recall несёт observations/strength/observation_note", str(recalled.get("strength")))

        print("\n" + "=" * 78)
        print("2. OBSERVE → N=2, ВЕРСИЯ 2; ИСТОРИЯ APPEND-ONLY СО СВОИМ N")
        print("=" * 78)
        fid = f["fact_id"]
        o = store.observe(fact_id=fid, source_kind="stated", source_ref="docs/TZ.md:40",
                          author="второй-наблюдатель", note="прогон 2", now=2000.0)
        check(o.get("version") == 2 and o.get("previous_version") == 1
              and o.get("observations") == 2 and o.get("previous_observations") == 1
              and o.get("strength") == "multiple_observations",
              "observe: версия 2, N=2, multiple_observations", str(o)[:140])
        check(o.get("value") == "значение", "observe: значение не изменилось")
        hist = store.history(fact_id=fid)
        vmap = {v["version"]: v for v in hist["versions"]}
        check(len(hist["versions"]) == 1 and vmap[1]["observations"] == 1
              and vmap[1]["action"] == "observed"
              and vmap[1].get("superseded_by") == f"{fid}:v2",
              "история: прежняя версия со своим N=1 и ссылкой на преемника",
              str(vmap.get(1))[:140])
        check(hist.get("observations") == 2 and hist.get("observation_rows") == 2
              and hist.get("active_version") == 2,
              "history: активная N=2, строк журнала 2", str(hist)[:120])
        before_snapshot = json.dumps(hist["versions"], ensure_ascii=False, sort_keys=True)
        rows = obs_rows(conn, fid)
        check(len(rows) == 2 and [r["observation"] for r in rows] == [1, 2]
              and rows[1]["source_ref"] == "docs/TZ.md:40" and rows[1]["note"] == "прогон 2",
              "журнал: второе наблюдение со своим провенансом", str(rows))
        current = store.recall(now=3000.0)["facts"][0]
        check(current["observations"] == 2 and current["strength"] == "multiple_observations"
              and "подтверждено наблюдениями: 2" in str(current.get("observation_note")),
              "recall: N=2 — подтверждено наблюдениями", str(current.get("observation_note")))

        print("\n" + "=" * 78)
        print("3. ПОВТОР OBSERVE → N=3; CAS expected_version — БЕЗ ИЗМЕНЕНИЙ")
        print("=" * 78)
        o2 = store.observe(fact_id=fid, source_kind="derived",
                           note="третье", now=2500.0)
        check(o2["version"] == 3 and o2["observations"] == 3 and len(obs_rows(conn, fid)) == 3,
              "третий observe: версия 3, N=3, три строки журнала", str(o2.get("observations")))
        code, detail = refusal(store.observe, fact_id=fid, source_kind="stated",
                               source_ref="docs/TZ.md:50", expected_version=1, now=3000.0)
        check(code == "version_conflict" and detail.get("current_version") == 3,
              "CAS: старый expected_version → version_conflict с текущей версией", code)
        after = store.recall(now=3000.0)["facts"][0]
        check(after["version"] == 3 and after["observations"] == 3
              and len(obs_rows(conn, fid)) == 3,
              "CAS: после отказа версия, N и журнал не изменились")
        hist2 = store.history(fact_id=fid)
        check(hist2["versions"][0] == hist["versions"][0]
              or json.dumps(hist2["versions"][0], sort_keys=True)
              == json.dumps(json.loads(before_snapshot)[0], sort_keys=True),
              "append-only: первая строка истории не переписана")
        check(len(hist2["versions"]) == 2, "история выросла на одну версию", str(len(hist2["versions"])))
        check(hist2["versions"][1]["observations"] == 2 and hist2["versions"][1]["version"] == 2,
              "вторая версия в истории несёт своё N=2", str(hist2["versions"][1].get("observations")))

        print("\n" + "=" * 78)
        print("4. REPLACE: НОВОЕ ЗНАЧЕНИЕ — N=1; ПРЕЖНИЕ ВЕРСИИ СО СВОИМ N")
        print("=" * 78)
        rep = store.replace(fact_id=fid, value="новое значение", now=4000.0)
        check(rep.get("version") == 4 and rep.get("observations") == 1
              and rep.get("strength") == "single_observation"
              and rep.get("previous_observations") == 3,
              "replace: новое значение N=1, прежнее N=3 названо", str(rep)[:140])
        hist3 = store.history(fact_id=fid)
        obs_by_version = {v["version"]: v["observations"] for v in hist3["versions"]}
        check(obs_by_version == {1: 1, 2: 2, 3: 3},
              "история хранит N каждой версии: 1, 2, 3", str(obs_by_version))
        o3 = store.observe(fact_id=fid, source_kind="stated", source_ref="docs/TZ.md:77",
                           now=5000.0)
        check(o3["version"] == 5 and o3["observations"] == 2
              and o3["value"] == "новое значение",
              "observe после замены подтверждает НОВОЕ значение (N=2)", str(o3)[:120])
        rows = obs_rows(conn, fid)
        check(len(rows) == 5 and [r["observation"] for r in rows] == [1, 2, 3, 1, 2],
              "журнал: номера наблюдений текущего значения начаты заново (1, 2)", str(rows))

        print("\n" + "=" * 78)
        print("5. ОТКАЗЫ И ПРОВЕНАНС")
        print("=" * 78)
        code, _ = refusal(store.observe, fact_id="нет-такого", source_kind="stated",
                          source_ref="docs/x.md:1")
        check(code == "fact_not_found", "нет факта → fact_not_found", code)
        gone = store.store(**base(subject="удаляемый", predicate="п"))
        store.forget(fact_id=gone["fact_id"], reason="забыт")
        code, _, = refusal(store.observe, fact_id=gone["fact_id"], source_kind="stated",
                           source_ref="docs/x.md:1")
        check(code == "fact_gone", "забытый факт → fact_gone", code)
        forg_hist = store.history(fact_id=gone["fact_id"])
        check(forg_hist["versions"][0]["observations"] == 1
              and forg_hist["versions"][0]["action"] == "forgotten",
              "история забвения хранит N", str(forg_hist["versions"][0].get("observations")))
        code, detail = refusal(store.observe, fact_id=fid, source_kind="stated",
                               source_ref="")
        check(code == "provenance_required",
              "stated без source_ref → provenance_required", code)
        legacy = store.store(**base(subject="без вида", predicate="п", source_kind="",
                                    source_ref=""))
        lo = store.observe(fact_id=legacy["fact_id"], source_kind="", source_ref="", now=2100.0)
        check(lo.get("strength") == "multiple_observations"
              and any("provenance_missing" in str(w) for w in (lo.get("warnings") or [])),
              "пустой вид наблюдения → legacy с названным предупреждением", str(lo.get("warnings")))

        print("\n" + "=" * 78)
        print("6. DERIVED И N: ОДНО НАБЛЮДЕНИЕ — ГИПОТЕЗА, ДВА — ПОДТВЕРЖДЕНО")
        print("=" * 78)
        der = store.store(**base(subject="вывод", predicate="правило",
                                 value="из одного прогона", source_kind="derived",
                                 confidence=0.5, source_ref="", now=1000.0))
        check(der["strength"] == "single_observation"
              and der["provenance"]["source_kind"] == "derived",
              "derived + N=1: гипотеза (single_observation)", str(der.get("strength")))
        der2 = store.observe(fact_id=der["fact_id"], source_kind="derived",
                             now=2000.0)
        check(der2["strength"] == "multiple_observations" and der2["observations"] == 2,
              "derived + N=2: подтверждено двумя наблюдениями", str(der2.get("strength")))

        print("\n" + "=" * 78)
        print("7. RECALL/HISTORY/EXPORT; ERASE УДАЛЯЕТ ЖУРНАЛ")
        print("=" * 78)
        exported = store.export()
        check(exported.get("total_observations", 0) >= 2
              and all("observations" in item for item in exported["facts"]),
              "export: observations в фактах и observation_log", str(exported.get("total_observations")))
        log_fact = [r for r in exported["observation_log"] if r["fact_id"] == fid]
        check(len(log_fact) == 5 and all("observations" in r for r in exported["history"]),
              "export: журнал наблюдений факта и N в истории",
              str(len(log_fact)))
        (tmp / "bkp").mkdir(parents=True, exist_ok=True)
        erased = store.erase(fact_id=der["fact_id"], confirm=True,
                             reason="проверка стирания", backup_dir=tmp / "bkp")
        left = conn.execute("SELECT COUNT(*) FROM fact_observation WHERE fact_id = ?",
                            (der["fact_id"],)).fetchone()[0]
        check(int(left) == 0, "erase удаляет строки журнала наблюдений", str(erased)[:100])

        print("\n" + "=" * 78)
        print("8. TTL: OBSERVE СРОК НЕ ПРОДЛЕВАЕТ И НЕ ВОСКРЕШАЕТ")
        print("=" * 78)
        ttl = store.store(**base(subject="срок", predicate="п", ttl_class="tone", now=1000.0))
        deadline = ttl["expires_at"]
        store.observe(fact_id=ttl["fact_id"], source_kind="stated", source_ref="docs/TZ.md:90",
                      now=1000.0 + 10 * facts_mod.DAY)
        later = 1000.0 + 20 * facts_mod.DAY
        hidden = store.recall(now=later)
        shown = store.recall(now=later, include_expired=True)
        item = [x for x in shown["facts"] if x["fact_id"] == ttl["fact_id"]][0]
        check(item["expires_at"] == deadline and item["expired"] is True
              and item["observations"] == 2,
              "observe не продлил срок; истёкший остался истёкшим, N вырос",
              str((item["expires_at"], deadline, item["observations"])))
        check(all(x["fact_id"] != ttl["fact_id"] for x in hidden["facts"]),
              "истёкший по-прежнему скрыт из обычного recall")

        print("\n" + "=" * 78)
        print("9. МИГРАЦИЯ СТАРОЙ БАЗЫ: КОЛОНКИ И ПЕРВОЕ НАБЛЮДЕНИЕ")
        print("=" * 78)
        old = sqlite3.connect(":memory:")
        old.row_factory = sqlite3.Row
        old.executescript(
            "CREATE TABLE fact (fact_id TEXT PRIMARY KEY, namespace TEXT NOT NULL,"
            " subject TEXT NOT NULL, predicate TEXT NOT NULL, object_value TEXT NOT NULL,"
            " confidence REAL NOT NULL DEFAULT 1.0, tags TEXT NOT NULL DEFAULT '',"
            " version INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL,"
            " updated_at REAL NOT NULL, expires_at REAL,"
            " is_deleted INTEGER NOT NULL DEFAULT 0, path TEXT NOT NULL DEFAULT '',"
            " rev_id TEXT NOT NULL DEFAULT '', agent TEXT NOT NULL DEFAULT '',"
            " task TEXT NOT NULL DEFAULT '',"
            " source_kind TEXT NOT NULL DEFAULT 'legacy',"
            " source_ref TEXT NOT NULL DEFAULT '', stated_at REAL NOT NULL DEFAULT 0,"
            " author TEXT NOT NULL DEFAULT '');"
            "CREATE TABLE fact_history (history_id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " fact_id TEXT NOT NULL, version INTEGER NOT NULL, namespace TEXT NOT NULL,"
            " subject TEXT NOT NULL, predicate TEXT NOT NULL, object_value TEXT NOT NULL,"
            " confidence REAL NOT NULL, tags TEXT NOT NULL DEFAULT '',"
            " created_at REAL NOT NULL, superseded_at REAL NOT NULL, action TEXT NOT NULL);")
        old.execute(
            "INSERT INTO fact(fact_id, namespace, subject, predicate, object_value,"
            " confidence, tags, version, created_at, updated_at, source_kind, source_ref,"
            " stated_at, author) VALUES('old1','default','старый','п','значение',0.9,"
            "'',1,1000.0,1000.0,'stated','docs/old.md:5',1000.0,'кто-то')")
        old.commit()
        migrated = facts_mod.FactStore(types.SimpleNamespace(conn=old))
        cols = {str(r[1]) for r in old.execute("PRAGMA table_info(fact)")}
        check("observations" in cols and "observations" in {
            str(r[1]) for r in old.execute("PRAGMA table_info(fact_history)")},
            "миграция: колонка observations появилась в обеих таблицах")
        row = old.execute("SELECT observations FROM fact WHERE fact_id='old1'").fetchone()
        check(int(row["observations"]) == 1, "миграция: у старого факта N=1")
        mrows = obs_rows(old, "old1")
        check(len(mrows) == 1 and mrows[0]["observation"] == 1
              and mrows[0]["source_ref"] == "docs/old.md:5",
              "миграция: первое наблюдение из провенанса факта", str(mrows))
        migrated.observe(fact_id="old1", source_kind="stated", source_ref="docs/old.md:9",
                         now=3000.0)
        check(migrated.recall(now=3000.0)["facts"][0]["observations"] == 2,
              "старый факт принимает наблюдения после миграции")

        print("\n" + "=" * 78)
        print("10. ФАСАД: STORE → OBSERVE → RECALL/HISTORY; ОТКАЗ; COMMUNITY")
        print("=" * 78)
        proj = tmp / "proj"
        (proj / "src").mkdir(parents=True)
        for i in range(3):
            (proj / "src" / f"m{i}.py").write_text(
                f"def alpha_{i}(value):\n    return value + {i}\n",
                encoding="utf-8", newline="\n")
        cfg_path, _ = create_config(proj, project="factobs",
                                    config_path=proj / "factobs.yaml")
        t = cfg_path.read_text(encoding="utf-8").replace(
            "joern_enabled: true", "joern_enabled: false")
        cfg_path.write_text(t, encoding="utf-8", newline="\n")
        cfg = load_config(cfg_path)
        idx = Indexer(cfg)
        try:
            rep = idx.run(with_vectors=False, budget_seconds=120)
        finally:
            idx.close()
        check(rep.ok, "временный корпус собран", str(getattr(rep, "notes", ""))[:100])

        saved_env = {k: os.environ.get(k) for k in (
            edition_mod.LICENSE_ENV, edition_mod.PUBKEY_ENV,
            edition_mod.DECLARED_ENV, edition_mod.BASELINE_ENV)}
        os.environ.setdefault("RAGRAF_SECRETS_KEY",
                              base64.b64encode(secrets.token_bytes(32)).decode("ascii"))
        os.environ[edition_mod.LICENSE_ENV] = str(tmp / "absent.license")
        os.environ[edition_mod.PUBKEY_ENV] = ""
        os.environ.pop(edition_mod.DECLARED_ENV, None)
        os.environ.pop(edition_mod.BASELINE_ENV, None)
        try:
            community = Facade(cfg, tool="test", telemetry=False, watch=False)
            try:
                refused = community.op_fact_observe(fact_id="x", source_kind="stated",
                                                    source_ref="docs/a.md:1")
                check(str(refused.get("error", "")).startswith("EditionRefusal")
                      and (refused.get("refused") or {}).get("feature") == "memory-facts",
                      "Community: fact_observe отказывает по изданию memory-facts",
                      str(refused.get("error"))[:100])
            finally:
                community.close()
        finally:
            for k, v in saved_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

        key = _STATE / "key.txt"
        signing.ensure_key(key)
        lic = _STATE / "factobs.license"
        lic.write_bytes(json.dumps(
            {"schema": 1, "edition": "enterprise", "licensee": "проверка",
             "expires_at": "2099-12-31"}, ensure_ascii=False, indent=2).encode("utf-8"))
        signing.sign_file(lic, key)
        os.environ[edition_mod.LICENSE_ENV] = str(lic)
        os.environ[edition_mod.PUBKEY_ENV] = signing.public_key_b64(key)
        os.environ.pop(edition_mod.DECLARED_ENV, None)
        os.environ.pop(edition_mod.BASELINE_ENV, None)

        f = Facade(cfg, tool="test", telemetry=False, watch=False)
        try:
            st = f.op_fact_store(subject="фасад", predicate="свойство", value="значение",
                                 source_kind="stated", source_ref="docs/a.md:1",
                                 author="тестер")
            sr = st.get("result") or {}
            check(st.get("found") is True and sr.get("observations") == 1
                  and sr.get("strength") == "single_observation",
                  "фасад: fact_store → N=1", str(sr.get("strength")))
            ffid = str(sr.get("fact_id") or "")
            ob = f.op_fact_observe(fact_id=ffid, source_kind="stated",
                                   source_ref="docs/a.md:9", author="второй",
                                   note="наблюдение фасада")
            ores = ob.get("result") or {}
            check(ob.get("found") is True and ores.get("version") == 2
                  and ores.get("observations") == 2
                  and ores.get("strength") == "multiple_observations",
                  "фасад: fact_observe → версия 2, N=2", str(ores)[:120])
            rec = f.op_fact_recall(namespace="default")
            rfacts = [x for x in (rec.get("result") or [])
                      if isinstance(x, dict) and x.get("fact_id") == ffid]
            check(len(rfacts) == 1 and rfacts[0]["observations"] == 2
                  and rfacts[0]["strength"] == "multiple_observations",
                  "фасад: recall несёт N=2", str(rfacts[:1])[:120])
            his = f.op_fact_history(fact_id=ffid)
            hvers = his.get("result") or []
            check(his.get("observations") == 2 and his.get("observation_rows") == 2
                  and hvers and hvers[0]["observations"] == 1,
                  "фасад: history несёт N по версиям и строки журнала",
                  str((his.get("observations"), his.get("observation_rows"))))
            miss = f.op_fact_observe(fact_id="нет-такого", source_kind="stated",
                                     source_ref="docs/a.md:1")
            check(miss.get("found") is False
                  and (miss.get("refused") or {}).get("code") == "fact_not_found",
                  "фасад: нет факта → found=false, код fact_not_found",
                  str((miss.get("refused") or {}).get("code")))
            n1 = f.op_fact_store(subject="одно", predicate="п", value="v",
                                 source_kind="stated", source_ref="docs/b.md:1",
                                 author="t")
            check("N=1" in " ".join(str(x) for x in (n1.get("limits") or []))
                  or n1["result"]["strength"] == "single_observation",
                  "фасад: store N=1 называет гипотезу")
        finally:
            f.close()

        print("\n" + "=" * 78)
        print("11. CLI И MCP: OPERATION, СХЕМА, ОБРАБОТЧИК")
        print("=" * 78)
        from ragraf import cli as cli_mod  # noqa: E402
        from ragraf import mcp_server  # noqa: E402

        check("fact_observe" in cli_mod.OPS, "fact_observe в OPS CLI")
        tools = {tt["name"]: tt for tt in mcp_server.TOOLS}
        schema = (tools.get("ragraf_fact_observe") or {}).get("inputSchema") or {}
        check("fact_id" in (schema.get("properties") or {})
              and schema.get("required") == ["fact_id"],
              "ragraf_fact_observe: схема объявляет fact_id обязательным")
        src_mcp = (REPO / "src" / "ragraf" / "mcp_server.py").read_text(encoding="utf-8")
        check('"ragraf_fact_observe": lambda a: f().op_fact_observe(' in src_mcp,
              "обработчик ragraf_fact_observe подключён")

        env = dict(os.environ)
        proc = subprocess.run(
            [sys.executable, str(TOOL), "-p", str(cfg_path), "--json",
             "query", "fact_observe", "--fact-id", ffid,
             "--fact-source-kind", "stated", "--fact-source-ref", "docs/a.md:12",
             "--fact-author", "cli"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=str(REPO), env=env)
        check(proc.returncode == 0, "CLI fact_observe: код 0", (proc.stderr or "")[-160:])
        try:
            body = json.loads(proc.stdout)
        except Exception:  # noqa: BLE001
            body = {}
        cres = body.get("result") or {}
        check(body.get("found") is True and cres.get("observations") == 3
              and cres.get("version") == 3,
              "CLI fact_observe: версия 3, N=3", str(cres)[:120])
    finally:
        pass

    print(f"\nитог: пройдено {PASS}, провалено {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
