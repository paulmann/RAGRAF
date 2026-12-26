"""Гейт графового канала: обход по рёбрам только под тип вопроса (graph-justification-gate).

Идея 19.07.2026 (7/10, Pro): перед графовым каналом вопрос классифицируется
правилом, а не настройкой, — один факт / цепочка / сводка по корпусу.
На простом факте графовый канал не зовётся: ответ идёт плоским гибридным
поиском, отказ назван (`graph_skipped`: «single fact, chain length 0»).
На цепочке идёт обход рёбер (hop_budget 3) и называет длину пути и узлы.
На сводке по корпусу — канал сообществ и карты, без обхода рёбер.

Проверяется:
  1. Правило question_kind (single_fact/chain/summary) на русских вопросах и
     приманках; mode прежний (совместимость с tests/test_routing.py).
  2. Решение graph_gate: skipped с точной причиной; chain — used/walk/hop 3;
     summary — used, walk=false, ops сообществ; детерминизм.
  3. Направление обхода: «кто вызывает» → callers, «кого вызывает» → callees.
  4. Фасад на временном корпусе: цепочка (shared ← user_0 ← w_0 ← x_0 ← y_0)
     — обход depth 3, y_0 (4-й уровень) не входит; single_fact — graph_skipped
     в конверте и обхода нет даже с entity; summary — без обхода; chain без
     entity и с неизвестным entity — walk.found=false с причиной, маршрут found;
     детерминизм; старые поля ответа на месте.
  5. MCP: схема ragraf_route_question объявляет entity; обработчик передаёт.
  6. CLI: --entity доходит до обхода (graph.walk.found=true, узлы и длина).

Набор герметичен: временный корпус (Python-файлы), временные каталоги
состояния; вектора выключены.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-graphgate-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_GATE_STATE"] = str(_STATE / "gate_state.json")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import edition as edition_mod  # noqa: E402
from ragraf import routing  # noqa: E402
from ragraf import signing  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.init_corpus import create_config  # noqa: E402

# query-router — возможность Pro: маршрут вопроса гейтован изданием, поэтому
# герметичная проверка выдаёт себе временную лицензию enterprise в temp-каталоге.
_KEY = _STATE / "key.txt"
signing.ensure_key(_KEY)
_LICENSE = _STATE / "graphgate.license"
_LICENSE.write_bytes(json.dumps(
    {"schema": 1, "edition": "enterprise", "licensee": "проверка",
     "expires_at": "2099-12-31"}, ensure_ascii=False, indent=2).encode("utf-8"))
signing.sign_file(_LICENSE, _KEY)
os.environ[edition_mod.LICENSE_ENV] = str(_LICENSE)
os.environ[edition_mod.PUBKEY_ENV] = signing.public_key_b64(_KEY)
os.environ.pop(edition_mod.DECLARED_ENV, None)
os.environ.pop(edition_mod.BASELINE_ENV, None)
os.environ.setdefault("RAGRAF_SECRETS_KEY",
                      base64.b64encode(secrets.token_bytes(32)).decode("ascii"))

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


def make_project(root: Path) -> Path:
    (root / "src").mkdir(parents=True)
    lines = [
        "def shared(value):",
        "    total = 0",
        "    for item in value:",
        "        total += item",
        "    return total",
        "",
        "def user_0(value):",
        "    return shared(value) + 0",
        "",
        "def w_0(value):",
        "    return user_0(value) + 1",
        "",
        "def x_0(value):",
        "    return w_0(value) + 2",
        "",
        "def y_0(value):",
        "    return x_0(value) + 3",
        "",
    ]
    (root / "src" / "base.py").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    for i in range(2):
        extra = [f"def alpha_{i}(value):", f"    return value + {i}", ""]
        (root / "src" / f"m{i}.py").write_text("\n".join(extra), encoding="utf-8",
                                               newline="\n")
    cfg_path, _ = create_config(root, project="graphgate",
                                config_path=root / "graphgate.yaml")
    t = cfg_path.read_text(encoding="utf-8").replace(
        "joern_enabled: true", "joern_enabled: false")
    cfg_path.write_text(t, encoding="utf-8", newline="\n")
    return cfg_path


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_graphgate_"))
    try:
        print("=" * 78)
        print("1. ПРАВИЛО question_kind И ПРИМАНКИ")
        print("=" * 78)
        cases = [
            ("где определена функция stable_id", "single_fact", "local"),
            ("что такое порог доказательства", "single_fact", "hybrid"),
            ("как читается заголовок файла bsl", "single_fact", "global"),
            ("найди литерал \"WRITE_COMMAND\"", "single_fact", "naive"),
            ("кто вызывает record_index_run", "chain", "local"),
            ("кто вызывает op_search и кто вызывает его вызывающих", "chain", "local"),
            ("как вызов доходит через кого от button3_Click", "chain", "local"),
            ("цепочка вызовов от Classify до Decrypt", "chain", "global"),
            ("кого вызывает w_0 и что дальше", "chain", "local"),
            ("из чего состоит корпус: какие подсистемы", "summary", "global"),
            ("сводка по модулям корпуса", "summary", "hybrid"),
            ("обзор архитектуры приложения", "summary", "global"),
            ("как устроена подсистема поиска", "summary", "global"),
        ]
        for question, kind, mode in cases:
            data = routing.classify(question)
            check(data.get("question_kind") == kind,
                  f"тип {kind}: {question[:46]}", str(data.get("question_kind")))
            check(data.get("mode") == mode,
                  f"режим прежний ({mode}): {question[:46]}", str(data.get("mode")))
        check(routing.QUESTION_KINDS == ("single_fact", "chain", "summary"),
              "словарь типов закрыт и назван", str(routing.QUESTION_KINDS))

        print("\n" + "=" * 78)
        print("2. РЕШЕНИЕ ГЕЙТА: skipped С ПРИЧИНОЙ, chain — ОБХОД, summary — СООБЩЕСТВА")
        print("=" * 78)
        sf = routing.classify("где определена функция stable_id")
        g = sf.get("graph") or {}
        check(g.get("decision") == "skipped" and g.get("walk") is False and g.get("ops") == [],
              "single_fact: graph skipped, walk=false, ops пусты", str(g))
        check(g.get("reason") == "single fact, chain length 0",
              "причина отказа ровно «single fact, chain length 0»", str(g.get("reason")))
        ch = routing.classify("кто вызывает record_index_run")
        cg = ch.get("graph") or {}
        check(cg.get("decision") == "used" and cg.get("walk") is True
              and cg.get("hop_budget") == 3
              and cg.get("ops") == ["callers", "callees", "impact"],
              "chain: graph used, walk=true, hop_budget=3, ops обхода", str(cg))
        sm = routing.classify("из чего состоит корпус: какие подсистемы")
        sg = sm.get("graph") or {}
        check(sg.get("decision") == "used" and sg.get("walk") is False
              and sg.get("hop_budget") == 0
              and sg.get("ops") == ["communities", "repo_map"],
              "summary: graph used (сообщества/карта), обхода нет", str(sg))
        check(all(op in {"symbol", "callers", "search", "grep", "repo_map",
                         "communities", "callees", "impact"}
                  for op in (cg.get("ops") or []) + (sg.get("ops") or [])),
              "ops гейта — существующие операции фасада", str(cg.get("ops")) + str(sg.get("ops")))
        check(routing.classify("кто вызывает record_index_run")
              == routing.classify("кто вызывает record_index_run"),
              "решение детерминировано (два вызова равны)")

        print("\n" + "=" * 78)
        print("3. НАПРАВЛЕНИЕ ОБХОДА")
        print("=" * 78)
        check(routing.walk_direction("кто вызывает shared") == "callers",
              "«кто вызывает» → callers")
        check(routing.walk_direction("кого вызывает w_0") == "callees",
              "«кого вызывает» → callees")
        check(routing.walk_direction("расскажи про вызовы") == "callers",
              "по умолчанию callers")

        print("\n" + "=" * 78)
        print("4. ФАСАД: ОБХОД РЁБЕР, ГРАНИЦА 3 ХОПОВ, ОТКАЗЫ, СТАРЫЕ ПОЛЯ")
        print("=" * 78)
        cfg_path = make_project(tmp / "proj")
        cfg = load_config(cfg_path)
        idx = Indexer(cfg)
        try:
            rep = idx.run(with_vectors=False, budget_seconds=120)
        finally:
            idx.close()
        check(rep.ok, "корпус собран", str(getattr(rep, "notes", ""))[:120])
        f = Facade(cfg, watch=False, telemetry=False)

        walk_r = f.op_route_question("кто вызывает shared и кто вызывает его вызывающих",
                                     entity="src/base.py:shared")
        wr = walk_r.get("result") or {}
        wg = wr.get("graph") or {}
        walk = wg.get("walk") or {}
        nodes = walk.get("nodes") or []
        by_level: dict[int, list[str]] = {}
        for n in nodes:
            by_level.setdefault(int(n.get("level") or 0), []).append(n.get("fqn") or "")
        check(wr.get("question_kind") == "chain" and wg.get("decision") == "used",
              "chain: тип и решение в результате", str(wr.get("question_kind")))
        check(walk.get("found") is True and walk.get("entity") == "src/base.py:shared",
              "обход начат от разрешённого fqn", str(walk.get("entity")))
        check(walk.get("direction") == "callers" and walk.get("hop_budget") == 3,
              "направление callers, предел 3 хопа", str(walk.get("direction")))
        check("src/base.py:user_0" in (by_level.get(1) or []),
              "уровень 1: user_0 вызывает shared", str(by_level.get(1)))
        check("src/base.py:w_0" in (by_level.get(2) or []),
              "уровень 2: w_0 через user_0", str(by_level.get(2)))
        check("src/base.py:x_0" in (by_level.get(3) or []),
              "уровень 3: x_0", str(by_level.get(3)))
        check("src/base.py:y_0" not in [n.get("fqn") for n in nodes],
              "y_0 (4-й уровень) НЕ входит: hop 2–3 не дальше", str(by_level.get(4)))
        check(walk.get("path_length") == 3, "длина пути названа: 3", str(walk.get("path_length")))
        check(walk.get("count") == len(nodes) and len(nodes) >= 3,
              "узлы перечислены, count = длине списка", str(walk.get("count")))
        check(any("длина пути 3" in str(x) for x in (walk_r.get("limits") or [])),
              "строка limits называет длину пути", str((walk_r.get("limits") or [])[-1:]))
        check(all({"fqn", "level", "edge_kind", "provenance", "confidence", "path"} <= set(n)
                  for n in nodes), "у узла есть fqn/level/edge_kind/provenance/confidence/path")

        callees_r = f.op_route_question("кого вызывает w_0 и что дальше",
                                        entity="src/base.py:w_0")
        cw = ((callees_r.get("result") or {}).get("graph") or {}).get("walk") or {}
        c_nodes = {n.get("fqn"): n.get("level") for n in (cw.get("nodes") or [])}
        check(cw.get("direction") == "callees" and cw.get("found") is True,
              "chain «кого вызывает»: направление callees", str(cw.get("direction")))
        check(c_nodes.get("src/base.py:user_0") == 1 and c_nodes.get("src/base.py:shared") == 2,
              "callees: user_0 (1) → shared (2)", str(c_nodes))
        check(cw.get("path_length") == 2, "длина пути callees: 2", str(cw.get("path_length")))

        sf_r = f.op_route_question("где определена функция shared")
        sf_res = sf_r.get("result") or {}
        check(sf_res.get("question_kind") == "single_fact"
              and (sf_r.get("graph_skipped") or {}).get("reason") == "single fact, chain length 0",
              "single_fact: graph_skipped в конверте с точной причиной", str(sf_r.get("graph_skipped")))
        check((sf_res.get("graph") or {}).get("walk") is None, "single_fact: обхода нет")
        sf_e = f.op_route_question("где определена функция shared", entity="src/base.py:shared")
        check((sf_e.get("result") or {}).get("graph", {}).get("walk") is None
              and (sf_e.get("graph_skipped") or {}).get("reason") == "single fact, chain length 0",
              "приманка: single_fact с entity всё равно не идёт по рёбрам")

        sm_r = f.op_route_question("из чего состоит корпус: какие подсистемы")
        sm_g = (sm_r.get("result") or {}).get("graph") or {}
        check(sm_g.get("decision") == "used" and sm_g.get("walk") is None
              and sm_g.get("ops") == ["communities", "repo_map"],
              "summary: канал сообществ и карты, обхода нет", str(sm_g))
        check("graph_skipped" not in sm_r, "summary: graph_skipped не выставляется")

        no_ent = f.op_route_question("кто вызывает shared")
        nw = ((no_ent.get("result") or {}).get("graph") or {}).get("walk") or {}
        check(no_ent.get("found") is True and nw.get("found") is False
              and nw.get("reason") == "entity не задан",
              "chain без entity: walk.found=false, причина названа", str(nw))
        check(any("стартовый узел" in str(x) for x in (no_ent.get("limits") or [])),
              "chain без entity: строка в limits")

        bad_ent = f.op_route_question("кто вызывает zzz_nothing", entity="src/base.py:zzz_nothing")
        bw = ((bad_ent.get("result") or {}).get("graph") or {}).get("walk") or {}
        check(bad_ent.get("found") is True and bw.get("found") is False
              and "символ не найден" in str(bw.get("reason")),
              "chain с неизвестным entity: walk.found=false, маршрут found", str(bw))

        again = f.op_route_question("кто вызывает shared и кто вызывает его вызывающих",
                                    entity="src/base.py:shared")
        check((again.get("result") or {}).get("graph") == wr.get("graph"),
              "обход детерминирован: два вызова дают один graph")
        check(all(k in wr for k in ("mode", "search_mode", "keys", "plan", "reasons",
                                    "confidence", "docs")),
              "прежние поля ответа маршрута на месте", str([k for k in wr if k not in ("graph",)]))
        ref = routing.classify("кто вызывает shared и кто вызывает его вызывающих")
        check(wr.get("mode") == ref.get("mode")
              and wr.get("plan") == routing.plan_for(ref.get("mode"),
                                                      bool((ref.get("keys") or {}).get("low")))
              and wr.get("plan") == ref.get("plan"),
              "режим и план прежние: совпадают с routing.classify без гейта",
              str(wr.get("plan")) + " vs " + str(ref.get("plan")))

        print("\n" + "=" * 78)
        print("5. MCP: СХЕМА ОБЪЯВЛЯЕТ entity, ОБРАБОТЧИК ПЕРЕДАЁТ")
        print("=" * 78)
        from ragraf import mcp_server  # noqa: E402

        tools = {t["name"]: t for t in mcp_server.TOOLS}
        props = (tools.get("ragraf_route_question") or {}).get("inputSchema", {}).get("properties", {})
        check("entity" in props and props["entity"].get("type") == "string",
              "ragraf_route_question: в схеме есть entity")
        src_mcp = (REPO / "src" / "ragraf" / "mcp_server.py").read_text(encoding="utf-8")
        check('entity=str(a.get("entity") or "")' in src_mcp,
              "обработчик ragraf_route_question передаёт entity")

        print("\n" + "=" * 78)
        print("6. CLI: --entity ДОХОДИТ ДО ОБХОДА")
        print("=" * 78)
        env = dict(os.environ)
        proc = subprocess.run(
            [sys.executable, str(TOOL), "-p", str(cfg_path), "--json",
             "query", "route_question", "кто вызывает shared", "--entity", "src/base.py:shared"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=str(REPO), env=env)
        check(proc.returncode == 0, "CLI route_question --entity: код 0", (proc.stderr or "")[-160:])
        try:
            body = json.loads(proc.stdout)
        except Exception:  # noqa: BLE001
            body = {}
        cli_walk = ((body.get("result") or {}).get("graph") or {}).get("walk") or {}
        check(cli_walk.get("found") is True and cli_walk.get("direction") == "callers"
              and int(cli_walk.get("path_length") or 0) >= 1,
              "CLI: обход выполнен (found, direction, длина пути)",
              str({k: cli_walk.get(k) for k in ("found", "direction", "path_length", "count")}))
        proc2 = subprocess.run(
            [sys.executable, str(TOOL), "-p", str(cfg_path), "--json",
             "query", "route_question", "где определена функция shared"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=str(REPO), env=env)
        try:
            body2 = json.loads(proc2.stdout)
        except Exception:  # noqa: BLE001
            body2 = {}
        check((body2.get("graph_skipped") or {}).get("reason") == "single fact, chain length 0",
              "CLI single_fact: graph_skipped с точной причиной",
              str(body2.get("graph_skipped")))
    finally:
        pass

    print(f"\nитог: пройдено {PASS}, провалено {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
