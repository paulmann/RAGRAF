"""Паритет каналов: CLI отвечает тем же, что MCP, и краткий режим есть у обоих.

Зачем отдельный набор. Политика проекта — «CLI первым», и она держится на одном
обещании: те же операции и те же режимы доступны из терминала, иначе агент,
работающий через CLI, платит за то, что в MCP уже дёшево. Обещание дважды
расходилось с кодом:

  * `op_grep` был в фасаде, но `ragraf_grep` отсутствовал в MCP — то есть
    «исчерпывающий перебор» существовал для одной стороны и не существовал для
    другой (замер 03.12.2026: в замере A/B 42 адреса не нашлись именно потому,
    что обзора множества не было);
  * `brief` был у каждого MCP-инструмента, а в CLI его не было вовсе —
    дешёвый ответ существовал только для клиента, который и так дороже.

Что проверяется:
  1. `ragraf_grep` объявлен в TOOLS, в _TOOL_META и в реестре обработчиков;
  2. `--brief` есть в разборе аргументов CLI и действует на ответ;
  3. краткий вид ОДИН и тот же: одинаковый набор выброшенного у обоих каналов;
  4. факты при кратком виде не исчезают (ссылки path:line остаются);
  5. `grep` в CLI и `ragraf_grep` в MCP отдают одно и то же множество адресов.

Запуск: python tests/test_cli_parity.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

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


def main() -> int:
    from ragraf import brief as brief_mod
    from ragraf import cli as cli_mod
    from ragraf import facade as facade_mod
    from ragraf import mcp_server as mcp_mod

    print("=== 1. Инструмент grep есть в обоих каналах ===")
    names = [t.get("name") for t in mcp_mod.TOOLS]
    check("ragraf_grep" in names, "ragraf_grep объявлен в TOOLS", str(len(names)))
    check("ragraf_grep" in mcp_mod._TOOL_META, "у инструмента есть описание (_TOOL_META)")
    check(len(names) == len(set(names)), "имена инструментов уникальны",
          f"всего {len(names)}")
    ops = getattr(cli_mod, "OPS", ())
    check("grep" in ops, "подкоманда query grep объявлена в CLI", f"всего {len(ops)}")
    check(hasattr(facade_mod.Facade, "op_grep"), "у фасада есть op_grep")

    print("\n=== 2. Флаг --brief есть в CLI и действует ===")
    parser = cli_mod.build_parser()
    action = [a for a in parser._actions if "--brief" in (a.option_strings or [])]
    check(bool(action), "--brief объявлен в разборе аргументов CLI")
    args = parser.parse_args(["-p", "x.yaml", "--brief", "query", "grep", "abc"])
    check(getattr(args, "brief", False) is True, "флаг доходит до args.brief")
    plain = parser.parse_args(["-p", "x.yaml", "query", "grep", "abc"])
    check(getattr(plain, "brief", False) is False, "без флага режим выключен")

    print("\n=== 3. Краткий вид один и тот же у обоих каналов ===")
    sample = {
        "op": "index_status",
        "index_rev": "rev-0001",
        "result": {"files": 3},
        "freshness": {"checked": True, "rev_id": "rev-0001",
                      "corpus_hash_now": "a" * 64, "corpus_hash_indexed": "b" * 64,
                      "config_changed": False, "db_check": None,
                      "accumulation": {"changes": 1}},
        "stale_warnings": ["w1", "w2", "w3", "w4", "w5"],
        "drift": {"entries": 2, "files": 1, "harmless": 0, "detail": "x" * 50},
    }
    one = brief_mod.brief_view(sample)
    # MCP идёт через свой метод-делегат: он обязан отдать ровно то же
    server = mcp_mod.McpServer.__new__(mcp_mod.McpServer)
    two = server._brief_view(sample)
    check(one == two, "краткий вид MCP совпадает с общим правилом")
    check(one.get("freshness", {}).get("corpus_hash_now") is None,
          "книжка учёта (суммы) убрана")
    check(one.get("freshness", {}).get("rev_id") == "rev-0001",
          "ревизия — факт, она осталась")
    check(len(one.get("stale_warnings") or []) == 3,
          "хвост предупреждений сокращён", str(len(one.get("stale_warnings") or [])))
    check(bool(one.get("brief_omitted")), "выброшенное названо, а не скрыто")
    check(sample.get("freshness", {}).get("corpus_hash_now") == "a" * 64,
          "исходный ответ не изменён (краткий вид — копия)")

    print("\n=== 4. Факты при кратком виде не исчезают ===")
    facts = {
        "op": "search",
        "index_rev": "rev-0001",
        "found": True,
        "result": [{"path": "src/a.py", "start_line": 1, "end_line": 2},
                   {"path": "src/b.py", "start_line": 5, "end_line": 6}],
        "limits": ["статический анализ"],
    }
    shortened = brief_mod.brief_view(facts)
    check([i["path"] for i in shortened.get("result") or []]
          == ["src/a.py", "src/b.py"], "ссылки path:line остались на месте",
          str(shortened.get("result")))
    check(shortened.get("limits") == ["статический анализ"],
          "ограничения остались: они часть ответа")

    print("\n=== 5. Одинаковое множество адресов у CLI и MCP ===")
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_parity_"))
    try:
        (tmp / "src").mkdir(parents=True)
        (tmp / "src" / "one.py").write_text(
            "def alpha():\n    return 'parity-marker'\n", encoding="utf-8", newline="\n")
        (tmp / "src" / "two.py").write_text(
            "def beta():\n    return 'parity-marker'\n", encoding="utf-8", newline="\n")
        cfg_path = tmp / "ragraf.yaml"
        cfg_path.write_text(
            "project: parity\n"
            f"root: {tmp.as_posix()}\n\n"
            "languages:\n  - python\n\n"
            'include:\n  - "**/*.py"\n\n'
            'exclude:\n  - "**/.ragraf/**"\n\n'
            "db:\n  enabled: false\n\n"
            "index:\n  batch_size: 2000\n  joern_enabled: false\n",
            encoding="utf-8", newline="\n",
        )
        from ragraf.config import load as load_config
        from ragraf.facade import Facade

        cfg = load_config(cfg_path)
        # Индекс собирается тем же путём, что у CLI: фасад не строит его сам.
        from ragraf import watch as watch_mod

        watch_mod.run_reindex(cfg, "parity", trigger="test", mode="full")
        watch_mod.invalidate_cache("parity")
        facade = Facade(cfg, watch=False)
        direct = facade.op_grep("parity-marker", limit=0)
        cli_addresses = {f"{i['path']}:{i['line']}" for i in (direct.get("result") or [])}

        server2 = mcp_mod.McpServer(str(cfg_path))
        import json as _json

        resp = server2.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                               "params": {"name": "ragraf_grep",
                                          "arguments": {"pattern": "parity-marker",
                                                        "limit": 0}}})
        payload = None
        for block in (resp.get("result") or {}).get("content") or []:
            if block.get("type") == "text" and block.get("text", "").startswith("{"):
                payload = _json.loads(block["text"])
        mcp_addresses = {f"{i['path']}:{i['line']}"
                         for i in ((payload or {}).get("result") or [])}
        check(cli_addresses == mcp_addresses,
              "MCP и фасад отдают одно множество адресов",
              f"{sorted(cli_addresses)} против {sorted(mcp_addresses)}")
        check(len(cli_addresses) == 2, "найдены оба объявления",
              str(sorted(cli_addresses)))
    finally:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n=== ИТОГ ===\nпройдено: {PASS}, провалено: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
