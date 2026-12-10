"""Дописать разделы-указатели в два документа RAGRAF (идемпотентно)."""
from __future__ import annotations

from pathlib import Path

INTEGRATION = Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\HARNESS_INTEGRATION.md")
CONTEXT = Path(r"C:\AutoClaw\RAGRAF\docs\AGENTS-context.md")

INTEGRATION_SECTION = """
## HARNESS 44.7.0 (02.11.2026): мост хуков больше не входит в сборку

Обновление клиента до 44.7.0 (пакеты `0.2.1-rc.5`) убрало мост хуков из
`app.asar`: нет ни `@deepseek-ai/dsh-hooks-claude-code`, ни `@deepseek-ai/dsh-hook-protocol`,
который мост импортирует. Запись `hooks-shared` в профиле осталась и указывала
в пустоту, поэтому хуки не вызывались вовсе (последнее `hook/invoked` —
23.10.2026 12:31:32), а гейт молча разрешал всё.

Теперь установка ставит мост в профиль сама:

```powershell
cd C:\\AutoClaw\\RAGRAF
.\\.venv\\Scripts\\python.exe tools\\install_harness_gate.py
```

Версия моста берётся из `app.asar` (у npm `latest` — `0.0.1-rc.5`, он несовместим
с рантаймом `0.2.1-rc.5`; нужный выпуск — под тегом `next`). Команды хуков
собираются без кавычек: PowerShell не принимает строку, начинающуюся с кавычки
(`ParserError`, код 1 — на этом падал и гейт RAGRAF, и хуки xerj/bsg).

Подробности, замеры и порядок отката — `docs/03_implementation/HARNESS-44.7-BRIDGE.md`.

**Поправка к разделу выше.** Утверждение «профиль `desktop` разбирается
(`--dump-config` показывает `mcp-ragraf`)» на 44.7.0 неверно: клиент отвечает
`error: profile "desktop" is managed exclusively by the Electron application`
(замерено 02.11.2026). Для проверки профиля используйте
`tools/install_harness_gate.py --check`.
"""

CONTEXT_SECTION = """
### Поддержка HARNESS 44.7.0: мост хуков ставится из npm (02.11.2026)

Клиент 44.7.0 (пакеты `0.2.1-rc.5`) не содержит моста хуков в сборке — ни
`@deepseek-ai/dsh-hooks-claude-code`, ни его обязательного
`@deepseek-ai/dsh-hook-protocol`. Поэтому `src/ragraf/harness.py` умеет:
разбирать установку (`version` приложения + `app.asar` для версии пакетов),
показывать состояние моста в профиле, ставить его командой клиента
`dsh plugin --profile <p> add …` (с копиями и откатом), читать последнее
`hook/invoked` из стенограмм сеансов и собирать команды хуков **без кавычек**
(PowerShell не принимает строку, начинающуюся с кавычки: `ParserError`, код 1).

Три измеренные ловушки того дня: в профиле записано чужое хранилище pnpm
(`--config.store-dir` обязателен), в `cordis.patch.yml` есть тег `!!js`,
которого не понимает `yaml.safe_load`, а проверка команд стадией `session-start`
писала в состояние гейта синтетические сеансы (теперь — разбор парсером и
стадия `selftest`).

Документ: `docs/03_implementation/HARNESS-44.7-BRIDGE.md`; набор проверок —
`tests/test_harness_bridge.py` (26 проверок) в ядре `tools/check_all.py`.
"""


def append_if_missing(path: Path, marker: str, text: str) -> str:
    body = path.read_text(encoding="utf-8")
    if marker in body:
        return f"{path.name}: раздел уже есть — пропущено"
    path.write_text(body.rstrip("\n") + "\n" + text, encoding="utf-8", newline="\n")
    return f"{path.name}: добавлено {len(text)} символов"


print(append_if_missing(INTEGRATION, "## HARNESS 44.7.0 (02.11.2026)", INTEGRATION_SECTION))
print(append_if_missing(CONTEXT, "### Поддержка HARNESS 44.7.0", CONTEXT_SECTION))
