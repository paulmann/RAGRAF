#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка прав MCP в одной точке + передача уровней из HTTP-транспорта.

Что меняется:

1. `src/ragraf/mcp_server.py`
   * `McpServer.__init__` принимает `access_scopes`;
   * `_call_tool` ДО вызова обработчика спрашивает `access.scope_allows` и
     отказывает без нужного уровня — с причиной в тексте ответа;
2. `tools/ragraf-mcp-http.py` передаёт `principal.scopes` в сервер и пишет
   отказ в журнал доступа (у него уже есть `_audit`).

Ничего другого не трогается: stdio-сервер локального клиента уровней не
объявляет и работает как владелец — это записано в причине отказа, а не
замалчивается.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

SERVER_ANCHOR = '''    def __init__(self, config_path: str | None, agent: str = "unknown",
                 agent_kind: str = "unknown",
                 access_label: str = "",
                 corpus_source: str = "",
                 watch: bool = True) -> None:'''

SERVER_NEW = '''    def __init__(self, config_path: str | None, agent: str = "unknown",
                 agent_kind: str = "unknown",
                 access_label: str = "",
                 corpus_source: str = "",
                 watch: bool = True,
                 access_scopes: list[str] | None = None) -> None:'''

SERVER_FIELD_ANCHOR = '''        self.access_label = (access_label or "").strip()'''

SERVER_FIELD_NEW = '''        self.access_label = (access_label or "").strip()
        # Уровни выданного доступа (этап 14). `None` — уровень не объявлен:
        # так приходит локальный stdio-вызов, CLI и тесты, и для них проверка
        # прав не применяется (они и так работают от владельца). Пустой список
        # — объявлен и пуст: это отказ на любом уровне.
        self.access_scopes: list[str] | None = (
            None if access_scopes is None else [str(s) for s in access_scopes])'''

CALL_ANCHOR = '''        handler = self._handlers().get(name)
        if handler is None:'''

CALL_NEW = '''        # Права проверяются ДО обработчика и в одной точке: второй такой точки
        # быть не должно, иначе они разойдутся (замер 01.11.2026: уровень
        # доступа записывался в журнал, но нигде не проверялся, поэтому выданный
        # `read` мог вызвать `ragraf_secret_set`).
        allowed, need, why = access_mod.scope_allows(self.access_scopes, str(name or ""))
        if not allowed:
            self.log(f"отказ по правам: {name} (нужен {need}, доступ "
                     f"{self.access_label or 'без метки'})")
            refused = {
                "isError": True,
                "content": [{"type": "text",
                             "text": f"доступ не разрешает {name}: {why}",
                             "зона": "права"}],
                "structuredContent": {"tool": str(name or ""), "refused": True,
                                      "required_scope": need,
                                      "access_label": self.access_label},
            }
            return self._ok(req_id, refused)

        handler = self._handlers().get(name)
        if handler is None:'''

HTTP_ANCHOR = '''        server = McpServer(project, agent=AGENT, agent_kind=AGENT_KIND,
                           access_label=principal.label)'''

HTTP_NEW = '''        server = McpServer(project, agent=AGENT, agent_kind=AGENT_KIND,
                           access_label=principal.label,
                           # Уровни выданного доступа передаются серверу: без
                           # них проверка прав видит только МЕТКУ и отказывать
                           # не может (замер этапа 14).
                           access_scopes=list(principal.scopes))'''


def patch(path: Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        count = text.count(old)
        print(f"  {path.name}: вхождений {count} — {old.splitlines()[0][:60]!r}")
        if count != 1:
            raise SystemExit(f"якорь не найден однозначно в {path}: {count}")
        text = text.replace(old, new, 1)
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"  записано: {path} {path.stat().st_size} байт")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    root = Path(args.root)
    print("mcp_server.py:")
    patch(root / "src" / "ragraf" / "mcp_server.py", [
        (SERVER_ANCHOR, SERVER_NEW),
        (SERVER_FIELD_ANCHOR, SERVER_FIELD_NEW),
        (CALL_ANCHOR, CALL_NEW),
    ])
    print("tools/ragraf-mcp-http.py:")
    patch(root / "tools" / "ragraf-mcp-http.py", [(HTTP_ANCHOR, HTTP_NEW)])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
