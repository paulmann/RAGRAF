"""Бюджет ответа операций чтения (answer-budget, 7/10, Pro).

Идея 03.12.2026: у пяти операций чтения (`search`, `symbol`, `code`,
`callers`, `live_read`) объявлен потолок токенов (`tiktoken`, `o200k_base`) и
поле ответа `budget {limit, used, truncated, reason}`; при превышении выдача
сокращается детерминированно — по рангу (хвостовые элементы списка), а не
обрезкой середины элемента; в ответе названо, как добрать остальное
(`--full` снимает потолок). Числа потолков — из замера
`tools/measure_answer_budget.py` (`tools/data/answer_budget_ragraf.json`).

Проверяется:
  1. объявление: пять операций, потолок = derive_limit(measured_max), rest
     называет --full;
  2. норма на фикстуре: поле budget есть у всех пяти операций, used = токены
     JSON result, truncated=false, reason пустой;
  3. сокращение списка (search): результат — префикс полного, порядок ранга
     сохранён, ни один элемент не изменён; kept/omitted/reason/rest;
     повтор даёт те же числа (детерминизм);
  4. --full / full=true: потолок снят, ответ целиком, used > limit;
  5. callers: режется items, count остаётся полным; live_read: текст — префикс
     строк, requested не подменяется;
  6. один элемент больше потолка (code): показан целиком, причина названа;
  7. answer_mode не сокращается; found=false — budget с used=0;
  8. деградация: ошибка счёта токенов не отнимает ответ (запись в limits);
     без tiktoken способ назван approx:chars/4;
  9. MCP: схемы пяти инструментов объявляют full; обработчики передают full;
 10. CLI: `query search ... --full` разобран и снимает потолок;
 11. набор замера: 10 вопросов, поля у каждого; числа BUDGETS согласованы
     с правилом вывода потолка.

Набор герметичен: временный корпус (Python-файлы), временные каталоги
состояния; вектора выключены.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-budget-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_GATE_STATE"] = str(_STATE / "gate_state.json")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import budget as budget_mod  # noqa: E402
from ragraf import measure as measure_mod  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.init_corpus import create_config  # noqa: E402

PASS = 0
FAIL = 0

OPS5 = ("search", "symbol", "code", "callers", "live_read")
TOOL = REPO / "tools" / "ragraf.py"


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))


def patched(op: str, **fields) -> dict:
    """Временно заменить поля объявления операции; вернуть прежнее значение."""
    old = copy.deepcopy(budget_mod.BUDGETS[op])
    budget_mod.BUDGETS[op] = {**old, **fields}
    return old


def restore(op: str, old: dict) -> None:
    budget_mod.BUDGETS[op] = old


def make_project(root: Path) -> Path:
    (root / "src").mkdir(parents=True)
    base = ["def shared(value):", "    total = 0", "    for item in value:",
            "        total += item", "    return total", ""]
    for i in range(9):
        base += [f"def user_{i}(value):", f"    return shared(value) + {i}", "", ""]
    (root / "src" / "base.py").write_text("\n".join(base) + "\n",
                                         encoding="utf-8", newline="\n")
    for i in range(6):
        lines = [f"def alpha_{i}(value):", "    total = 0", "    for item in value:",
                 f"        total += item * {i + 1}", "    return total", ""]
        lines += [f"def alpha_caller_{i}(value):",
                  f"    return alpha_{i}(value) + alpha_{i}(value)", ""]
        (root / "src" / f"m{i}.py").write_text("\n".join(lines) + "\n",
                                               encoding="utf-8", newline="\n")
    cfg_path, _ = create_config(root, project="budgetcheck",
                                config_path=root / "budgetcheck.yaml")
    t = cfg_path.read_text(encoding="utf-8").replace(
        "joern_enabled: true", "joern_enabled: false")
    cfg_path.write_text(t, encoding="utf-8", newline="\n")
    return cfg_path


def tokens(value) -> int:
    return budget_mod.tokens_of(value)[0]


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_budget_"))
    try:
        print("=" * 78)
        print("1. ОБЪЯВЛЕНИЕ: ПЯТЬ ОПЕРАЦИЙ, ПОТОЛОК ИЗ ЗАМЕРА")
        print("=" * 78)
        check(set(budget_mod.BUDGET_OPS) == set(OPS5) and set(budget_mod.BUDGETS) == set(OPS5),
              "объявлены ровно пять операций чтения", str(budget_mod.BUDGET_OPS))
        for op in OPS5:
            spec = budget_mod.BUDGETS[op]
            check(isinstance(spec.get("limit"), int) and spec["limit"] > 0,
                  f"{op}: потолок — целое положительное", str(spec.get("limit")))
            check(spec["limit"] == budget_mod.derive_limit(int(spec["measured_max"])),
                  f"{op}: потолок равен правилу derive_limit(measured_max)",
                  f"{spec['limit']} vs {budget_mod.derive_limit(int(spec['measured_max']))}")
            check(spec["limit"] % budget_mod.ROUND_TO == 0,
                  f"{op}: потолок кратен 500", str(spec["limit"]))
            check("--full" in str(spec.get("rest") or ""),
                  f"{op}: подсказка добора называет --full", str(spec.get("rest")))
        check(budget_mod.derive_limit(4830) == 5000 and budget_mod.derive_limit(500) == 500
              and budget_mod.derive_limit(501) == 1000,
              "derive_limit: вверх до 500, ровно 500 остаётся 500",
              f"{budget_mod.derive_limit(4830)}/{budget_mod.derive_limit(500)}/{budget_mod.derive_limit(501)}")

        print("\n" + "=" * 78)
        print("2. ФИКСТУРА И НОРМА: ПОЛЕ BUDGET У ВСЕХ ПЯТИ ОПЕРАЦИЙ")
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

        r = f.op_search("alpha", limit=5, with_text=True)
        b = r.get("budget") or {}
        check(b.get("limit") == 5500 and b.get("truncated") is False and b.get("reason") == "",
              "search: budget в норме — truncated=false, reason пуст", str(b)[:140])
        check(b.get("used") == tokens(r.get("result")),
              "search: used = токены JSON результата", f"{b.get('used')} vs {tokens(r.get('result'))}")
        check(str(b.get("method")).startswith("tiktoken:o200k_base"),
              "search: способ счёта назван (tiktoken:o200k_base)", str(b.get("method")))

        sym = f.op_symbol("shared")
        sb = sym.get("budget") or {}
        check(sb.get("limit") == 3000 and sb.get("truncated") is False
              and sb.get("used") == tokens(sym.get("result")),
              "symbol: budget в норме", str(sb)[:140])
        code = f.op_code("alpha_0")
        cb = code.get("budget") or {}
        check(cb.get("limit") == 20000 and cb.get("used") == tokens(code.get("result")),
              "code: budget в норме", str(cb)[:140])
        call = f.op_callers("src/base.py:shared", limit=50)
        kb = call.get("budget") or {}
        check(kb.get("limit") == 3500 and kb.get("used") == tokens(call.get("result")),
              "callers: budget в норме", str(kb)[:140])
        lr = f.op_live_read("src/m0.py", start=1, end=20)
        lb = lr.get("budget") or {}
        check(lb.get("limit") == 6000 and lb.get("used") == tokens(lr.get("result")),
              "live_read: budget в норме", str(lb)[:140])

        print("\n" + "=" * 78)
        print("3. СОКРАЩЕНИЕ СПИСКА: ПРЕФИКС ПО РАНГУ, НИ ОДИН ЭЛЕМЕНТ НЕ ИЗМЕНЁН")
        print("=" * 78)
        full = f.op_search("alpha", limit=10, with_text=True, full=True)
        items_full = full["result"]
        check(len(items_full) >= 4 and (full.get("budget") or {}).get("truncated") is False,
              "full=true: ответ целиком, truncated=false", f"hits={len(items_full)}")
        n_full = len(items_full)
        old = patched("search", limit=300)
        try:
            t1 = f.op_search("alpha", limit=10, with_text=True)
            tb = t1.get("budget") or {}
            kept = tb.get("kept")
            check(tb.get("truncated") is True and isinstance(kept, int) and 1 <= kept < n_full,
                  "потолок 300: ответ сокращён", f"kept={kept} n={n_full}")
            check(t1["result"] == items_full[:kept],
                  "результат — точный префикс полного списка (порядок ранга сохранён)")
            check(all(a == b for a, b in zip(t1["result"], items_full[:kept])),
                  "ни один оставленный элемент не изменён (середина не режется)")
            check(tb.get("omitted") == n_full - kept,
                  "omitted = сколько отброшено", f"{tb.get('omitted')} vs {n_full - kept}")
            check(str(old.get("limit")) in str(tb.get("reason")) or "300" in str(tb.get("reason")),
                  "reason называет потолок и числа", str(tb.get("reason"))[:120])
            check("--full" in str(tb.get("rest") or ""),
                  "rest называет, как добрать остальное (--full)", str(tb.get("rest"))[:90])
            check(tb.get("used") == tokens(t1["result"]) and int(tb.get("used")) <= 300,
                  "used пересчитан по сокращённому результату и ≤ потолка",
                  f"{tb.get('used')}")
            t2 = f.op_search("alpha", limit=10, with_text=True)
            check(t2["result"] == t1["result"] and t2.get("budget") == t1.get("budget"),
                  "детерминизм: повтор даёт те же элементы и тот же budget")

            print("\n" + "=" * 78)
            print("4. --FULL СНИМАЕТ ПОТОЛОК")
            print("=" * 78)
            rf = f.op_search("alpha", limit=10, with_text=True, full=True)
            fb = rf.get("budget") or {}
            check(rf["result"] == items_full and len(rf["result"]) == n_full,
                  "full=true при потолке 300: список полный")
            check(fb.get("truncated") is False and int(fb.get("used")) > 300,
                  "full=true: used > потолка назван честно", str(fb.get("used")))
            check("full" in str(fb.get("reason")), "reason называет снятие флагом full",
                  str(fb.get("reason"))[:80])
        finally:
            restore("search", old)

        print("\n" + "=" * 78)
        print("5. CALLERS И LIVE_READ: ITEMS И СТРОКИ")
        print("=" * 78)
        call_full = f.op_callers("src/base.py:shared", limit=50, full=True)
        c_items = call_full["result"]["items"]
        c_count = call_full["result"]["count"]
        check(len(c_items) == 9 and c_count == 9, "фикстура: у shared 9 вызовов", str(len(c_items)))
        old = patched("callers", limit=250)
        try:
            ct = f.op_callers("src/base.py:shared", limit=50)
            ctb = ct.get("budget") or {}
            ck = ctb.get("kept")
            check(ctb.get("truncated") is True and 1 <= ck < len(c_items),
                  "callers: items сокращены потолком", f"kept={ck}")
            check(ct["result"]["items"] == c_items[:ck],
                  "callers: items — префикс полного списка")
            check(ct["result"]["count"] == c_count,
                  "callers: count остаётся полным числом найденного", str(ct["result"]["count"]))
            check(ctb.get("omitted") == len(c_items) - ck and ctb.get("omitted_unit") == "items",
                  "callers: omitted и единица названы", str(ctb.get("omitted")))
            cfull = f.op_callers("src/base.py:shared", limit=50, full=True)
            check(cfull["result"]["items"] == c_items and cfull["budget"]["truncated"] is False,
                  "callers full=true: ответ целиком")
        finally:
            restore("callers", old)

        lr_full = f.op_live_read("src/m0.py", start=1, end=20, full=True)
        l_lines = lr_full["result"]["text"].splitlines()
        old = patched("live_read", limit=40)
        try:
            lt = f.op_live_read("src/m0.py", start=1, end=20)
            ltb = lt.get("budget") or {}
            lk = ltb.get("kept")
            check(ltb.get("truncated") is True and 1 <= lk < len(l_lines),
                  "live_read: текст сокращён по строкам", f"kept={lk} из {len(l_lines)}")
            check(lt["result"]["text"].splitlines() == l_lines[:lk],
                  "live_read: текст — префикс строк с начала")
            check(lt["result"]["requested"] == lr_full["result"]["requested"],
                  "live_read: requested не подменён")
            check(ltb.get("omitted") == len(l_lines) - lk
                  and ltb.get("omitted_unit") == "lines",
                  "live_read: omitted — число строк с конца", str(ltb.get("omitted")))
        finally:
            restore("live_read", old)

        print("\n" + "=" * 78)
        print("6. ОДИН ЭЛЕМЕНТ БОЛЬШЕ ПОТОЛКА: ПОКАЗАН ЦЕЛИКОМ, ПРИЧИНА НАЗВАНА")
        print("=" * 78)
        old = patched("code", limit=30)
        try:
            one = f.op_code("alpha_0")
            ob = one.get("budget") or {}
            check(ob.get("truncated") is True and ob.get("kept") == 1 and ob.get("omitted") == 0,
                  "code: единственный элемент — целиком (kept=1, omitted=0)", str(ob)[:140])
            check(int(ob.get("used")) > 30 and "больше потолка" in str(ob.get("reason")),
                  "code: used > потолка назван, причина — «больше потолка»",
                  str(ob.get("reason"))[:110])
            check(len(one["result"]) == 1 and one["result"] == f.op_code("alpha_0", full=True)["result"],
                  "code: сам элемент не порезан")
        finally:
            restore("code", old)

        print("\n" + "=" * 78)
        print("7. ANSWER_MODE НЕ РЕЖЕТСЯ; FOUND=FALSE — BUDGET С USED=0")
        print("=" * 78)
        env_ans = {"found": True, "result": {"answer": "x" * 200, "sources": [], "sources_total": 0},
                   "answer_mode": True, "extra": {}}
        out = budget_mod.apply("search", env_ans, full=False)
        ab = out.get("budget") or {}
        check(ab.get("truncated") is False and "answer_mode" in str(ab.get("reason")),
              "answer_mode: ответ модели не сокращается, причина названа", str(ab.get("reason"))[:80])
        check(out["result"].get("answer") == "x" * 200, "answer_mode: текст не тронут")

        nf = f.op_code("zzz_no_such_symbol_zzz")
        nb = nf.get("budget") or {}
        check(nf.get("found") is False and nb.get("used") == 0 and nb.get("truncated") is False,
              "found=false: budget есть, used=0, truncated=false", str(nb)[:120])
        lrnf = f.op_live_read("no/such/file.py")
        lnb = lrnf.get("budget") or {}
        check(lrnf.get("found") is False and lnb.get("used") == 0,
              "live_read: отказ — budget с used=0", str(lnb)[:100])

        print("\n" + "=" * 78)
        print("8. ДЕГРАДАЦИЯ: ОШИБКА СЧЁТА НЕ ОТНИМАЕТ ОТВЕТ; БЕЗ TIKTOKEN — СПОСОБ НАЗВАН")
        print("=" * 78)
        real_count = measure_mod.count_tokens
        measure_mod.count_tokens = lambda text: (_ for _ in ()).throw(RuntimeError("сломан счёт"))
        try:
            broken = f.op_search("alpha", limit=5)
            check(broken.get("found") is True and isinstance(broken.get("result"), list)
                  and len(broken["result"]) > 0,
                  "ошибка счёта токенов: ответ возвращён целиком (не падение)")
            check(any("бюджет ответа не посчитан" in str(x)
                      for x in (broken.get("limits") or [])),
                  "ошибка счёта названа в limits", str(broken.get("limits"))[-120:])
        finally:
            measure_mod.count_tokens = real_count

        orig_encoder = measure_mod._encoder
        saved_enc, saved_tried = measure_mod._ENC, measure_mod._ENC_TRIED
        measure_mod._encoder = lambda: None  # type: ignore[assignment]
        measure_mod._ENC, measure_mod._ENC_TRIED = None, False
        try:
            ap = f.op_symbol("shared")
            ab2 = ap.get("budget") or {}
            check(str(ab2.get("method")) == "approx:chars/4",
                  "без tiktoken: способ назван approx:chars/4", str(ab2.get("method")))
        finally:
            measure_mod._encoder = orig_encoder  # type: ignore[assignment]
            measure_mod._ENC, measure_mod._ENC_TRIED = saved_enc, saved_tried

        print("\n" + "=" * 78)
        print("9. MCP: СХЕМЫ ПЯТИ ИНСТРУМЕНТОВ ОБЪЯВЛЯЮТ full, ОБРАБОТЧИКИ ПЕРЕДАЮТ")
        print("=" * 78)
        from ragraf import mcp_server  # noqa: E402

        tools = {t["name"]: t for t in mcp_server.TOOLS}
        for tname in ("ragraf_search", "ragraf_symbol", "ragraf_callers",
                      "ragraf_code", "ragraf_live_read"):
            props = (tools.get(tname) or {}).get("inputSchema", {}).get("properties", {})
            check("full" in props and props["full"].get("default") is False,
                  f"{tname}: схема объявляет full (default false)")
        src_mcp = (REPO / "src" / "ragraf" / "mcp_server.py").read_text(encoding="utf-8")
        check(src_mcp.count("full=bool(a.get(\"full\"))") >= 5,
              "обработчики пяти инструментов передают full",
              str(src_mcp.count("full=bool(a.get(\"full\"))")))

        print("\n" + "=" * 78)
        print("10. CLI: --FULL РАЗОБРАН И СНИМАЕТ ПОТОЛОК")
        print("=" * 78)
        env = dict(os.environ)
        proc = subprocess.run(
            [sys.executable, str(TOOL), "-p", str(cfg_path), "--json",
             "query", "search", "alpha", "--limit", "5", "--with-text", "--full"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=str(REPO), env=env)
        check(proc.returncode == 0, "CLI search --full: код 0", (proc.stderr or "")[-160:])
        try:
            body = json.loads(proc.stdout)
        except Exception:  # noqa: BLE001
            body = {}
        cb2 = body.get("budget") or {}
        check("full" in str(cb2.get("reason")),
              "CLI search --full: флаг дошёл до бюджета (reason называет full)",
              str(cb2.get("reason"))[:100])
        proc2 = subprocess.run(
            [sys.executable, str(TOOL), "-p", str(cfg_path), "--json",
             "query", "search", "alpha", "--limit", "5"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=str(REPO), env=env)
        try:
            body2 = json.loads(proc2.stdout)
        except Exception:  # noqa: BLE001
            body2 = {}
        check((body2.get("budget") or {}).get("truncated") is False
              and (body2.get("budget") or {}).get("reason") == "",
              "CLI search без --full: budget в норме, reason пуст",
              str(body2.get("budget"))[:120])

        print("\n" + "=" * 78)
        print("11. НАБОР ЗАМЕРА: 10 ВОПРОСОВ И ПОЛЯ")
        print("=" * 78)
        data = json.loads((REPO / "tools" / "data" / "answer_budget_ragraf.json")
                          .read_text(encoding="utf-8"))
        items = data.get("items") or []
        check(len(items) == 10, "набор замера: 10 вопросов", str(len(items)))
        check(all(all(k in it for k in ("id", "query", "symbol", "path")) for it in items),
              "у каждого вопроса есть id/query/symbol/path")
        check(all((REPO / it["path"]).is_file() for it in items),
              "пути набора указывают на файлы корпуса")
    finally:
        pass

    print(f"\nитог: пройдено {PASS}, провалено {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
