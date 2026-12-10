# -*- coding: utf-8 -*-
"""Документы этапа 3: две операции чтения, гейт изданий, числа поверхности.

Числа поверхности меняются (62 → 64 операции, 69 → 71 инструмент MCP), поэтому
правятся ВСЕ места, где заявлено действующее число: английский README и пять
переводов, AGENTS.md, docs/AGENTS-context.md. Исторические замеры («на 23.10.2026
tools 69») не трогаются: это записи о прошлом состоянии, а не действующие числа.

Каждая замена — по точной строке с проверкой «ровно одно вхождение».
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_DOCS_ROOT") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "docs3"
CHECK_ONLY = "--check" in sys.argv

#: (файл, было, стало) — по одной точной подстроке на замену.
REPLACEMENTS: list[tuple[str, str, str]] = [
    # --- английский README: обложка, список операций, набор инструментов, итог ---
    ("README.md", "LLM agents: 69 MCP tools", "LLM agents: 71 MCP tools"),
    ("README.md", "**62 operations** over a repository",
     "**64 operations** over a repository"),
    ("README.md", "exposed as **69 MCP tools**", "exposed as **71 MCP tools**"),
    ("README.md", "**62 operations** on the facade, **69 MCP tools**",
     "**64 operations** on the facade, **71 MCP tools**"),
    # --- русский перевод ---
    ("community/README.ru.md", "агентов: 69 инструмент MCP", "агентов: 71 инструмент MCP"),
    ("community/README.ru.md", "**62 операция** над репозиторием",
     "**64 операции** над репозиторием"),
    ("community/README.ru.md", "доступны как **69 инструмент MCP**",
     "доступны как **71 инструмент MCP**"),
    ("community/README.ru.md", "**62 операция** фасада, **69 инструмент MCP**",
     "**64 операции** фасада, **71 инструмент MCP**"),
    # --- немецкий ---
    ("community/README.de.md", "LLM-Agenten: 69 MCP-Werkzeuge",
     "LLM-Agenten: 71 MCP-Werkzeuge"),
    ("community/README.de.md", "**62 Operationen** auf dem Repository",
     "**64 Operationen** auf dem Repository"),
    ("community/README.de.md", "als **69 MCP-Werkzeuge**", "als **71 MCP-Werkzeuge**"),
    ("community/README.de.md", "**62 Operationen** der Fassade, **69 MCP-Werkzeuge**",
     "**64 Operationen** der Fassade, **71 MCP-Werkzeuge**"),
    # --- хинди ---
    ("community/README.hi.md", "ज्ञानकोश: 69 MCP टूल", "ज्ञानकोश: 71 MCP टूल"),
    ("community/README.hi.md", "**62 ऑपरेशन** — तय सेट",
     "**64 ऑपरेशन** — तय सेट"),
    ("community/README.hi.md", "**69 MCP टूल** (`ragraf_*`)", "**71 MCP टूल** (`ragraf_*`)"),
    ("community/README.hi.md", "फ़साड पर **62 ऑपरेशन**, **69 MCP टूल**",
     "फ़साड पर **64 ऑपरेशन**, **71 MCP टूल**"),
    # --- китайский ---
    ("community/README.zh.md", "知识库：69 个 MCP 工具", "知识库：71 个 MCP 工具"),
    ("community/README.zh.md", "**62 个操作**作用于代码仓库", "**64 个操作**作用于代码仓库"),
    ("community/README.zh.md", "以 **69 个 MCP 工具**", "以 **71 个 MCP 工具**"),
    ("community/README.zh.md", "外观上的 **62 个操作**、**69 个 MCP 工具**",
     "外观上的 **64 个操作**、**71 个 MCP 工具**"),
    # --- испанский ---
    ("community/README.es.md", "agentes LLM: 69 herramientas MCP",
     "agentes LLM: 71 herramientas MCP"),
    ("community/README.es.md", "**62 operaciones** sobre un repositorio",
     "**64 operaciones** sobre un repositorio"),
    ("community/README.es.md", "como **69 herramientas MCP**",
     "como **71 herramientas MCP**"),
    ("community/README.es.md", "**62 operaciones** en la fachada, **69 herramientas MCP**",
     "**64 operaciones** en la fachada, **71 herramientas MCP**"),
    # --- правила проекта и контекст ---
    ("AGENTS.md", "`src/ragraf/facade.py`, 62 операции `op_*`",
     "`src/ragraf/facade.py`, 64 операции `op_*`"),
    ("AGENTS.md", "`src/ragraf/mcp_server.py`, 69 инструментов с префиксом `ragraf_`",
     "`src/ragraf/mcp_server.py`, 71 инструмент с префиксом `ragraf_`"),
    ("docs/AGENTS-context.md", "**62 операция фасада, 69 инструментов MCP**",
     "**64 операции фасада, 71 инструмент MCP**"),
    ("docs/AGENTS-context.md", "**Что измерено.** Все 62 операция фасада",
     "**Что измерено.** Все 64 операции фасада"),

    ("docs/AGENTS-context.md", "`query` (62 операции)", "`query` (64 операции)"),
    ("docs/AGENTS-context.md", "Действующие — 69 инструментов MCP",
     "Действующие — 71 инструмент MCP"),
    ("docs/AGENTS-context.md", "и 62 операций фасада",
     "и 64 операции фасада"),
]

CONTEXT_SECTION = '''
## Документный граф: две операции чтения и гейт изданий (этап 3, 01.11.2026)

**Что появилось.** `src/ragraf/docgraph_ops.py` — две операции чтения над слоем:
`entity_neighbors` (соседи сущности, `depth` 1..3, вид `entity`/`theme`) и
`doc_relations` (пары документов через общие сущности). Возможность объявлена
одной записью `doc-graph` (издание Pro) в `src/ragraf/edition_baseline.json`;
проверку делает общая обёртка фасада `_wrap_edition`, поэтому новая операция не
может «забыть» про издание.

**Правило, которое держит всё остальное: факт без адреса не выдаётся.** У соседа —
адрес связи (`path:start_line[-end_line]`, плюс `chunk_id` и смещения), у пары
документов — адреса упоминания связующей сущности с ОБЕИХ сторон (`side=from|to`).
Запись без адреса не «показывается без адреса» и не «показывается с адресом
родителя»: она отбрасывается, а число попадает в `rejected_no_citation`. Молчаливая
потеря запрещена так же, как выдумка.

**Гейт закрывает и запись.** Проход извлечения (этап 2) запускается не операцией
фасада, поэтому общая обёртка его не покрывает: добавлен `edition.feature_denial()`,
и обе точки запуска — `docgraph build` и `index --doc-graph` — отказывают под
Community кодом `edition_refused`. Половина гейта (чтение закрыто, запись открыта)
была бы дырой.

**Состояния слоя названы раздельно.** «Индекса нет», «таблиц слоя нет» и «таблицы
есть, строк ноль» дают разные ответы: третий — `found=false` с причиной и без
`error`, потому что это нормальный ответ, а не поломка. Отличать важно: первый и
второй требуют прохода, третий — проверки настройки LLM.

**Пределы отклоняются, а не обрезаются.** `depth` вне 1..3, `limit` вне 1..200,
`kind` вне `entity`/`theme` — ошибка вызова (CLI: код 2, «неверный параметр»).
Обрезка `limit=500 → 200` выглядела бы как выполненный запрос.

**Свойство.** `tests/test_docgraph_ops.py`: 63 проверки, группа `core`, песочница в
`%TEMP%`, поддельный транспорт вместо сети. Подсадки (по одной, каждая возвращена):
снятая проверка адреса — 1 провал; молчаливая обрезка пределов — 7; возможность
`doc-graph`, переведённая в community — 8; переименованная запись в `_TOOL_META` — 1;
разрешённый проход при закрытой возможности — 1; пропущенная проверка пустого слоя — 3.

**Границы.** Темы и сводки (этап 5): под `kind=theme` ответ честно говорит, что слой
тем не собран. Dual-level поиск (этап 4). Операций записи в слой этап не добавляет.
'''

NEW_DOC = '''# Документный граф: операции чтения и гейт изданий (этап 3)

Дата: 1 ноября 2026 г. Область: RAGRAF (`C:/AutoClaw/RAGRAF`), этап 3 плана
`docs/00_plan/PLAN-AGENT-INTEGRATIONS.md` (§3.6, §3.7, §3.8, §3.9).

## 1. Что входит в этап

Две операции чтения над слоем документного графа — `entity_neighbors` и
`doc_relations` — во всех поверхностях: фасад, CLI (`query`), MCP (`TOOLS`,
`_TOOL_META`, `_handlers`). Плюс гейт изданий: возможность `doc-graph` (издание Pro)
закрывает и чтение, и проход извлечения.

Не входит: темы и сводки (`themes`, `global_overview` — этап 5), dual-level поиск
(этап 4), операции записи в слой.

## 2. Ответы: адрес у каждого факта

| Операция | Вход | Что в ответе |
|---|---|---|
| `entity_neighbors` | `entity` (имя или `entity_id`), `depth` 1..3, `kind` (`entity`/`theme`), `limit` 1..200 | `entity`, `neighbors[]`: `entity_id`, `name`, `kind`, `relation`, `direction`, `weight`, `step`, `via`, `citations[]`, `entity_citations[]`; `rejected_no_citation`, `truncated` |
| `doc_relations` | `doc` (путь) либо `entity` (имя или id), `limit` 1..200 | `pairs[]`: `from`, `to`, `shared`, `via_entities[]` (с именами), `citations[]` со `side=from|to`; `rejected_no_citation`, `truncated` |

Адрес — `path:start_line-end_line` в поле `locator`, плюс `chunk_id` и смещения
символов. Он разрешается обратно: `doc_get` принимает ту же форму.

**Почему адрес обязателен и с обеих сторон.** Связь «документ A ↔ документ B»
выдаётся, только когда связующая сущность упомянута В ОБОИХ документах. Адрес с
одной стороны и утверждение с другой — это ровно тот дефект, ради которого слой
заведён, только наоборот. Факт, у которого адреса нет, отбрасывается и считается в
`rejected_no_citation` (проверяется подсадкой в испорченный слой).

## 3. Гейт изданий

Возможность `doc-graph` объявлена в `src/ragraf/edition_baseline.json` (издание
`pro`, статус `shipped`, операции `entity_neighbors` и `doc_relations`).

| Уровень | Что даёт |
|---|---|
| Community | документный слой и `doc_*` как раньше; обе операции отвечают `EditionRefusal` с названием издания |
| Pro/Enterprise | `doc-graph`: проход извлечения, обе операции чтения |

Чтение закрывает общая обёртка фасада `_wrap_edition`. Проход закрыт отдельно —
`edition.feature_denial("doc-graph")` — в двух точках запуска: `docgraph build`
(код `edition_refused`) и `index --doc-graph` (стадия `docgraph` с причиной).
Половина гейта была бы дырой: слой строился бы под Community, а читать его было бы
нельзя.

## 4. Состояния слоя

| Состояние | Ответ |
|---|---|
| индекса нет | `found=false`, `error` про отсутствие ревизии |
| таблиц слоя нет | `found=false`, `error` «выполните `docgraph build` или `index --doc-graph`» |
| таблицы есть, строк ноль | `found=false`, `error` с причиной «слой создан, но фактов нет», раздел `layer` с числами |
| факты есть, связей у запрошенной сущности нет | `found=false`, причина в `result.reason` и в `limits` — без `error` |

Разница между третьим и четвёртым — не педантизм: третье требует прохода (или
настройки LLM), четвёртое — нормальный ответ на честный вопрос.

## 5. Пределы

`depth` 1..3, `limit` 1..200, `kind` ∈ {`entity`, `theme`}. Значение вне диапазона —
ошибка вызова: CLI отвечает кодом 2 и текстом «неверный параметр», MCP — ошибкой
инструмента. Обрезка молча запрещена: `limit=500 → 200` выглядел бы полным ответом.

В ответе есть раздел `limits_declared` — объявленные пределы видны клиенту.

## 6. Команды

```
python tools/ragraf.py -p config/ragraf.yaml query entity_neighbors --name RAGRAF --depth 2
python tools/ragraf.py -p config/ragraf.yaml query doc_relations --doc docs/AGENTS-context.md
python tools/ragraf.py -p config/ragraf.yaml query doc_relations --name RAGRAF --limit 20
```

## 7. Проверка

`tests/test_docgraph_ops.py` — 63 проверки, группа `core`, песочница в `%TEMP%`,
поддельный транспорт вместо сети.

| Подсадка | Провалов |
|---|---|
| снятая проверка адреса (факт выдаётся без адреса) | 1 |
| молчаливая обрезка `depth`/`limit` | 7 |
| возможность `doc-graph` переведена в community | 8 |
| переименованная запись в `_TOOL_META` | 1 |
| проход разрешён при закрытой возможности | 1 |
| пропущена проверка пустого слоя | 3 |

## 8. Числа и поверхности

Операций фасада — 64 (было 62), инструментов MCP — 71 (было 69), подкоманд CLI —
24 (не менялись: операции идут через `query`), возможностей изданий — 16 (было 15).
Числа записаны после переиндексации: `ragraf check` → `tools/registry_line.py --write`
→ чекер.

## 9. Границы этапа

* Темы и сводки — этап 5; под `kind=theme` ответ говорит, что слой тем не собран.
* Dual-level поиск — этап 4.
* Записи в слой этап не добавляет: только чтение.
* Ответ остаётся структурой с адресами; готовый текст пишет клиент.
'''

PLAN_SECTION = '''
## 20. Этап 3 — операции чтения документного графа и гейт изданий (01.11.2026)

**Что сделано.** `src/ragraf/docgraph_ops.py`: `entity_neighbors` (обход в ширину до
трёх шагов, направление и промежуточное звено у каждого соседа) и `doc_relations`
(пары документов через общие сущности). В фасаде — два `op_*`, в CLI — две ветви
`query`, в MCP — два инструмента с описаниями и обработчиками. Возможность
`doc-graph` (Pro) объявлена в базовой линии изданий; чтение закрыто общей обёрткой
фасада, проход — новой `edition.feature_denial()` в обеих точках запуска.

**Чем проверено.** `tests/test_docgraph_ops.py` — 63 проверки: адрес у каждого факта
и адреса с обеих сторон, `rejected_no_citation` на испорченном слое, отказ изданий
под Community и исполнение под разрешённой возможностью, пределы с кодом вызова,
совпадение `TOOLS`/`_TOOL_META`/`_handlers`, закрытый проход. Подсадки: 1, 7, 8, 1,
1 и 3 провала.

**Что осталось за границей.** Темы и сводки (этап 5), dual-level поиск (этап 4),
операции записи в слой, интеграции части A (этап 6).
'''


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def backup(path: Path) -> None:
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / path.name)


def main() -> int:
    changed = 0
    print("числа поверхности:")
    for relative, old, new in REPLACEMENTS:
        path = LIVE / relative
        text = read(path)
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"{relative}: «{old[:60]}» встречается {count} раз(а)")
        if CHECK_ONLY:
            print(f"  якорь один: {relative}: {old[:50]}")
            continue
        backup(path)
        write(path, text.replace(old, new, 1))
        changed += 1
        print(f"  {relative}: {old[:44]} → {new[:44]}")

    if CHECK_ONLY:
        return 0

    print("статус плана:")
    plan = LIVE / "docs/00_plan/PLAN-AGENT-INTEGRATIONS.md"
    text = read(plan)
    old = ("**этапы 1 и 2 выполнены 01.11.2026** "
           "(фундамент LLM-слоя — `docs/03_implementation/DOCGRAPH-FOUNDATION.md`, "
           "извлечение фактов — `docs/03_implementation/DOCGRAPH-EXTRACT.md`); "
           "этапы 3–7 не начаты.")
    new = ("**этапы 1–3 выполнены 01.11.2026** "
           "(фундамент — `docs/03_implementation/DOCGRAPH-FOUNDATION.md`, извлечение — "
           "`docs/03_implementation/DOCGRAPH-EXTRACT.md`, операции чтения — "
           "`docs/03_implementation/DOCGRAPH-OPS.md`); этапы 4–7 не начаты.")
    if text.count(old) != 1:
        raise SystemExit(f"статус плана: вхождений {text.count(old)}")
    backup(plan)
    text = text.replace(old, new, 1)
    row_old = ("| **3** | `entity_neighbors` + `doc_relations` (две операции, полная "
               "поверхность) | ответы с адресами, гейт изданий работает, числа обновлены "
               "| 1 сесс")
    row_new = ("| **3** | `entity_neighbors` + `doc_relations` (две операции, полная "
               "поверхность) | **ВЫПОЛНЕН 01.11.2026**: ответы с адресами, гейт изданий "
               "работает, числа обновлены | 1 сесс")
    if text.count(row_old) != 1:
        raise SystemExit(f"строка дорожной карты 3: вхождений {text.count(row_old)}")
    text = text.replace(row_old, row_new, 1)
    write(plan, text)
    print("  PLAN-AGENT-INTEGRATIONS.md: статус и строка 3")

    print("разделы и документ:")
    path = LIVE / "docs/AGENTS-context.md"
    backup(path)
    write(path, read(path).rstrip("\n") + "\n" + CONTEXT_SECTION)
    print("  AGENTS-context.md: раздел этапа 3")
    path = LIVE / "docs/00_plan/PLAN.md"
    backup(path)
    write(path, read(path).rstrip("\n") + "\n" + PLAN_SECTION)
    print("  PLAN.md: раздел 20")
    target = LIVE / "docs/03_implementation/DOCGRAPH-OPS.md"
    if target.exists():
        raise SystemExit("документ DOCGRAPH-OPS.md уже есть — переписывать не буду")
    target.write_text(NEW_DOC, encoding="utf-8", newline="\n")
    print(f"  новый документ: {target.name} ({len(NEW_DOC)} символов)")

    print(f"\nзамен: {changed}; резервные копии — {BACKUP}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
