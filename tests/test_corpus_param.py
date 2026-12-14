"""Проверка выбора корпуса НА ВЫЗОВ: `corpus` / `corpora` / `context` в MCP.

Задание 11.12.2026, §3–§4 (этап 1). Свойство, которое проверяется: запрос может
назвать корпус сам, ответ обязан назвать ЕГО и его ревизию, а сессионный выбор
при этом не меняется (инварианты 1 и 2: никакого молчаливого переключения и
никакого смешения ревизий).

Приманки (без них проверка ничего не стоит):
  * символ из чужого корпуса НЕ находится, когда назван не тот корпус;
  * ответ называет ревизию ИМЕННО запрошенного корпуса;
  * после вызова с `corpus` следующая операция без аргумента отвечает по
    сессионному корпусу (выбор не «прилип»);
  * два потока с разными корпусами не видят фактов друг друга;
  * неизвестный корпус, набор из нескольких корпусов и `corpora` из двух имён
    дают отказ С ПРИЧИНОЙ, а не пустой ответ;
  * в схеме инструмента чтения аргумент объявлен, а в схеме `ensure` — нет
    (записывающая операция чужой корпус по аргументу не берёт).
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-corpus-state-"))
(_STATE / "catalog").mkdir(parents=True, exist_ok=True)
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE / "catalog")
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import ensure as ensure_mod  # noqa: E402
from ragraf.mcp_server import McpServer  # noqa: E402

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


def make_project(name: str, symbol: str) -> Path:
    root = _STATE / name
    root.mkdir(parents=True, exist_ok=True)
    (root / ".gitignore").write_text("probe\n", encoding="utf-8")
    # `ensure` отказывается видеть проект в одном файле («нужно хотя бы 3»):
    # корпус делается из трёх файлов кода, как настоящий.
    (root / f"{symbol}.py").write_text(
        f"def {symbol}(value):\n    \"\"\"Свой символ корпуса {name}.\"\"\"\n"
        f"    return value + 1\n", encoding="utf-8")
    (root / "helper.py").write_text(
        f"from {symbol} import {symbol}\n\n\ndef helper_{name}(value):\n"
        f"    return {symbol}(value) * 2\n", encoding="utf-8")
    (root / "extra.py").write_text(
        f"def extra_{name}(value):\n    return value - 1\n", encoding="utf-8")
    return root


def call(server: McpServer, tool: str, arguments: dict) -> tuple[dict, str]:
    """Вызвать инструмент и вернуть (JSON-полезная нагрузка | {}, весь текст)."""
    response = server.handle({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    })
    result = response.get("result") or {}
    texts = [c.get("text", "") for c in (result.get("content") or [])]
    payload: dict = {}
    for text in texts:
        stripped = text.strip()
        if stripped.startswith("{"):
            try:
                payload = json.loads(stripped)
            except ValueError:
                continue
    return payload, "\n".join(texts)


print("=" * 78)
print("0. ДВА ВРЕМЕННЫХ КОРПУСА")
print("=" * 78)
alpha_root = make_project("probe_alpha", "alpha_only")
beta_root = make_project("probe_beta", "beta_only")
alpha = ensure_mod.ensure(alpha_root, create=True, index=True)
beta = ensure_mod.ensure(beta_root, create=True, index=True)
# Имя разработки в реестре может быть пустым в ответе `ensure` — берётся то же
# правило, что в остальных наборах: имя каталога.
alpha_name = alpha.category or alpha_root.name
beta_name = beta.category or beta_root.name
print(f"  alpha: {alpha.status} {alpha.rev_id} ({alpha_name})")
print(f"  beta:  {beta.status} {beta.rev_id} ({beta_name})")
check(bool(alpha.rev_id) and bool(beta.rev_id), "оба корпуса проиндексированы",
      f"{alpha.status}/{beta.status}")

# Именованные наборы объявляются в конфигурации корпуса-сервера.
alpha_cfg_path = Path(alpha.config)
raw = alpha_cfg_path.read_text(encoding="utf-8")
addition = (
    "\n# Наборы корпусов для аргумента `context` (этап 1).\n"
    "contexts:\n"
    f"  solo: [{beta_name}]\n"
    f"  pair: [{alpha_name}, {beta_name}]\n"
)
if "contexts:" not in raw:
    alpha_cfg_path.write_text(raw + addition, encoding="utf-8")

server = McpServer(str(alpha.config), agent="probe")

print()
print("=" * 78)
print("1. БЕЗ АРГУМЕНТА — СЕССИОННЫЙ КОРПУС")
print("=" * 78)
payload, text = call(server, "ragraf_symbol", {"name": "alpha_only"})
block = payload.get("corpus") or {}
check(payload.get("found") is True, "символ сессионного корпуса найден", text[:160])
check(block.get("category") == alpha_name, "ответ называет сессионный корпус",
      str(block.get("category")))
check(block.get("source") == "arg", "источник выбора назван", str(block.get("source")))

print()
print("=" * 78)
print("2. corpus: ЧУЖОЙ КОРПУС — ЧУЖИЕ ФАКТЫ И СВОЯ РЕВИЗИЯ")
print("=" * 78)
payload, text = call(server, "ragraf_symbol",
                     {"name": "alpha_only", "corpus": beta_name})
block = payload.get("corpus") or {}
check(payload.get("found") is not True,
      "символ другого корпуса здесь НЕ найден (приманка)", text[:160])
check(block.get("category") == beta_name, "ответ называет ЗАПРОШЕННЫЙ корпус",
      str(block.get("category")))
check(block.get("source") == "corpus", "источник — аргумент corpus", str(block.get("source")))
check(str(payload.get("index_rev")) == str(beta.rev_id),
      "ревизия — запрошенного корпуса, а не сессионного",
      f"{payload.get('index_rev')} != {beta.rev_id}")

payload, text = call(server, "ragraf_symbol",
                     {"name": "beta_only", "corpus": beta_name})
check(payload.get("found") is True, "свой символ в своём корпусе найден", text[:160])

print()
print("=" * 78)
print("3. ПУТЬ К КОНФИГУ И corpora ИЗ ОДНОГО ИМЕНИ")
print("=" * 78)
payload, _ = call(server, "ragraf_symbol",
                  {"name": "beta_only", "corpus": str(beta.config)})
check(payload.get("found") is True, "корпус принят путём к конфигу")
check((payload.get("corpus") or {}).get("category") == beta_name,
      "имя разработки восстановлено из пути")

payload, _ = call(server, "ragraf_symbol",
                  {"name": "beta_only", "corpora": [beta_name]})
check(payload.get("found") is True, "corpora из одного имени работает")
check((payload.get("corpus") or {}).get("source") == "corpora",
      "источник — аргумент corpora", str((payload.get("corpus") or {}).get("source")))

print()
print("=" * 78)
print("4. ОТКАЗЫ С ПРИЧИНОЙ (а не пустой ответ)")
print("=" * 78)
payload, text = call(server, "ragraf_symbol",
                     {"name": "beta_only", "corpora": [alpha_name, beta_name]})
check("search_corpora" in text and "один" in text.lower(),
      "два корпуса в одном вызове — отказ с указанием операции", text[:200])

payload, text = call(server, "ragraf_symbol", {"name": "beta_only", "context": "pair"})
check("набор" in text and alpha_name in text,
      "набор из нескольких корпусов — отказ с составом", text[:200])

payload, text = call(server, "ragraf_symbol", {"name": "beta_only", "context": "nope"})
check("не объявлен" in text and "solo" in text,
      "неизвестный набор — отказ со списком объявленных", text[:200])

payload, text = call(server, "ragraf_symbol", {"name": "beta_only", "corpus": "нет-такого"})
check("не найден в реестре" in text and "ragraf_catalog" in text,
      "неизвестный корпус — отказ со списком и подсказкой", text[:200])

print()
print("=" * 78)
print("5. context: ИМЕНОВАННЫЙ НАБОР")
print("=" * 78)
payload, text = call(server, "ragraf_symbol", {"name": "beta_only", "context": "solo"})
check(payload.get("found") is True, "набор из одного корпуса отвечает фактом", text[:160])
check((payload.get("corpus") or {}).get("source") == "context",
      "источник — context", str((payload.get("corpus") or {}).get("source")))

print()
print("=" * 78)
print("6. СЕССИОННЫЙ ВЫБОР НЕ ИЗМЕНИЛСЯ")
print("=" * 78)
payload, _ = call(server, "ragraf_symbol", {"name": "alpha_only"})
check(payload.get("found") is True, "после вызова с corpus сессия отвечает своим корпусом")
check((payload.get("corpus") or {}).get("category") == alpha_name,
      "сессионный корпус прежний", str((payload.get("corpus") or {}).get("category")))

print()
print("=" * 78)
print("7. ДВА ПОТОКА — ДВА КОРПУСА ОДНОВРЕМЕННО")
print("=" * 78)
results: dict[str, tuple] = {}
errors: list[str] = []


def worker(label: str, corpus: str, symbol: str) -> None:
    try:
        results[label] = call(server, "ragraf_symbol",
                              {"name": symbol, "corpus": corpus})
    except Exception as exc:  # noqa: BLE001 — причина называется в отчёте
        errors.append(f"{label}: {type(exc).__name__}: {exc}")


thread_a = threading.Thread(target=worker, args=("a", alpha_name, "alpha_only"))
thread_b = threading.Thread(target=worker, args=("b", beta_name, "beta_only"))
thread_a.start(); thread_b.start(); thread_a.join(); thread_b.join()
check(not errors, "ни один поток не упал", "; ".join(errors))
for label, symbol in (("a", "alpha_only"), ("b", "beta_only")):
    payload = results.get(label, ({}, ""))[0]
    block = payload.get("corpus") or {}
    check(payload.get("found") is True and block.get("requested"),
          f"поток {label} получил свой корпус", str(block.get("category")))
check((results.get("a", ({}, ""))[0].get("corpus") or {}).get("category") == alpha_name
      and (results.get("b", ({}, ""))[0].get("corpus") or {}).get("category") == beta_name,
      "потоки не перепутали корпуса")

print()
print("=" * 78)
print("8. СХЕМА: АРГУМЕНТ ОБЪЯВЛЕН ТАМ, ГДЕ ОН ЕСТЬ")
print("=" * 78)
listed = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
tools = {t.get("name"): t for t in (listed.get("result") or {}).get("tools", [])}
symbol_props = ((tools.get("ragraf_symbol") or {}).get("inputSchema") or {}).get("properties") or {}
ensure_props = ((tools.get("ragraf_ensure") or {}).get("inputSchema") or {}).get("properties") or {}
check(all(key in symbol_props for key in ("corpus", "corpora", "context")),
      "операция чтения объявляет выбор корпуса", str(sorted(symbol_props)))
check(not any(key in ensure_props for key in ("corpus", "corpora", "context")),
      "записывающая операция чужой корпус по аргументу НЕ берёт",
      str(sorted(ensure_props)))

server.close()

print()
print("=" * 78)
print("9. КОМАНДНАЯ СТРОКА: --corpus, --corpora, corpora")
print("=" * 78)
import subprocess  # noqa: E402

PY = sys.executable
SCRIPT = str(REPO / "tools" / "ragraf.py")


def run_cli(*arguments: str) -> tuple[int, str, str]:
    proc = subprocess.run([PY, "-u", SCRIPT, *arguments], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=dict(os.environ))
    return proc.returncode, proc.stdout, proc.stderr


code, out, err = run_cli("corpora")
check(code == 0 and beta_name in out and "корпусов в реестре" in out,
      "`ragraf corpora` перечисляет корпуса реестра", (out or err)[:160])

code, out, err = run_cli("-p", str(alpha.config), "--json", "query", "symbol",
                         "--name", "beta_only", "--corpus", beta_name)
check(code == 0 and '"category": "' + beta_name + '"' in out,
      "`query --corpus` отвечает по запрошенному корпусу", (out or err)[:200])
check('"source": "corpus"' in out, "источник выбора назван в ответе CLI")

code, out, err = run_cli("-p", str(alpha.config), "query", "symbol",
                         "--name", "beta_only", "--corpora",
                         f"{alpha_name},{beta_name}")
check(code == 2 and "обслуживает ОДИН" in (err + out),
      "несколько корпусов в CLI — отказ с кодом 2", (out + err)[:200])
print()
print("=" * 78)
print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
print("=" * 78)
raise SystemExit(0 if FAIL == 0 else 1)

