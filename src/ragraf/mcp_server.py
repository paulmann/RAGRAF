"""MCP-сервер RAGRAF: операции фасада как инструменты агента (ФТ-22).

Протокол: JSON-RPC 2.0 поверх stdio (MCP, версия 2024-11-05).
Реализованы методы: initialize, notifications/initialized, tools/list, tools/call, ping.

Принципиальные ограничения (архитектура §7, ФТ-15):
  * наружу выставляются ТОЛЬКО фиксированные операции фасада;
  * отсутствует инструмент «выполнить запрос к графу» — языков запросов нет;
  * каждый ответ сохраняет конверт с провенансом и пометками устаревших фактов.

Запуск (пример конфигурации MCP-клиента):
    python tools/ragraf-mcp.py --project config/revoap.yaml
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import os
import sys
import threading
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import __version__
from . import access as access_mod
from . import contact as contact_mod
from .config import ConfigError, ProjectConfig
from .config import load as load_config
from .facade import Facade
from .pool import FacadePool

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "ragraf"

# Инструкции сервера: клиент обязан показать их агенту (поле `instructions`
# ответа `initialize`). Это ответ на B1: корпус определяется по рабочему
# каталогу ПРОЦЕССА сервера, а конфигурация клиента задаёт этот каталог
# (в HARNESS профиле — `cwd: RAGRAF`), поэтому сессия с другим
# рабочим каталогом получала бы факты о чужом проекте молча. Инструкция
# говорит, чем это проверить, и не заменяет серверную гарантию: сторож
# свежести работает на каждом вызове независимо от того, прочитал ли клиент
# это поле.
INSTRUCTIONS = (
    "RAGRAF — графово-векторный индекс кода проекта. "
    "1. Перед первой операцией вызовите ragraf_ensure: он сверяет контрольную "
    "сумму корпуса с проиндексированной и сам пересобирает отставший индекс. "
    "2. Если ответ ссылается на пути, которых нет в текущем проекте, вызовите "
    "ragraf_context: корпус мог быть определён по рабочему каталогу процесса "
    "сервера, а не по проекту задачи, — тогда выберите корпус через "
    "ragraf_use_project (список даёт ragraf_catalog). "
    "3. Факт без ссылки файл:строка — догадка; пустой результат — это "
    "found=false, а не ошибка. "
    "4. Перед записью в базу вызовите ragraf_write_check, перед правкой прав — "
    "ragraf_policy_trace. "
    "5. Поле stale=true означает, что код ушёл вперёд индекса: сначала "
    "ragraf_ensure, потом выводы. "
    "6. Навыки этого сервера адресуются как skill://<источник>/<имя>/SKILL.md; "
    "список даёт skills/list, запись с хэшами файлов — skills/get или "
    "ragraf_skill_entry. Перенос навыка в другой харнесс — ragraf_skill_export, "
    "раскладка у получателя — ragraf_skill_import (сначала dry_run)."
)

# Ресурсы (MCP resources): состояние и реестр читаются клиентом по требованию,
# а не занимают место в списке инструментов и не стоят вызова.
STATUS_URI = "ragraf://status"
CATALOG_URI = "ragraf://catalog"
CORPUS_MAP_URI = "ragraf://corpus/{name}/map"
CORPUS_MAP_URI_PREFIX = "ragraf://corpus/"

#: Расширение «навыки поверх MCP» (SEP-2640). Объявляется в
#: `capabilities.extensions`; без него клиент вправе не звать `skills/list`.
SKILLS_EXTENSION = "io.modelcontextprotocol/skills"

#: Схема URI навыка: последний сегмент пути = имя из frontmatter.
SKILL_URI_PREFIX = "skill://"

#: Сколько записей в одной странице `skills/list`. Запись атомарна: файлы
#: навыка не делятся между страницами.
SKILL_PAGE = 50


def force_utf8_stdio() -> None:
    """Сделать потоки UTF-8, не полагаясь на локаль процесса и окружение.

    Зачем. MCP-клиент запускает сервер как дочерний процесс и передаёт ему
    УРЕЗАННОЕ окружение: официальный SDK наследует только `APPDATA`,
    `HOMEDRIVE`, `HOMEPATH`, `LOCALAPPDATA`, `PATH`, `PROCESSOR_ARCHITECTURE`,
    `SYSTEMDRIVE`, `SYSTEMROOT`, `TEMP`, `USERNAME`, `USERPROFILE`,
    `PROGRAMFILES` — ни `PYTHONUTF8`, ни `PYTHONIOENCODING` туда не попадают
    (замерено по `@modelcontextprotocol/client/dist/stdio.mjs`). Оболочка
    AutoClaw ставит обе переменные, поэтому дефект был невидим; DeepSeek
    Harness добавляет к этому чистку `PYTHON*` — и сервер падал на ПЕРВОМ же
    ответе с русским текстом: `UnicodeEncodeError: 'charmap' codec can't
    encode characters` в `send()` на кодировке cp1252, то есть клиент видел
    не инструменты, а мёртвый процесс.

    Русский текст есть и в описаниях инструментов (`tools/list`), и в ответах
    операций, поэтому полагаться на окружение нельзя: потоки перенастраиваются
    явно. stdin тоже: аргументы запроса приходят в UTF-8, а декодированные
    в cp1252 превратились бы в мусор, и поиск вернул бы не то — без единой
    ошибки.

    Ошибка замены не глушится: если потока нет или он без `reconfigure`
    (вывод перенаправлен в объект без него), это нормальный случай.
    """
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass

def _stdin_request_lines():
    """Строки запросов из stdin без блокирующего чтения канала на Windows.

    Замер 31.12.2026 (Windows 11, Python 3.14.7, numpy 2.5.3): пока главный
    поток стоит в блокирующем `ReadFile` на stdin-канале, импорт C-расширения
    (`numpy` через `sqlite_vec`, а также `fastembed`/`onnxruntime`, `openpyxl`)
    в рабочем потоке не завершается. Первый же `tools/call` после handshake
    (даже `ragraf_index_status`) не отвечает, хотя `initialize` и `tools/list`
    отвечают: их обработчики не строят фасад. В тестах с `communicate()` stdin
    закрывается, главный поток не ждёт строку, — там дефект не виден.

    Лечение — не ждать блокирующим вызовом: на Windows канал переводится в
    неблокирующий режим (`os.set_blocking`), `os.read` при отсутствии данных
    бросает `BlockingIOError`, и главный поток опрашивает канал с паузой.
    Тогда рабочие потоки свободно импортируют всё ленивое. Прочие входы
    (консоль, файл, POSIX) читаются прежним путём через `sys.stdin`.
    """
    if os.name == "nt":
        try:
            fd = sys.stdin.fileno()
            os.set_blocking(fd, False)
        except (OSError, ValueError, AttributeError):
            fd = None
        if fd is not None:
            try:
                yield from _poll_pipe_lines(fd)
                return
            finally:
                try:
                    os.set_blocking(fd, True)
                except (OSError, ValueError):
                    pass
    for line in sys.stdin:
        yield line


def _poll_pipe_lines(fd: int):
    """Строки из неблокирующего канала: читается только готовое."""
    buffer = b""
    pause = 0.001
    while True:
        try:
            chunk = os.read(fd, 65536)
        except BlockingIOError:
            time.sleep(pause)
            pause = min(pause * 1.5, 0.02)
            continue
        except OSError:
            break
        if not chunk:
            break
        pause = 0.001
        buffer += chunk
        while b"\n" in buffer:
            raw, buffer = buffer.split(b"\n", 1)
            yield raw.decode("utf-8", errors="replace")
    if buffer:
        yield buffer.decode("utf-8", errors="replace")


# Описание инструментов: имя = имя операции фасада.
# Имя поля протокола MCP для уведомлений о ходе. Вынесено в константу,
# потому что литерал встречается в двух местах (чтение запроса и ответ), и
# дублировать его — источник расхождения. Значение — имя поля протокола,
# а не учётные данные.
PROGRESS_FIELD = "progressToken"

TOOLS: list[dict[str, Any]] = [
    # --- документный слой (этап «документы», фаза A) ---
    {
        "name": "ragraf_doc_search",
        "description": (
            "Поиск по документам с адресом: возвращает локатор (path:12, "
            "path#anchor, path:sheet=…), структуру и провенанс разбора. "
            "Отличается от ragraf_search тем, что адрес документа не строка файла."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "запрос по содержанию документа"},
                "limit": {"type": "integer", "default": 20},
                "kind": {"type": "string",
                         "description": "вид узла: section, paragraph, table, record, slide, sheet"},
                "doc": {"type": "string", "description": "ограничить документом (путь или doc_id)"},
                "with_text": {"type": "boolean", "default": True},
                "text_width": {"type": "integer", "default": 240},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_doc_asof",
        "description": (
            "Поиск по документам, действительным на дату: в каждом факте — "
            "интервал действия (valid_from/valid_to), редакция (version_id) и "
            "признак замены (superseded_by). Отличается от ragraf_doc_search "
            "тем, что отвечает по редакции на дату, а не по последней загруженной."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "запрос по содержанию документа"},
                "date": {"type": "string",
                         "description": "дата действия: ГГГГ-ММ-ДД или ДД.ММ.ГГГГ"},
                "limit": {"type": "integer", "default": 20},
                "kind": {"type": "string",
                         "description": "вид узла: section, paragraph, table, record, slide, sheet"},
                "with_text": {"type": "boolean", "default": True},
                "text_width": {"type": "integer", "default": 240},
            },
            "required": ["query", "date"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_dependents",
        "description": (
            "Что опиралось на факт: прямые и транзитивные зависимости по рёбрам "
            "деривации (до depth шагов). У каждой строки — адрес, провенанс "
            "(stated/derived), расстояние и действие: «пересчитать» или «решение человека»."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fact": {"type": "string", "description": "идентификатор факта"},
                "locator": {"type": "string", "description": "адрес факта: path:строки"},
                "depth": {"type": "integer", "default": 3},
                "include_stated": {"type": "boolean", "default": True},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_stale_cascade",
        "description": (
            "Что пересчитать после изменения входов: обход рёбер деривации "
            "от изменённых фактов до depth шагов, с адресами и расстоянием. "
            "По умолчанию только отчёт; apply ставит пометки, clear их "
            "закрывает. За пределом глубины факты считаются в outside_cap."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "changed": {"type": "string",
                            "description": "факты или адреса через запятую"},
                "depth": {"type": "integer", "default": 3},
                "apply": {"type": "boolean", "default": False},
                "clear": {"type": "boolean", "default": False},
                "limit": {"type": "integer", "default": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_entity_card",
        "description": (
            "Карточка сущности одним ответом: кто она (вид, полное имя, файл:строка, "
            "описание, сводка ветвлений/циклов), кто НАД ней (тип-владелец, базы, "
            "переопределяемые члены), кто ПОД ней (члены типа, наследники, "
            "переопределения) и кто её ИСПОЛЬЗУЕТ (вызовы, создание объектов, чтение и "
            "запись полей — с видом доступа). Каждая связь несёт provenance и "
            "confidence: доказанное не смешано с выведенным."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string",
                         "description": ("имя сущности: `Класс`, `Класс.Метод`, "
                                         "`путь:Имя` или `Пространство.Класс.Метод`")},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 20},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_entity_neighbors",
        "description": (
            "Соседи сущности по документному графу: кто связан и через какую "
            "связь. У каждого соседа — адрес цитаты (path:start_line[-end_line]), "
            "поэтому утверждение можно открыть. Вид «theme» отвечает темами, "
            "когда слой тем собран (этап 5)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entity": {"type": "string",
                           "description": "имя сущности или её entity_id"},
                "depth": {"type": "integer", "minimum": 1, "maximum": 3, "default": 1,
                          "description": "шагов обхода: 1..3; вне диапазона — отказ"},
                "kind": {"type": "string", "enum": ["entity", "theme"], "default": "entity"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
            },
            "required": ["entity"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_doc_relations",
        "description": (
            "Связи документов через общие сущности: пары «документ ↔ документ» с "
            "адресами упоминания связующей сущности с ОБЕИХ сторон. Нужен ровно "
            "один вход: doc (путь) либо entity (имя или id)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc": {"type": "string", "description": "путь документа"},
                "entity": {"type": "string", "description": "имя сущности или entity_id"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_themes",
        "description": (
            "Темы документного графа: группы сущностей, которые встречаются "
            "вместе чаще случайного. Кластеры детерминированы (тот же слой — те "
            "же theme_id), у каждого участника адрес цитаты, у темы — сводка по "
            "цитатам, если модель была доступна (иначе summary=null и причина). "
            "Издание pro (возможность doc-graph)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scope": {"type": "string",
                          "description": "ограничить область: подкаталог корпуса"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50,
                          "default": 20},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_global_overview",
        "description": (
            "Карта документного графа: документы, сущности, связи, темы, сводки "
            "и топ-темы с адресами цитат. Отвечает на «что вообще есть», а не "
            "«что найдено по запросу». Издание pro (возможность doc-graph)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 50,
                          "default": 20},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_doc_search_levels",
        "description": (
            "Dual-level поиск одним ответом: локальные факты (чанк с адресом "
            "path:line) и глобальный уровень — сущности и связи документного "
            "графа, в которые эти чанки входят. Связь уровней названа явно: у "
            "хита via_entities, у глобального факта via_chunk. Локальный "
            "уровень работает под любым изданием; глобальный требует "
            "возможности doc-graph (pro) и без неё называется неполнота."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "запрос"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200,
                          "default": 20},
                "mode": {"type": "string", "enum": ["local", "global", "both"],
                         "default": "both",
                         "description": "local — только чанки, global — только граф, both — оба уровня"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_doc_get",
        "description": (
            "Текст по адресу документа и провенанс. Сначала ищет в индексе, "
            "затем разрешает по диску тем же читателем и называет источник."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "locator": {"type": "string",
                            "description": "адрес: path:12, path:page=3, path#anchor, path:sheet=Лист!A1:B2"},
                "with_provenance": {"type": "boolean", "default": True},
            },
            "required": ["locator"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_doc_status",
        "description": (
            "Состояние документного слоя: сколько документов разобрано, "
            "сколько failed и not_indexed_by_edition с причинами, бюджеты чанков."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc": {"type": "string", "description": "документ (путь или doc_id)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_doc_ocr",
        "description": (
            "Состояние распознавания текста (OCR) и решение по файлу: включена ли "
            "возможность, есть ли локальный движок, почему нет. Изображение без OCR "
            "не превращается в пустой текст молча."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string",
                         "description": "файл изображения, если нужно решение по нему"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_doc_crop",
        "description": (
            "Кроп визуального доказательства документа по адресу документного слоя: "
            "страница PDF (path:page=N; с quote — вокруг найденной цитаты), лист "
            "Excel с диапазоном (path:sheet=Имя[!A1:C5]), слайд и таблица PowerPoint "
            "(path:slide=N, path:slide=N#table=M), таблица Word (path:table=N), "
            "изображение (path:image). PNG пишется в .ragraf/crops/ (вне корпуса), "
            "координаты и границы взяты из рендера. Возможность visual-evidence — "
            "Enterprise."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "locator": {"type": "string",
                            "description": "адрес документа: path:page=N, path:sheet=Имя[!A1:C5], path:slide=N, path:table=N, path:image"},
                "quote": {"type": "string", "default": "",
                          "description": "цитата для кропа: на PDF ищется на странице, на слайде — среди фигур"},
                "dpi": {"type": "integer", "default": 110,
                        "description": "плотность растеризации PDF (48..300)"},
                "inline": {"type": "boolean", "default": False,
                           "description": "вернуть картинку data-URI (base64 PNG) внутри ответа"},
            },
            "required": ["locator"],
            "additionalProperties": False,
        },
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    {
        "name": "ragraf_doc_validate",
        "description": (
            "Проверка целостности чанкинга документов: адрес у каждого чанка, "
            "heading_chain или причина, table_id у таблиц, неподавленные ошибки."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc": {"type": "string", "description": "документ (путь или doc_id)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_index_status",
        "description": (
            "Состояние индекса кода: ревизия, полнота разбора, доступные возможности, "
            "размер журнала расхождений. ВЫЗЫВАТЬ ПЕРВЫМ перед любой работой с кодом."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "ragraf_compact",
        "description": (
            "Политика хранения .ragraf: сколько занимают граф, лексика, хранилище "
            "управления и каталог cpg, что удаляется вместе с ревизией и где нужен "
            "VACUUM. По умолчанию только ПЛАН (ничего не меняется). apply=true "
            "удаляет хвост ротации, артефакты CPG вне хранения и временные файлы, "
            "затем VACUUM там, где это оправдано. Меняющая диск операция: "
            "вызывать после плана и бэкапа."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "apply": {
                    "type": "boolean",
                    "default": False,
                    "description": "выполнить очистку (по умолчанию только план)",
                },
                "vacuum": {
                    "type": "boolean",
                    "description": "VACUUM: true — выполнить, false — не выполнять, "
                                   "не задано — по порогу свободных страниц",
                },
                "retain": {
                    "type": "integer",
                    "description": "сколько последних ревизий хранить (по умолчанию retain_revs)",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_context",
        "description": (
            "КАКОЙ КОРПУС ВЫБРАН: имя разработки, корень, ревизия, свежесть, режим "
            "и на каком основании корпус определён (аргумент запуска, рабочий каталог "
            "процесса, реестр или use_project). Вызывать, когда ответ ссылается на "
            "пути, которых нет в текущем проекте: молчаливая подмена корпуса — "
            "источник ложных фактов, а не мелкое неудобство."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "probe": {
                    "type": "boolean",
                    "default": True,
                    "description": (
                        "сверить контрольную сумму корпуса с кодом (может занять "
                        "время); false — только состояние индекса без сверки"
                    ),
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_drift_report",
        "description": (
            "Журнал расхождений индекса и кода. Если непуст — факты по перечисленным "
            "путям могли устареть: сначала вызовите live_read по этим файлам, "
            "и только потом делайте выводы."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"since": {"type": "integer", "description": "начиная с id записи"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_sso_login",
        "description": (
            "Единый вход (OIDC, authorization code + PKCE): обменять код "
            "авторизации и проверить id_token — подпись по JWKS, iss, aud, exp, "
            "nonce. Роли берутся только из групп отображения sso_group_roles; "
            "роль, присланная клиентом, не читается. Возможность издания "
            "enterprise: без действующей лицензии возвращается EditionRefusal."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "код авторизации от провайдера"},
                "state": {"type": "string", "description": "state начатой попытки входа"},
                "provider": {"type": "string", "description": "вид провайдера (по умолчанию из настроек)"},
                "redirect_uri": {"type": "string", "description": "адрес возврата, если он не из настроек"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_sso_map_roles",
        "description": (
            "Отобразить группы внешнего каталога на роли панели (read/write/admin) "
            "и показать права, которые они дадут. Без сети: отвечает ДО включения "
            "входа. Пустое отображение означает «прав не получит никто»."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "groups": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "имена групп из каталога",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_siem_export",
        "description": (
            "Выгрузить журналы (доступ к панели и аудит хранилища секретов) во "
            "внешнюю SIEM после курсора: только метаданные, значения секретов не "
            "выгружаются никогда. Курсор сдвигается лишь после успешной доставки. "
            "Возможность издания enterprise."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "access | secrets | all"},
                "limit": {"type": "integer", "description": "сколько записей уходит в наборе"},
                "dry_run": {"type": "boolean", "description": "собрать набор, но не отправлять"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_siem_test",
        "description": (
            "Пробная доставка в приёмник SIEM: дойдёт ли набор до приёмника "
            "сейчас. Курсор не трогает и журналы не читает — поэтому пробу можно "
            "делать до включения выгрузки."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "ragraf_license_offline",
        "description": (
            "Офлайн-лицензия закрытого контура: заявка от установки, подпись "
            "лицензии, приёмка с привязкой к установке и заявка на перенос. Сети "
            "не требует; без ключа подписи выпуск отказывает с причиной. "
            "Возможность издания enterprise."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {
                    "type": "string",
                    "enum": ["request", "issue", "accept", "transfer"],
                    "description": "вид работы: заявка, выпуск, приёмка, перенос",
                },
                "request": {"type": "string", "description": "файл заявки"},
                "license": {"type": "string", "description": "файл лицензии"},
                "out": {"type": "string", "description": "куда записать результат"},
                "edition_name": {"type": "string", "description": "запрашиваемое издание"},
                "licensee": {"type": "string", "description": "лицензиат"},
                "days": {"type": "integer", "description": "срок лицензии в днях"},
                "note": {"type": "string", "description": "пометка в заявке"},
                "public_key": {"type": "string", "description": "доверенный открытый ключ"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_attest_bundle",
        "description": (
            "Аттестация поставки: собрать подписанный набор доказательств "
            "(версия, ревизия корпуса и её сумма, хэши поставки, SBOM, отчёт "
            "проверяльщика, карта изданий, порчи гейта) либо проверить готовый "
            "набор пересчётом хэшей из файлов. Набор без подписи помечается "
            "signed=false. Возможность издания enterprise."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "verify": {"type": "boolean", "description": "проверить готовый набор"},
                "out": {"type": "string", "description": "каталог набора (сборка)"},
                "bundle": {"type": "string", "description": "каталог набора (проверка)"},
                "tree": {"type": "string", "description": "дерево поставки для хэшей"},
                "with_sbom": {"type": "boolean", "description": "включить SBOM"},
                "with_editions": {"type": "boolean", "description": "включить карту изданий"},
                "gate_report": {"type": "string", "description": "отчёт гейта порч"},
                "sign": {"type": "boolean", "description": "подписать манифест"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_broker_issue",
        "description": (
            "Выдача секрета по запросу: аренда со сроком, распорядителем и "
            "причиной. Значение отдаётся ОДИН раз: повтор получает lease_used, "
            "смена значения — lease_stale, истечение срока — lease_expired. "
            "Свою запись агент получает по правам хранилища, чужую — только от "
            "её автора. Возможность уровня pro (secret-broker); в сборке без "
            "модуля отвечает причиной, а не пустым ответом."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "secret": {"type": "string", "description": "имя секрета в хранилище"},
                "agent": {
                    "type": "string",
                    "description": "кому выдаётся аренда; пусто — вызывающему",
                },
                "ttl_minutes": {
                    "type": "integer", "default": 0,
                    "description": "срок аренды в минутах; 0 — как настроено, не «бессрочно»",
                },
                "reason": {"type": "string", "description": "причина выдачи (в журнал доступа)"},
                "reveal": {
                    "type": "boolean", "default": True,
                    "description": "погасить аренду сразу и вернуть значение",
                },
            },
            "required": ["secret"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_broker_rotate",
        "description": (
            "Плановая смена секрета: status — что запланировано и что просрочено, "
            "plan — задать срок смены, run — сменить значение сейчас (версия "
            "поднимается, все аренды записи отзываются). Значение в ответ не "
            "возвращается. Возможность уровня pro (secret-broker)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "secret": {"type": "string", "description": "имя секрета (нужно для plan и run)"},
                "mode": {
                    "type": "string", "enum": ["status", "plan", "run"],
                    "default": "status", "description": "вид работы",
                },
                "every_days": {
                    "type": "integer", "default": 0,
                    "description": "срок смены в сутках; 0 — как настроено",
                },
                "value": {
                    "type": "string",
                    "description": "новое значение; пусто — сгенерировать",
                },
                "reason": {"type": "string", "description": "причина смены (в журнал доступа)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_contract_pin_status",
        "description": (
            "ПИННИНГ ПОДПИСИ ОПЕРАЦИЙ: что подтверждено человеком, что разошлось "
            "с текущим описанием. Хеш считается по каноническому описанию "
            "операции (имя, параметры с умолчаниями, ключи ответа) через "
            "surface — второго описания поверхности нет. В ответе: пины с "
            "возрастом, расхождения (оба хеша и возраст пина), неподтверждённые "
            "операции, устаревшие пины и события журнала (pin_mismatch — "
            "высокий уровень, pin_break — вызов, которого уже нет в описании). "
            "Ничего не меняет. Возможность издания enterprise (contract-pin)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "default": 50,
                          "description": "сколько последних событий журнала показать"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_contract_pin_sample",
        "description": (
            "ПРОБА ПОВЕДЕНИЯ: что операция ВОЗВРАЩАЕТ на фиксированном вызове, "
            "а не какой у неё вид. Пин видит форму (имя, параметры, ключи "
            "ответа); правка тела, не меняющая форму, для него невидима — эта "
            "проба закрывает именно тот случай. Ответ вызывается и "
            "канонизируется без изменчивых полей (ревизия, свежесть, "
            "длительности, номера сеансов) и хешируется. Режимы: take — "
            "записать пробу, compare — сверить с записанной. Вызов, который "
            "нельзя сделать (нет индекса), назван `not_sampled` с причиной, а "
            "не выдан за совпадение. Ничего не блокирует: поведение — "
            "предупреждение. Возможность издания enterprise (contract-pin)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["take", "compare", "accept"],
                          "default": "compare",
                          "description": "take — записать пробу, compare — сверить с "
                                         "записанной, accept — принять новое поведение"},
                "op": {"type": "string",
                        "description": "какие операции пробовать (через запятую, пусто — все)"},
                "limit": {"type": "integer", "default": 50,
                          "description": "сколько результатов показать"},
                "by": {"type": "string",
                        "description": "кто принимает новое поведение (обязательно при mode=accept)"},
                "note": {"type": "string", "description": "пометка к принятию"},
                "only_changed": {"type": "boolean", "default": False,
                                  "description": "только пробы, разошедшиеся при последней сверке"},
                "except_ops": {"type": "string",
                                "description": "исключить операции (через запятую)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_contract_pin_history",
        "description": (
            "ЖУРНАЛ СМЕН НАБОРА: кто менял описание, когда и с какого хеша на "
            "какой. Пин хранит одно состояние на объект, поэтому историю не "
            "заменяет: здесь каждая смена — отдельная строка с автором, "
            "отметкой времени, возрастом и предыдущим хешем, а сверху сводка по "
            "авторам и объектам. Сводка — счётчик смен, а не оценка качества. "
            "Пустая история названа отдельно. Срок хранения: последние смены "
            "на объект и всё за полгода; строки, на которые ссылается журнал "
            "событий, не удаляются. Ничего не меняет. Возможность издания "
            "enterprise (contract-pin)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["op", "tool", "all"], "default": "all",
                         "description": "какой контракт показать: op — операции, "
                                        "tool — инструменты MCP, all — оба"},
                "op": {"type": "string", "description": "чью историю показать (пусто — всех)"},
                "limit": {"type": "integer", "default": 50,
                          "description": "сколько последних смен показать"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_contract_pin_approve",
        "description": (
            "ПОДТВЕРДИТЬ ТЕКУЩЕЕ ОПИСАНИЕ операции (или всех операций) — пин "
            "ставится на релиз, а не на каждый запуск. Автор обязателен: пин без "
            "автора неотличим от самоподписи. Автоматического подтверждения нет: "
            "при расхождении RAGRAF сообщает, а не «чинит» пин сам. Возможность "
            "издания enterprise (contract-pin)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {"type": "string", "description": "какую операцию подтвердить"},
                "everything": {"type": "boolean", "default": False,
                               "description": "подтвердить описание всех операций"},
                "by": {"type": "string", "description": "кто подтверждает (обязательно)"},
                "note": {"type": "string", "description": "пометка к пину"},
                "kind": {"type": "string", "enum": ["op", "tool", "all"], "default": "op",
                          "description": "какой контракт подтвердить: op — операции, "
                                         "tool — инструменты MCP, all — оба"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_contract_diff",
        "description": (
            "СВОДКА ИЗМЕНЕНИЙ КОНТРАКТА между двумя выпусками: два файла "
            "ops_pins.json (до и после) → что добавилось, что исчезло, что "
            "изменилось, с разделением на ломающее и совместимое. Ломающее — "
            "исчезнувший объект или параметр, новый обязательный параметр, "
            "смена типа, сужение enum, снятая пометка безопасности. Ничего не "
            "подтверждает: пин ставит contract_pin_approve. Возможность "
            "издания enterprise (contract-pin)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "string",
                           "description": "манифест описаний ДО выпуска (ops_pins.json)"},
                "after": {"type": "string",
                          "description": "манифест описаний ПОСЛЕ выпуска"},
            },
            "required": ["before", "after"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_preflight",
        "description": (
            "ЦЕНА И ГРАНИЦЫ ДО СТАРТА: осмотр каталога ДО создания индекса и "
            "ничего не создаёт. Отвечает: распределение по расширениям и число "
            "файлов, доля сгенерированного кода, найденные миграции, ожидаемое "
            "время разбора (замер на выборке тем же парсером с названной "
            "погрешностью), слепые зоны динамики по языкам с адресами "
            "файл:строка (call_user_func, $obj->$method, getattr, eval, "
            "reflection), готовность векторов и Joern, эффект исключений. "
            "Возможность издания pro (preflight)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "string",
                         "description": "каталог для осмотра (по умолчанию корень корпуса)"},
                "sample": {"type": "integer", "default": 50,
                           "description": "сколько файлов разобрать для замера времени"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_quality_suite",
        "description": (
            "Набор проверок индекса: чанки сверх предела размера, обрезанные "
            "сигнатуры, доступность векторного поиска, честность режима "
            "capability и доля неполного разбора. Прогон записывается в журнал, "
            "ответ детерминирован: на неизменённом индексе два прогона дают "
            "одинаковый digest. Возможность издания pro (quality-loop)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "label": {"type": "string", "description": "пометка прогона в журнале"},
                "record": {
                    "type": "boolean", "default": True,
                    "description": "записать прогон в журнал (false — только измерить)",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_quality_diff",
        "description": (
            "Разбор расхождений между двумя прогонами качества: что появилось, "
            "что исчезло, что изменилось. При разных ревизиях вердикт не "
            "выносится — различие может быть следствием правки кода. "
            "Возможность издания pro (quality-loop)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_run": {"type": "integer", "description": "номер прогона «от»"},
                "to_run": {"type": "integer", "description": "номер прогона «до»"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_quality_pair",
        "description": (
            "ПАРНЫЙ ПРОГОН ПО ФИКСИРОВАННЫМ КЕЙСАМ: два прогона качества "
            "сравниваются по каждому кейсу (better/worse/not_sure). Кейс — "
            "ожидаемые пути, обязательные шаги и запрет обхода (файл "
            "quality-cases.yaml плюс задачи bench/tasks.yaml). Правило "
            "блокирующее: если хотя бы один ранее проходивший кейс упал, общий "
            "вердикт не может быть «не хуже» — находка regressions. Одинаковое "
            "состояние (та же ревизия и отпечаток) даёт все not_sure честно. "
            "От quality_diff отличается предметом: тот сравнивает показатели "
            "индекса и между ревизиями вердикт не выносит. Возможность издания "
            "pro (quality-loop). Классификация флипа: reruns — объект {case_id: "
            "[статусы повторов]} или {case_id: {statuses, owner}}; <3 повторов — "
            "needs_reruns (блок), все fail — regression (fix), ровно 1 fail из >=3 "
            "— flaky (block false, debt true, quarantine_allowed true, нужен "
            "владелец), 2+ не все — mixed (блок)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_run": {"type": "integer", "description": "номер прогона «от»"},
                "to_run": {"type": "integer", "description": "номер прогона «до»"},
                "reruns": {"type": "object",
                           "description": "повторы перевёрнутых кейсов: {case_id: [статусы]} или {case_id: {statuses, owner}}"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_recheck",
        "description": (
            "RECHECK ПЕРЕД ЗАПИСЬЮ: сверяет ЖИВОЙ файл на диске (sha256 байтов, без кэша) "
            "с file.sha256 активной ревизии индекса; заявки `путь:строка|иголка` проверяет "
            "по живому тексту. Вердикты пути: fresh | stale | missing | not_indexed | "
            "unreadable; заявки: ok | stale_source | line_missing | needle_absent | ... . "
            "verified=true только когда все пути fresh и все заявки ok; при stale заявка "
            "НЕ подтверждается даже при совпавшей игле. Ничего не пишет и не "
            "переиндексирует: совет — ensure/reindex, затем перечитать источник. "
            "Возможность enterprise (recheck-source)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {"type": "string", "description": "пути через запятую или строки"},
                "claims": {"type": "string",
                           "description": "заявки путь:строка или путь:строка|иголка, по строке"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_route_question",
        "description": (
            "МАРШРУТ ВОПРОСА: режим поиска, два уровня ключей и план операций, без "
            "выполнения. Режимы: local (точечный: код-идентификатор или «где»), "
            "naive (литерал в кавычках, просьба о точном совпадении), global "
            "(устройство: «как устроено», «подсистема», длинный вопрос без "
            "идентификатора), hybrid (остальное). В ответе: mode, search_mode, "
            "keys.low/high, plan (существующие операции фасада), reasons — какое "
            "слово решило режим, confidence. Замер 11.12.2026: RAGRAF @3 4 против "
            "0 у auto и ранг 3,14 против 7,43; CONBAT @3 10 против 7; ни один "
            "вопрос не хуже. Возможность enterprise (query-router). "
            "Гейт графового канала (graph-justification-gate): question_kind — "
            "single_fact | chain | summary; на single_fact графовый канал не зовётся "
            "(graph_skipped.reason = \"single fact, chain length 0\"), на chain — обход "
            "рёбер до 3 хопов с длиной пути и узлами (нужен entity — стартовый узел), "
            "на summary — канал сообществ и карты без обхода рёбер."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "текст вопроса"},
                "entity": {
                    "type": "string",
                    "description": ("стартовый узел обхода графа для цепочки (fqn или "
                                    "имя); без него обход не выполняется"),
                },
            },
            "required": ["question"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_answer",
        "description": (
            "ОТВЕТ ПО НАЙДЕННОМУ КОНТЕКСТУ С ПРОВЕРКОЙ ССЫЛОК: вопрос → поиск → "
            "пассажи с адресами путь:строка → модель отвечает ТОЛЬКО по ним → каждая "
            "её ссылка сверяется с выдачей. Ответ без единой ссылки отвергается "
            "(no_citations), ссылка на адрес вне выдачи — тоже (invented_citation, "
            "со списком придуманных). Явное «в пассажах этого нет» — законный ответ "
            "без ссылки (no_answer_in_context). Без модели — отказ с кодом "
            "(llm_unavailable/no_key), не пустой ответ. Возможность издания "
            "enterprise (answer-generation)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "текст вопроса"},
                "mode": {"type": "string", "enum": ["auto", "code", "docs"],
                         "default": "auto"},
                "limit": {"type": "integer", "default": 5,
                          "description": "сколько хитов идёт в пассажи"},
                "max_passages": {"type": "integer", "default": 8},
            },
            "required": ["question"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_answer_rubric",
        "description": (
            "ОЦЕНКА ОТВЕТА ПО РУБРИКЕ — отдельно от retrieval-вердиктов: поведение "
            "(answer/refuse/clarify), обязательные факты, точность цитат "
            "(citations против invented), допустимые источники, минимум цитат; "
            "сводка — доля прошедших, покрытие фактов, точность и покрытие "
            "цитат, верные и ложные отказы. Судья без модели; answers — "
            "сохранённые генерации (повторимо) или live=true — вызов answer по "
            "сценариям. Возможность издания enterprise (answer-generation)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "rubric": {"type": "string",
                           "description": "путь к рубрике (по умолчанию bench/answer_rubric.yaml)"},
                "answers": {"type": "string",
                            "description": "файл сохранённых ответов (YAML/JSON)"},
                "live": {"type": "boolean", "default": False,
                         "description": "вызвать answer по каждому сценарию"},
                "limit": {"type": "integer", "default": 5,
                          "description": "live: сколько хитов идёт в пассажи"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_answer_validator_regressions",
        "description": (
            "ВАЛИДАТОР ОТВЕТА ВКЛЮЧЁН/ВЫКЛЮЧЕН НА ОДНИХ СОХРАНЁННЫХ ГЕНЕРАЦИЯХ: "
            "исправления (сырой провал → с валидатором прошло), регрессии "
            "(сырой проход → валидатор отверг), ложные отказы валидатора, "
            "точность и покрытие цитат до и после — раздельно; отказы по кодам "
            "no_citations / invented_citation. Модель не нужна: нужны rubric и "
            "generations (текст + пассажи). Возможность издания enterprise "
            "(answer-generation)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "rubric": {"type": "string",
                           "description": "путь к рубрике (по умолчанию bench/answer_rubric.yaml)"},
                "generations": {"type": "string",
                                "description": "файл сырых генераций (YAML/JSON): текст и пассажи"},
            },
            "required": ["generations"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_graph_coverage",
        "description": (
            "ПОКРЫТИЕ ГРАФА КОДА: сколько извлечённых сущностей, сколько внешних "
            "заглушек, из рёбер вызова — сколько разрешено, сколько ведёт во "
            "внешнее или в отсутствующий узел, доля разрешённых, число и примеры "
            "неразрешённых имён. То же поле coverage стоит в ответах callers, "
            "callees, impact; когда посчитать нельзя — known=false и причина. "
            "Возможность издания enterprise (graph-coverage)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_embedding_drift",
        "description": (
            "ДРЕЙФ ИНДЕКСА И СБОРКИ ЭМБЕДДЕРА: случайная выборка чанков активной "
            "ревизии пересчитывается текущей моделью и сравнивается косинусом с "
            "сохранённым вектором. Вердикт ok|drift|empty|unavailable; минимум и "
            "среднее косинуса; паспорт сборки (модель, model_version, SHA-256 "
            "артефакта, pooling, окно, backend) пишется в control.sqlite. При "
            "drift векторный слой помечен degraded — нужна переиндексация. "
            "sample 1..200 (умолчание 50), seed — зерно выборки. Возможность "
            "издания enterprise (embedding-drift)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "sample": {"type": "integer", "default": 50,
                           "description": "сколько чанков пробовать (1..200)"},
                "seed": {"type": "integer", "default": 0,
                         "description": "зерно детерминированной выборки"},
                "threshold": {"type": "number",
                              "description": "порог минимального косинуса (по умолчанию 0.999)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_embedder_manifest",
        "description": (
            "КОНТРАКТ GGUF/LLAMA.CPP ЭМБЕДДЕРА: манифест артефакта (SHA-256 GGUF "
            "и отдельной projection head, сборка llama.cpp, токенизатор, special "
            "tokens, роль-метки [Q]/[D], pooling запроса/документа, проекция, окно, "
            "размерность, квант). Передаётся JSON-строкой или путём к файлу; пусто "
            "— отдаётся сохранённый манифест. Валидный манифест получает отпечаток; "
            "с сохранённым сравнивается совместимость — расхождение сборок даёт "
            "отказ смешивать в limits. save=true сохраняет манифест. Возможность "
            "издания enterprise (gguf-embedder)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "string",
                              "description": "JSON-строка или путь к файлу манифеста"},
                "save": {"type": "boolean", "default": False,
                         "description": "сохранить валидный манифест в control.sqlite"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_embedding_contract",
        "description": (
            "КОНТРАКТ ВЫВОДА ЭМБЕДДЕРА: на контрольном наборе проверяет "
            "размерность, норму (0.99..1.01), детерминизм, роль-метки [Q]/[D] как "
            "обычный текст (контракт: НЕ добавлять метки), окно 4000 символов "
            "(длинный текст и он же, обрезанный до окна, дают один вектор). "
            "Эталон (векторы + sha256) хранится в control.sqlite; action=check "
            "сверяет косинус с эталоном (ok|changed|no_baseline), action=record "
            "перезаписывает эталон. Возможность издания enterprise "
            "(embedding-contract)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["check", "record"],
                           "default": "check",
                           "description": "check — сверить с эталоном; record — записать эталон"},
                "threshold": {"type": "number",
                              "description": "порог min cos против эталона (по умолчанию 0.999)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_ranking",
        "description": (
            "PAGERANK И ПЕРСОНАЛЬНЫЙ PAGERANK ПО ГРАФУ КОДА: с чего начать чтение "
            "и что важнее для impact. seeds — имена/fqn через запятую → PPR от них; "
            "без семян — глобальный PageRank. reverse — по входящим связям (кто "
            "вызывает), иначе по исходящим (кого вызывает). Топ детерминирован, "
            "оценки нормированы; движок (torch/python) в status. Возможность "
            "издания enterprise (graph-ranking)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "seeds": {"type": "string",
                          "description": "семена PPR — имена/fqn через запятую"},
                "limit": {"type": "integer", "default": 20,
                          "description": "сколько узлов в топе"},
                "reverse": {"type": "boolean", "default": False,
                            "description": "по входящим связям (кто вызывает)"},
                "damping": {"type": "number", "default": 0.85},
                "iterations": {"type": "integer", "default": 30},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_communities",
        "description": (
            "ИЕРАРХИЯ СООБЩЕСТВ: на какие подсистемы распадается корпус и что в них. "
            "Два режима: paths — группа = каталог (уровень = сколько сегментов пути "
            "отрезано), работает на любом корпусе; graph — кластеры по связям файлов "
            "(детерминированное распространение меток, не случайный Leiden) и отказ, "
            "если доказанных межфайловых рёбер меньше порога: кластер на почти пустом "
            "графе был бы вымыслом. Каждое ребро отчёта названо: proven — оба конца "
            "символы с путями; derived — заглушка, имя которой однозначно совпало с "
            "символом одного файла; ничьи имена не используются. У сообщества: файлы, "
            "внутренние/внешние рёбра, сцепление, центральный файл, findings и "
            "детерминированная сводка (llm=true добавляет отчёт моделью). Сначала: "
            "communities без параметров, затем level=1. Возможность издания enterprise "
            "(community-hierarchy)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["paths", "graph"], "default": "paths"},
                "level": {"type": "integer", "default": 0,
                          "description": "уровень иерархии (0 — самый нижний)"},
                "limit": {"type": "integer", "default": 20},
                "min_size": {"type": "integer", "default": 0,
                              "description": "минимум файлов в сообществе (0 — 1)"},
                "llm": {"type": "boolean", "default": False,
                        "description": "заголовок и сводка моделью"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_bench_run",
        "description": (
            "ОЦЕНОЧНЫЙ ПРОГОН НАБОРА ВОПРОСОВ ПРОТИВ ИНДЕКСА: вопросы с "
            "эталоном прогоняются через операции чтения (поиск, символ, "
            "вызыватели, документный поиск), вердикты считает судья без "
            "модели. Четыре вида вопроса: definition (попал ли в выдачу файл, "
            "сам узел и строка определения), callpath (доля эталонных "
            "вызывателей, найденных доказанными рёбрами), feature (попадание "
            "файлов-целей и охват), passage (достаточен ли извлечённый контекст, "
            "чтобы ответ был в нём дословно или по словам). Вердикт относится к "
            "ПОИСКУ: ответа модели здесь нет, «промах» означает «выдача не "
            "содержит эталона», а не «ответ неверен». Вопрос без вердикта "
            "(unknown: операция отказала, символа нет в индексе) в знаменатель "
            "не входит. Эталон строгий: если записанная строка определения "
            "уехала, попадание по строке не засчитывается, а расхождение видно "
            "(truth, truth_drift). Набор по умолчанию — bench/eval.yaml в корне "
            "корпуса, другой — именем в path. Доверие к числу: split=dev (по "
            "умолчанию; holdout не используется при настройке), holdout или all; "
            "baseline — путь к JSON прошлого прогона: в ответе bootstrap — парный "
            "percentile bootstrap 95 % разницы баллов ПО ВОПРОСАМ (hit=1, "
            "partial=0.5, miss=0; повторы усредняются), significant и same_set по "
            "SHA-256 набора; seed — зерно (0 — константа). В ответе всегда есть "
            "set.sha256, set.holdout_sha256, config.rev, config.split, config.seed "
            "и сырые rows. Возможность издания enterprise (bench-harness)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string",
                         "description": "набор вопросов YAML (по умолчанию bench/eval.yaml)"},
                "k": {"type": "integer", "default": 5,
                      "description": "сколько хитов выдачи смотрит судья (1..50)"},
                "limit": {"type": "integer", "default": 0,
                         "description": "сколько вопросов прогонять (0 — все)"},
                "include_context": {"type": "boolean", "default": False,
                                    "description": "вернуть текст извлечённых чанков"},
                "baseline": {"type": "string", "default": "",
                             "description": "JSON прошлого прогона для парного bootstrap"},
                "split": {"type": "string", "enum": ["dev", "holdout", "all"],
                          "default": "dev",
                          "description": "какие вопросы исполнять (dev не трогает holdout)"},
                "seed": {"type": "integer", "default": 0,
                         "description": "зерно bootstrap (0 — константа)"},
                "read_position": {"type": "integer", "default": 1,
                                  "description": "сколько первых чанков выдачи читает "
                                                 "модель (precision на позиции чтения)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_quality_trace",
        "description": (
            "ТРАССА ПОДТВЕРЖДЁННОГО СБОЯ: записать сбой кейса целиком "
            "(объявление, шаги сеанса, решения гейта, ревизия индекса), "
            "показать сохранённые и повторить трассу. Повтор называет "
            "вердикт: still_failing, fixed (только на той же ревизии), "
            "other_rev, not_reproducible. Пройденный кейс не пишется.\n\n"
            "Тип: действие с журналом. Меняет: только журнал сбоев "
            "(таблица quality_trace), индекс и документы не трогает.\n"
            "Не меняет: граф, чанки, базу.\n"
            "Возвращает: trace_id, digest, вердикт повтора и причину.\n"
            "Сначала: quality_suite --session, затем save с тем же session."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["save", "list", "replay"],
                           "default": "list"},
                "case_id": {"type": "string",
                            "description": "кейс, чей сбой записывается"},
                "trace_id": {"type": "integer", "default": 0},
                "session": {"type": "string",
                            "description": "сеанс, чьи шаги попадут в трассу"},
                "label": {"type": "string", "default": ""},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_quality_prune",
        "description": (
            "Прореживание журнала прогонов качества: удаляет старые записи, "
            "оставляя последние keep. По умолчанию сухой прогон — только "
            "перечень; удаление требует confirm и до него снимается копия "
            "журнала. Удаляются только строки журнала прогонов по явным "
            "номерам: история расхождений и ревизии не трогаются. "
            "Возможность издания pro (quality-loop)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "keep": {
                    "type": "integer",
                    "description": "сколько последних прогонов оставить (не меньше 1); "
                                   "если не указан — из предела журнала",
                },
                "dry_run": {
                    "type": "boolean", "default": True,
                    "description": "только перечень того, что было бы удалено",
                },
                "confirm": {
                    "type": "boolean", "default": False,
                    "description": "подтверждение необратимого удаления",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_invariant_pin",
        "description": (
            "ЗАПИСАТЬ ИНВАРИАНТ: утверждение, машинная проба и адрес "
            "происхождения (путь:строка, который обязан существовать в корпусе). "
            "Набор append-only: второй пин на тот же ключ отвергается, правка "
            "записи невозможна. Снятие — две части: invariant_release (ограничение "
            "убрано) и затем invariant_unpin. Возможность издания pro "
            "(invariant-pin)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "key": {"type": "string",
                        "description": "ключ: строчные латинские буквы, цифры, точка, "
                                       "дефис, подчёркивание (например corpus.self-exclude)"},
                "statement": {"type": "string",
                              "description": "что обязано держаться, словами и проверяемо"},
                "probe": {
                    "type": "object",
                    "description": ("как проверяется: {kind: symbol|edge|index|command|manual}. "
                                    "symbol — {name, path?}; edge — {src, dst, kind_of_edge?}; "
                                    "index — {assert: checksum_match|not_stale|capability_full|files_at_least, n?}; "
                                    "command — {script, args?, timeout_s?} (только .py внутри корпуса); "
                                    "manual — {why} (не проверяется никогда)"),
                    "additionalProperties": True,
                },
                "source": {"type": "string",
                           "enum": ["doctrine", "measured", "test", "owner", "file"],
                           "description": "откуда взято утверждение"},
                "anchor": {"type": "string",
                           "description": "адрес происхождения `путь:строка` в корпусе"},
                "reason": {"type": "string", "description": "почему инвариант появился"},
            },
            "required": ["key", "statement", "probe", "source", "anchor"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_invariant_release",
        "description": (
            "ПЕРВАЯ ЧАСТЬ СНЯТИЯ: ограничение убрано из системы. Пин при этом "
            "ОСТАЁТСЯ в наборе и продолжает проверяться — «решили убрать» и "
            "«убрали» — разные факты. Место удаления — путь файла корпуса."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "ключ инварианта"},
                "reason": {"type": "string", "description": "почему ограничение убрано"},
                "anchor": {"type": "string",
                           "description": "путь (или путь:строка) где ограничение было"},
            },
            "required": ["key", "reason", "anchor"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_invariant_unpin",
        "description": (
            "ВТОРАЯ ЧАСТЬ СНЯТИЯ. mode=release требует пройденного release И "
            "доказанного отсутствия ограничения: проба исполняется сейчас, и если "
            "она держится — отказ constraint_present; если вердикта нет (устаревший "
            "индекс, проба manual) — отказ unverifiable_constraint. mode=retire — "
            "для утверждения, которое никогда не было настоящим: остаётся в журнале "
            "отозванным. Запись не удаляется никогда."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "ключ инварианта"},
                "mode": {"type": "string", "enum": ["release", "retire"],
                         "default": "release", "description": "как снимать"},
                "reason": {"type": "string", "description": "причина снятия (обязательна)"},
                "reindex": {"type": "boolean", "default": False,
                            "description": "пересобрать индекс перед проверкой ограничения"},
            },
            "required": ["key", "reason"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_invariant_list",
        "description": (
            "Что в наборе: активные инварианты с происхождением и последним "
            "вердиктом, снятые/отозванные (include_retired), последние прогоны и "
            "открытая мутация. Пробы НЕ исполняются: список — чтение реестра."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_retired": {"type": "boolean", "default": False,
                                    "description": "показать снятые и отозванные"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_invariant_verify",
        "description": (
            "ПЕРЕПРОВЕРИТЬ ВЕСЬ НАБОР по текущему состоянию. Списка изменённых "
            "файлов у проверки нет: каждая проба заново читает граф, контрольную "
            "сумму или объявленный скрипт. Вердикты: hold (всё держится), partial "
            "(часть не проверена — stale/manual), broken (нарушение), empty (набор "
            "пуст). reindex=true пересобирает индекс перед проверкой."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "reindex": {"type": "boolean", "default": False,
                            "description": "пересобрать индекс перед проверкой"},
                "record": {"type": "boolean", "default": True,
                           "description": "записать прогон в журнал"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_invariant_mutation",
        "description": (
            "МУТАЦИЯ ПОД ОХРАНОЙ НАБОРА. begin — объявить область и снять её "
            "копию до правки; commit — проверить набор (при reindex=true после "
            "пересбора) и при нарушении вернуть ВСЮ область, а не чинить место; "
            "abort — вернуть снимок без проверки; list — открытые и закрытые. "
            "Файлы, изменённые вне области, называются: их копии нет. "
            "destructiveHint: abort/commit возвращают файлы из снимка."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["begin", "commit", "abort", "list"],
                           "default": "begin", "description": "что сделать"},
                "mutation_id": {"type": "string",
                                "description": "id открытой мутации (commit/abort)"},
                "paths": {"type": "array", "items": {"type": "string"},
                          "description": "область мутации: шаблоны POSIX-путей (обязательно для begin)"},
                "note": {"type": "string", "description": "что за мутация и зачем"},
                "reindex": {"type": "boolean", "default": True,
                            "description": "пересобрать индекс перед проверкой и после отката"},
                "on_violation": {"type": "string", "enum": ["rollback", "accept"],
                                 "default": "rollback",
                                 "description": "rollback — вернуть всю область; accept — принять нарушение осознанно"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_search",
        "description": (
            "Гибридный поиск по коду и документации (лексика + семантика). "
            "Возвращает файл, диапазон строк, причину совпадения и пометку устаревания."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "запрос: имя, фраза, описание задачи"},
                "limit": {"type": "integer", "default": 20},
                "with_text": {
                    "type": "boolean",
                    "default": False,
                    "description": "добавить к каждому хиту фрагмент текста из индекса — экономит второй вызов",
                },
                "text_width": {"type": "integer", "default": 160},
                "answer": {
                    "type": "boolean", "default": False,
                    "description": ("вернуть сформулированный ответ со ссылками вместо "
                                    "структурного результата (P2-2): ≤ 1–2 КБ"),
                },
                "mode": {
                    "type": "string",
                    "enum": ["auto", "code", "docs", "themes"],
                    "default": "auto",
                    "description": ("режим поиска: auto — прежнее поведение; code — "
                                    "только код; docs — dual-level (уровень «тема» из "
                                    "документного графа, издание pro); themes — темы"),
                },
                "full": {
                    "type": "boolean", "default": False,
                    "description": ("снять потолок бюджета ответа (answer-budget): "
                                    "вернуть результат целиком, budget.truncated=false"),
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_search_multi",
        "description": (
            "Поиск одним ответом по НЕСКОЛЬКИМ запросам: литеральные вхождения "
            "(не токены — находится и `'MCH', 'MOL'`), кодировка каждого файла, "
            "группировка по семействам копий (Files.php…Files7.php) с указанием, "
            "какой файл активен и чем это доказано. Экономит 2–4 вызова вместо "
            "последовательного поиска грепом."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "queries": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "запросы: строки или регулярные выражения",
                },
                "limit": {"type": "integer", "default": 20},
                "scope": {"type": "string", "description": "каталог внутри корпуса"},
                "regex": {
                    "type": "boolean",
                    "default": False,
                    "description": "считать запросы регулярными выражениями",
                },
                "answer": {
                    "type": "boolean", "default": False,
                    "description": "вернуть сформулированный ответ со ссылками (P2-2)",
                },
            },
            "required": ["queries"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_corpora_map",
        "description": (
            "Карта ВСЕХ корпусов: имя, корень, ревизия, режим, файлы, идёт ли "
            "индексация, время последней индексации. Дёшево (реестр и `stat`): "
            "фасады не открываются. Свежесть (`stale`) — по умолчанию не проверена, "
            "это отдельный режим."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "context": {
                    "type": "string",
                    "description": "только корпуса из набора `contexts` конфигурации",
                },
                "check_stale": {
                    "type": "boolean", "default": False,
                    "description": "сверить отпечатки входа (дорого: обход деревьев)",
                },
                "detail": {
                    "type": "boolean", "default": False,
                    "description": "читать снимки статуса (файл на корпус)",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_search_corpora",
        "description": (
            "Поиск по НЕСКОЛЬКИМ корпусам одним вызовом: ответ по каждому "
            "с его ревизией, слияние по рангам (RRF), бюджет времени и явный "
            "список непрошенных корпусов. Отличается от ragraf_search тем, что "
            "ищет не в одном корпусе и не смешивает несравнимые score."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "запрос"},
                "corpora": {
                    "type": "array", "items": {"type": "string"},
                    "description": "корпуса: имена разработок из реестра или пути к конфигам",
                },
                "context": {
                    "type": "string",
                    "description": "имя набора `contexts` из конфигурации корпуса",
                },
                "limit_per_corpus": {"type": "integer", "default": 3},
                "workers": {
                    "type": "integer", "default": 8,
                    "description": "потолок потоков: 8 (больше — медленнее, замер §2)",
                },
                "budget_ms": {
                    "type": "integer", "default": 4000,
                    "description": "бюджет времени на весь обход; непрошенные — в not_consulted",
                },
                "check_stale": {
                    "type": "boolean", "default": True,
                    "description": (
                        "проверять свежесть по отпечатку входа (дёшево, без чтения "
                        "файлов; только чтение, пересборка НЕ запускается): "
                        "stale=true — свежесть не доказана, точная сверка — "
                        "freshness корпуса"
                    ),
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_duplicates",
        "description": (
            "Группы копий файлов: байт-идентичные и «одно имя с разными номерами» "
            "(php/Wizard/Files.php…Files7.php, import1.pl/import2.pl). У каждой группы "
            "назван главный файл и доказательство его активности — ссылка path:line."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scope": {"type": "string", "description": "каталог внутри корпуса"},
                "limit": {"type": "integer", "default": 100},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_entrypoints",
        "description": (
            "Точки входа: маршруты, HTTP-обработчики (чтение $_GET/$_POST/$_SERVER), "
            "CLI-скрипты, endpoint'ы из разметки и скриптов. С параметром path — "
            "достижим ли конкретный файл от точек входа и кто на него ссылается."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "разобрать один файл"},
                "scope": {"type": "string", "description": "каталог внутри корпуса"},
                "limit": {"type": "integer", "default": 200},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_dead_code",
        "description": (
            "Файлы и подпрограммы без входящих ссылок и вне достижимости от точек "
            "входа. Вердикт выносится только при совпадении двух проверок (граф и "
            "текст), кандидаты классифицированы по уверенности (dead / "
            "possibly_dead / alive по связям на символы файла); ответ компактный — "
            "счётчики и первые кандидаты, full=true — полные записи."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scope": {"type": "string", "description": "каталог внутри корпуса"},
                "limit": {"type": "integer", "default": 200},
                "full": {"type": "boolean", "default": False,
                         "description": "полные записи всех кандидатов (не компактно)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_diff",
        "description": (
            "Что изменилось между ревизиями индекса (P2-1): файлы, символы, рёбра, "
            "а также РЕГРЕССИИ — символы, потерявшие всех вызывающих, и таблицы, "
            "переставшие заполняться. Сравниваются факты двух ревизий; режим "
            "каждой назван в `modes`."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "since": {"type": "string",
                          "description": "ревизия для сравнения (по умолчанию — предыдущая)"},
                "limit": {"type": "integer", "default": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_excludes",
        "description": (
            "Управление списком исключений (уровень pro): какие каталоги не "
            "считать в корпус (temp, tmp, cache, logs, а также скрытые "
            "вроде .tmp). Действие show/impact считает эффект тем же сканером, "
            "что и индексация; apply заменяет набор; add/remove правят его по "
            "одному имени; запись ОТКАЗЫВАЕТ, если выпадают файлы кода."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string",
                           "enum": ["show", "impact", "apply", "add", "remove",
                                    "disable"],
                           "default": "show"},
                "dirs": {"type": "string",
                         "description": "имена каталогов через запятую"},
                "force": {"type": "boolean", "default": False,
                          "description": "включить даже при потере файлов кода"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_note",
        "description": (
            "Записать короткую заметку о решении (P2-3): знание, которое должно "
            "пережить сессию («в этой базе часть колонок генерируемые — писать "
            "нельзя»). Заметка — знание агента, а не факт индекса."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "текст заметки"},
                "task": {"type": "string", "description": "метка задачи (RAGRAF_TASK)"},
                "tags": {"type": "array", "items": {"type": "string"}},
                "path": {"type": "string", "description": "файл, к которому относится"},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_notes",
        "description": (
            "Прочитать заметки (P2-3): свежие первыми, с фильтром по задаче и "
            "подстроке текста. Каждая запись помечена `source: note`."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string"},
                "query": {"type": "string", "description": "подстрока текста заметки"},
                "limit": {"type": "integer", "default": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_task",
        "description": (
            "Назвать текущую задачу — так работает `RAGRAF_TASK`, когда клиент "
            "не может передать метку в долгоживущий MCP-процесс. Метка собирает "
            "все обращения к индексу в одну задачу (её читают и MCP-сервер, и "
            "CLI, и хук гейта) и видна в `ragraf_task_stats`. Пустое имя или "
            "`clear=true` снимает метку. Переменная окружения `RAGRAF_TASK`, "
            "если задана при старте клиента, имеет приоритет над названной."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "метка задачи (пусто — снять)"},
                "clear": {"type": "boolean", "default": False,
                          "description": "снять метку задачи"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_task_stats",
        "description": (
            "Готовый отчёт по задаче (§3.4): сколько было обращений к индексу, "
            "сколько фактов, сколько вызовов заменили чтение файлов, были ли "
            "ответы по устаревшей ревизии, что решил гейт использования индекса. "
            "Числа берутся из журнала обращений и состояния гейта — их видно "
            "командой `ragraf_usage`, а отчёт добавляет решения гейта и заметки. "
            "Пусто по задаче — это находка (`calls: 0`), а не отсутствие данных."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "метка задачи (по умолчанию текущая)"},
                "format": {"type": "string", "enum": ["markdown", "json"], "default": "markdown"},
                "limit": {"type": "integer", "default": 10},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_symbol",
        "description": (
            "Найти символ (класс, метод, функцию) по имени или полному имени. "
            "Точное совпадение идёт первым; при многих попаданиях ответ "
            "компактный (точный элемент полностью, остальные строкой "
            "name — kind — path:line), full=true — полные записи."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "path": {"type": "string", "description": "ограничить файлом"},
                "limit": {"type": "integer", "default": 20},
                "answer": {
                    "type": "boolean", "default": False,
                    "description": "вернуть сформулированный ответ со ссылками (P2-2)",
                },
                "full": {"type": "boolean", "default": False,
                         "description": "полные записи всех попаданий"},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_references",
        "description": "Все места использования символа с указанием файла и строки.",
        "inputSchema": {
            "type": "object",
            "properties": {"fqn": {"type": "string"}, "limit": {"type": "integer", "default": 100}},
            "required": ["fqn"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_callers",
        "description": (
            "Кто вызывает символ. hard_only=true — только доказанные связи. "
            "Поле `name_links` перечисляет вызовы, назвавшие это имя, но не "
            "привязанные к определению (межфайловое разрешение по имени не "
            "делается): пустой `count` не означает «вызовов нет»."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fqn": {"type": "string"},
                "depth": {"type": "integer", "default": 1},
                "hard_only": {"type": "boolean", "default": False},
                "limit": {"type": "integer", "default": 100},
                "min_confidence": {
                    "type": "number",
                    "description": ("порог достоверности связей 0..1 на этот вызов "
                                    "(по умолчанию 0.5; доказанные связи не "
                                    "отсекаются ни при каком пороге). Ответ "
                                    "называет значение и сколько отсечено (этап 10)"),
                },
                "answer": {
                    "type": "boolean", "default": False,
                    "description": "вернуть сформулированный ответ со ссылками (P2-2)",
                },
                "full": {
                    "type": "boolean", "default": False,
                    "description": ("снять потолок бюджета ответа (answer-budget): "
                                    "вернуть результат целиком, budget.truncated=false"),
                },
            },
            "required": ["fqn"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_callees",
        "description": "Кого вызывает символ.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fqn": {"type": "string"},
                "depth": {"type": "integer", "default": 1},
                "hard_only": {"type": "boolean", "default": False},
                "limit": {"type": "integer", "default": 100},
                "min_confidence": {
                    "type": "number",
                    "description": ("порог достоверности связей 0..1 на этот вызов "
                                    "(по умолчанию 0.5; доказанные связи не "
                                    "отсекаются ни при каком пороге). Ответ "
                                    "называет значение и сколько отсечено (этап 10)"),
                },
            },
            "required": ["fqn"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_edge_evidence",
        "description": (
            "Рёбра символа с доказательствами (этап 8): вид доказательства у "
            "каждого ребра (`cpg_call` — подтверждено CPG, `signature_match` — "
            "по имени и месту объявления, `name_inference` — выведено по "
            "имени), способ привязки цели, координата `path:line`, сверенная с "
            "файлом ревизии (`evidence_ok`). Отдаются оба направления: `out` — "
            "кого вызывает, `in` — кто вызывает. `evidence.derived` называет, "
            "сколько рёбер в ответе выведено, а не подтверждено."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fqn": {"type": "string"},
                "kind": {
                    "type": "string",
                    "description": ("вид ребра: calls, calls_heuristic, …, либо "
                                    "all — показать и структурные"),
                },
                "limit": {"type": "integer", "default": 200},
            },
            "required": ["fqn"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_impact",
        "description": (
            "Что затронет изменение символа или таблицы. Доказанные связи — отдельно от "
            "эвристических. Используйте ПЕРЕД правкой, чтобы не сломать потребителей."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "символ, имя файла или table:имя"},
                "mode": {"type": "string", "enum": ["hard", "full"], "default": "full"},
                "depth": {"type": "integer", "default": 3},
                "limit": {"type": "integer", "default": 200},
                "min_confidence": {
                    "type": "number",
                    "description": ("порог достоверности связей 0..1 на этот вызов "
                                    "(по умолчанию 0.5; доказанные связи не отсекаются)"),
                },
                "answer": {
                    "type": "boolean", "default": False,
                    "description": "вернуть сформулированный ответ со ссылками (P2-2)",
                },
            },
            "required": ["target"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_slice",
        "description": (
            "Структурный срез вокруг символа: только релевантные узлы и связи со строками, "
            "БЕЗ тел функций. Доступно только при полной сборке (capability=full)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fqn": {"type": "string"},
                "direction": {"type": "string", "enum": ["back", "forward"], "default": "back"},
                "limit": {"type": "integer", "default": 200},
                "min_confidence": {
                    "type": "number",
                    "description": ("порог достоверности связей 0..1 на этот вызов "
                                    "(по умолчанию 0.5; доказанные связи не отсекаются)"),
                },
            },
            "required": ["fqn"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_code",
        "description": (
            "Тела символов — только по явному запросу. По умолчанию текст берётся "
            "из индекса; вложенные спаны не дублируются."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fqn": {"type": "string"},
                "path": {"type": "string"},
                "entry_ids": {
                    "type": "string",
                    "description": "node_id и/или chunk_id из хитов search — адрес второго шага",
                },
                "start": {"type": "integer"},
                "end": {"type": "integer"},
                "style": {"type": "string", "enum": ["compact", "signatures"], "default": "compact"},
                "source": {"type": "string", "enum": ["auto", "index", "disk"], "default": "auto"},
                "include_containers": {"type": "boolean", "default": False},
                "limit": {"type": "integer", "default": 5},
                "full": {
                    "type": "boolean", "default": False,
                    "description": ("снять потолок бюджета ответа (answer-budget): "
                                    "вернуть результат целиком, budget.truncated=false"),
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_repo_map",
        "description": "Карта репозитория (модули → файлы → ключевые символы) в заданном бюджете токенов.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scope": {"type": "string", "description": "подкаталог"},
                "budget_tokens": {"type": "integer", "default": 2000},
                "detail": {"type": "string", "enum": ["normal", "deep", "compact"], "default": "normal"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_grep",
        "description": (
            "Исчерпывающий перебор по тексту индекса: ВСЕ совпадения шаблона, "
            "а не топ выдачи. Адрес берётся из индекса (path:line), поэтому он "
            "сверяется с `rg -n` множествами. Для вопроса «где встречается X» "
            "и для обзора множества: search отвечает «что лучше», grep — «что есть»."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "регулярное выражение"},
                "path": {"type": "string", "description": "ограничить подкаталогом"},
                "ignore_case": {"type": "boolean", "default": False},
                "all_hits": {"type": "boolean", "default": True,
                             "description": "True — все совпадения, False — первое на файл"},
                "limit": {"type": "integer", "default": 0,
                          "description": "0 — без предела"},
            },
            "required": ["pattern"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_schema",
        "description": "Схема БД из индекса: таблицы, колонки, ключи, источник схемы.",
        "inputSchema": {
            "type": "object",
            "properties": {"table": {"type": "string"}, "limit": {"type": "integer", "default": 200}},
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_table_usage",
        "description": (
            "Кто читает и кто пишет таблицу БД: символы и SQL-обращения со строками. "
            "В каждом факте есть write и access (select/insert/update/delete/ddl), "
            "поэтому параметром mode можно отобрать только читающие (read) или "
            "только изменяющие (write) обращения. Поле unresolved_tables перечисляет "
            "таблицы, которых нет в схеме из миграций: это признак опечатки в SQL "
            "либо обращения к системной таблице."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "string"},
                "limit": {"type": "integer", "default": 200},
                "mode": {"type": "string", "enum": ["all", "read", "write"],
                         "default": "all"},
            },
            "required": ["table"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_policy_trace",
        "description": (
            "ТРАССИРОВКА РЕШЕНИЙ О ПРАВАХ: где функция прав возвращает разрешение "
            "и где отказ, какая ветвь case к какому действию относится, и что "
            "происходит, если действие не описано явно. Вызывать при проверке или "
            "правке матрицы прав, маршрутов согласования и условий доступа. "
            "Поле default_behavior = allow означает дефект: неизвестное действие "
            "получает право. Поле callers показывает точки применения решения."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string"},
                "action": {"type": "string", "description": "действие для отбора ветвей"},
                "depth": {"type": "integer", "default": 3},
                "limit": {"type": "integer", "default": 300},
                "min_confidence": {
                    "type": "number",
                    "description": ("порог достоверности связей вызывающих 0..1 "
                                    "(по умолчанию 0.5; доказанные связи не отсекаются)"),
                },
            },
            "required": ["symbol"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_class_usage",
        "description": (
            "КЛАССЫ ОФОРМЛЕНИЯ: где класс определён в стилях, где использован "
            "в разметке и что расходится. Вызывать при правке интерфейса и шаблонов. "
            "Режим missing возвращает классы, которые используются в разметке, "
            "но НЕ описаны в стилях: страница при этом работает и выглядит "
            "«как-то» за счёт оформления браузера по умолчанию, поэтому ошибка "
            "не проявляется при запуске. Режим unused — описанные, но не "
            "используемые классы."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "имя класса без точки"},
                "mode": {"type": "string", "enum": ["all", "missing", "unused"],
                         "default": "all"},
                "limit": {"type": "integer", "default": 200},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_write_check",
        "description": (
            "СВЕРКА ПЛАНА ЗАПИСИ СО СХЕМОЙ до выполнения запроса. Вызывать перед INSERT/UPDATE:"
            " возвращает отсутствующие колонки с ближайшими существующими именами, "
            "обязательные колонки и первичный ключ. Предотвращает ошибки вроде "
            "«Unknown column» на первом сохранении."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "string", "description": "имя таблицы"},
                "columns": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "колонки, которые собираетесь записать",
                },
                "operation": {
                    "type": "string",
                    "enum": ["insert", "update", "delete"],
                    "default": "insert",
                },
                "values": {
                    "type": "integer",
                    "description": "сколько значений в запросе (ловит Column count doesn't match)",
                },
            },
            "required": ["table"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_usage",
        "description": (
            "Статистика обращений к индексу: сколько вызовов, по каким операциям и "
            "объектам, сколько фактов получено и сколько объёма не пришлось читать "
            "файлами. Возвращает разбивку по агентам (кто именно использовал "
            "RAGRAF) и по семействам агентов. Фильтры agent и agent_kind "
            "позволяют смотреть отдельного агента или всех агентов AutoClaw. "
            "scope=session отвечает на вопрос «видит ли журнал МОИ вызовы»: "
            "в этом режиме заполнено calls_in_session и session_id, а поле "
            "write_failures показывает, сколько записей журнал не смог сохранить. "
            "Нужна для оценки эффекта от использования индекса."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scope": {
                    "type": "string",
                    "enum": ["all", "session", "agent"],
                    "default": "all",
                    "description": (
                        "область сводки: all — весь журнал, session — только эта "
                        "сессия процесса (проверка «журнал видит мои вызовы»), "
                        "agent — только агент этого процесса"
                    ),
                },
                "session_id": {
                    "type": "string",
                    "description": (
                        "конкретная сессия процесса; без него берётся текущая. "
                        "Идентификатор текущей сессии виден в ответе (поле session_id)"
                    ),
                },
                "agent": {
                    "type": "string",
                    "description": (
                        "только этот агент, например AutoClaw, SagaAI "
                        "или MD.Viewer (без параметра — все агенты)"
                    ),
                },
                "agent_kind": {
                    "type": "string",
                    "enum": ["autoclaw", "external", "internal"],
                    "description": (
                        "только это семейство агентов: autoclaw — все агенты "
                        "AutoClaw вместе, external — сторонние, "
                        "internal — служебные проверки"
                    ),
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_freshness",
        "description": (
            "СВЕЖЕСТЬ ИНДЕКСА: совпадает ли контрольная сумма кода с проиндексированной. "
            "Если код менялся после индексации, операция сама выполняет реиндексацию. "
            "Вызывать после правок кода, чтобы убедиться, что факты актуальны."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "force": {"type": "boolean", "default": False,
                          "description": "проверить минуя кэш"}
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_use_project",
        "description": (
            "Выбрать корпус, с которым работает этот сервер: имя разработки из реестра "
            "или путь к каталогу проекта. Нужно, когда один сервер обслуживает несколько "
            "проектов: клиент запускает сервер один раз, а корпус задаётся по задаче. "
            "Ответ подтверждает ревизию и режим выбранного корпуса."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {
                    "type": "string",
                    "description": "имя разработки в реестре (например revoap.com) или путь к каталогу проекта",
                },
            },
            "required": ["project"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_ensure",
        "description": (
            "ПРИВЕСТИ КОРПУС В АКТУАЛЬНОЕ СОСТОЯНИЕ — вызывать ПЕРВЫМ шагом работы. "
            "Сверяет контрольную сумму кода с проиндексированной и при расхождении "
            "пересобирает индекс сам. Без аргумента проверяет корпус, к которому "
            "подключён этот сервер; с аргументом `root` — корпус указанного каталога "
            "(если корпуса нет, он будет создан для каталога, похожего на проект). "
            "Ответ: status = actual | reindexed | created | not_a_project | error."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {
                    "type": "string",
                    "description": "каталог проекта; по умолчанию корень своего корпуса",
                },
                "no_create": {
                    "type": "boolean",
                    "default": False,
                    "description": "не создавать корпус для незнакомого каталога",
                },
                "no_index": {
                    "type": "boolean",
                    "default": False,
                    "description": "только проверить состояние, не индексировать",
                },
                "force": {
                    "type": "boolean",
                    "default": False,
                    "description": "проверить свежесть минуя кэш (сразу после правок)",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_catalog",
        "description": (
            "РЕЕСТР РАЗРАБОТОК: какие проекты индексированы, когда, с какими "
            "контрольными суммами и актуален ли каждый индекс. Показывает, что "
            "разные разработки учитываются раздельно."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "ragraf_route",
        "description": (
            "МАРШРУТ К ЛОКАЛЬНОМУ ИНДЕКСУ: где лежат материалы по запросу и какой "
            "корпус отвечает точнее. Сравнивает реестр разработок и карту "
            "метаданных, называет причину выбора и состояние локального индекса "
            "(ревизия, режим, свежесть). Содержимое файлов НЕ читает и НЕ цитирует: "
            "это ответ «куда идти», а не ответ «что написано». Вызывать перед "
            "search, когда вопрос про другой проект или когда неизвестно, есть ли "
            "для него корпус."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "что ищем: проект, документ, тема"},
                "limit": {"type": "integer", "default": 10},
                "verify": {
                    "type": "boolean",
                    "default": True,
                    "description": "сверить отпечаток рекомендованного корпуса (читает только метаданные)",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_neighbors",
        "description": (
            "СОСЕДНИЕ КОНТУРЫ: есть ли готовая реализация нужной функции в "
            "ДРУГИХ корпусах того же стека. Стек берётся по фактическому "
            "индексу (языки и число файлов), а не по списку в конфиге. "
            "Возвращает соседей с причиной выбора и свежестью, хиты с "
            "корпусом, путём, строкой и ревизией ТОГО корпуса, а также "
            "`skipped` — кого не спросили и почему. Чужие индексы только "
            "читаются и не переиндексируются. Вызывать ПЕРЕД тем, как писать "
            "функцию, у которой может быть готовый аналог в соседнем проекте."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string",
                          "description": "что делает функция: словами или именем"},
                "name": {"type": "string",
                         "description": "имя функции/класса: точное совпадение идёт первым"},
                "limit": {"type": "integer", "default": 20},
                "per_corpus": {"type": "integer", "default": 5},
                "stack": {"type": "string",
                          "description": "языки через запятую вместо измеренных (php,sql)"},
                "min_shared": {"type": "integer", "default": 1},
                "with_text": {"type": "boolean", "default": True},
                "kind": {"type": "string",
                         "description": "вид чанка (symbol, file, db-structure); по умолчанию — всё, кроме слоя баз"},
                "verify": {"type": "boolean", "default": True,
                           "description": "сверить отпечатки входа соседей (только метаданные)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_routes",
        "description": "HTTP-маршруты и точки входа с обработчиками.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}, "limit": {"type": "integer", "default": 200}},
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_live_read",
        "description": (
            "Чтение АКТУАЛЬНОГО файла с указанием, отличается ли он от индекса. "
            "Обязательно, когда drift_report или stale_warnings затронули этот файл."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "start": {"type": "integer"},
                "end": {"type": "integer"},
                "full": {
                    "type": "boolean", "default": False,
                    "description": ("снять потолок бюджета ответа (answer-budget): "
                                    "вернуть результат целиком, budget.truncated=false"),
                },
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_drift_ack",
        "description": (
            "Отметить записи журнала расхождений как учтённые. Записи при этом НЕ удаляются: "
            "история сохраняется."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entry_ids": {"type": "array", "items": {"type": "integer"}},
                "note": {"type": "string"},
            },
            "required": ["entry_ids"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_db_schema",
        "description": (
            "СТРУКТУРА ЖИВЫХ БАЗ ДАННЫХ: базы, таблицы, колонки с типами, "
            "индексы, комментарии. Источник — сама СУБД, а не файлы миграций; "
            "для миграций есть отдельный инструмент ragraf_schema. Расхождение "
            "между ними само по себе находка: оно показывает, что миграции и база "
            "разошлись. Колонки, помеченные как персональные данные, присутствуют "
            "в ответе, но их значения не собирались вовсе."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "string", "description": "только эта таблица"},
                "database": {"type": "string", "description": "только эта база"},
                "limit": {"type": "integer", "default": 200},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_db_table",
        "description": (
            "ОДНА ТАБЛИЦА ПОДРОБНО: колонки с типами, индексы и уникальные "
            "ограничения, ключи, комментарии, связи и список колонок, значения "
            "которых скрыты как персональные данные (с причиной). Вызывать, "
            "когда нужно точно знать устройство таблицы."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "string", "description": "имя таблицы"},
                "database": {"type": "string", "description": "уточнение по базе"},
            },
            "required": ["table"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_db_relations",
        "description": (
            "СВЯЗИ ТАБЛИЦЫ, РАЗДЕЛЁННЫЕ ПО ПРОИСХОЖДЕНИЮ. «stated» — объявлено в "
            "базе внешним ключом, это ФАКТ. «derived» — выведено по имени колонки "
            "(например `user_id` → `users`), это ВЫВОД с достоверностью не выше "
            "0,5, и ссылаться на него как на структуру нельзя. В живых базах "
            "внешние ключи часто не объявлены, поэтому вывод — единственный способ "
            "увидеть связи, и он всегда помечен."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "string", "description": "имя таблицы"},
            },
            "required": ["table"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_db_sample",
        "description": (
            "ПРИМЕР СТРОК ТАБЛИЦЫ: сборный пример, где по каждой колонке взято "
            "первое НЕПУСТОЕ значение из просмотренных строк, плюс домены значений "
            "(статусы, типы) с частотами. Значения колонок, признанных "
            "персональными данными, НЕ СОБИРАЮТСЯ: на их месте пометка «скрыто» — "
            "не считайте такое поле пустым. Пример — СНИМОК на момент индексации: "
            "строки меняются, структура нет."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "string", "description": "имя таблицы"},
                "database": {"type": "string", "description": "уточнение по базе"},
            },
            "required": ["table"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_db_drift",
        "description": (
            "ЧТО ИЗМЕНИЛОСЬ В СТРУКТУРЕ БАЗ между ревизиями: добавленные и "
            "удалённые таблицы, колонки, связи. Сравнивается СТРУКТУРА, а не "
            "данные: изменение строк здесь не показывается намеренно. Если "
            "предыдущая ревизия не найдена, ответ это называет — пустой список "
            "изменений тогда ничего не доказывает."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "previous_rev": {"type": "string",
                                 "description": "с чем сравнивать (по умолчанию — предыдущая ревизия)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_db_cross",
        "description": (
            "СВЕРКА «КОД ↔ БАЗА»: «used_missing» — имя таблицы встречается в коде, "
            "но таблицы НЕТ в базе (признак устаревшего кода или неверного "
            "окружения); «unused» — таблица есть в базе, но код её не касается "
            "(кандидат на удаление). Это статическая сверка по именам: она "
            "показывает, куда смотреть, а не что удалять."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_contract_drift",
        "description": (
            "СВЕРКА ЗАМЫСЛА И КОДА ПО FQN: внешний YAML-манифест проекта "
            "(модули, зависимости, контракты с bind по FQN) сверяется с "
            "вычисленным графом. Находки: module_without_code, "
            "code_without_module (только при strict_code_coverage), unbound_fqn "
            "(метод переименован или удалён), stale_crosslink, "
            "contract_violation (ожидаемая сигнатура или ожидаемые вызовы не "
            "совпали с фактом) и missing_verification. У каждого code-side "
            "расхождения адрес файл:строка, у расхождения на стороне манифеста — "
            "строка манифеста. Манифест пишет сам проект: операция его только "
            "читает и не выдумывает. Нет манифеста — found=false с причиной, это "
            "не ошибка. Сверка статическая: значения во время выполнения не "
            "покрыты, а при capability=degraded проверка вызовов помечена как "
            "неполная."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_path": {
                    "type": "string",
                    "description": "путь к YAML-манифесту (по умолчанию "
                                   "contracts.yaml в корне корпуса)",
                },
                "source": {
                    "type": "string",
                    "enum": ["manifest", "anchors", "both"],
                    "default": "manifest",
                    "description": "откуда берётся замысел: только манифест, "
                                   "только якоря в комментариях или оба (манифест главнее)",
                },
            },
            "additionalProperties": False,
        },
    },
    # --- хранилище секретов: значения под правом и с аудитом ---
    {
        "name": "ragraf_secret_list",
        "description": (
            "Список секретов (ПАРОЛИ, ТОКЕНЫ, КЛЮЧИ, СЕРТИФИКАТЫ, СТРОКИ "
            "ПОДКЛЮЧЕНИЯ): имя, тип, маска, кому доступен, кто и когда добавил. "
            "Значений НЕ возвращает. Показывает только те записи, которые "
            "разрешены этому агенту."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "поиск по имени и метаданным"},
                "kind": {"type": "string", "description": "фильтр по типу"},
                "tag": {"type": "string", "description": "фильтр по метке"},
                "limit": {"type": "integer", "default": 200},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_secret_show",
        "description": (
            "Метаданные одного секрета и МАСКА значения: тип, срок, кто добавил, "
            "сколько раз выдавался. Значения не раскрывает — для значения есть "
            "ragraf_secret_reveal."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_secret_reveal",
        "description": (
            "ВЫДАТЬ ЗНАЧЕНИЕ секрета. Право проверяется по записи (всем / только "
            "перечисленным агентам / только автору) и по общему списку "
            "разрешённых агентов. Каждая выдача и каждый отказ пишутся в аудит. "
            "Требуется причина (reason), если это включено настройкой. "
            "ВАЖНО: значение нельзя печатать в чат без необходимости."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "reason": {"type": "string",
                           "description": "зачем нужно значение (попадает в аудит)"},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_secret_set",
        "description": (
            "СОХРАНИТЬ секрет (пароль, токен, ключ, сертификат, строку "
            "подключения). Значение шифруется на диске; в ответе только маска. "
            "Права: visibility=all (по умолчанию, доступен всем агентам), "
            "listed с agents=[...] (только перечисленным), owner_only. Флаг "
            "captured=true помечает сохранение ВСТРЕЧЕННОГО секрета и требует "
            "включённой настройки secrets_capture_enabled."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "понятное имя: сервис/что"},
                "value": {"type": "string"},
                "kind": {"type": "string", "default": "password"},
                "service": {"type": "string"},
                "label": {"type": "string"},
                "owner": {"type": "string"},
                "note": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
                "project": {"type": "string"},
                "visibility": {"type": "string",
                               "enum": ["all", "listed", "owner_only"]},
                "agents": {"type": "array", "items": {"type": "string"}},
                "expires_at": {"type": "string"},
                "captured": {"type": "boolean"},
            },
            "required": ["name", "value"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_secret_grant",
        "description": (
            "ВЫДАТЬ ДОСТУП к секрету конкретным агентам (agents=[...]) или "
            "сменить режим видимости: all — всем, listed — только перечисленным, "
            "owner_only — только сохранившему. Менять права может автор записи "
            "или локальный администратор."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "agents": {"type": "array", "items": {"type": "string"}},
                "visibility": {"type": "string",
                               "enum": ["all", "listed", "owner_only"]},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_secret_revoke",
        "description": (
            "ЗАБРАТЬ ДОСТУП у конкретных агентов. Если в списке не остаётся "
            "никого, запись переходит в режим owner_only: пустой список "
            "«только перечисленным» читался бы как «никому», и это было бы "
            "неотличимо от ошибки настройки."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "agents": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["name", "agents"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_secret_policy",
        "description": (
            "ПРАВИЛА работы с секретами для этого агента: включено ли "
            "хранилище, надо ли сохранять ВСТРЕЧЕННЫЕ секреты, какова "
            "видимость по умолчанию, какие типы поддерживаются, требуется ли "
            "причина выдачи. Читается перед задачей, где могут встретиться "
            "пароли и ключи."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_secret_delete",
        "description": (
            "УДАЛИТЬ секрет. Требует прав автора записи или локального "
            "администратора. Удаление фиксируется в аудите; значение при этом "
            "не восстанавливается, поэтому перед удалением делается снимок "
            "(secrets export)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_store",
        "description": (
            "Записать факт: короткое знание с ключом, версией и сроком жизни. "
            "Ключ namespace+subject+predicate занимается ОДИН раз: повторная "
            "запись получает отказ fact_exists с текущей версией, а замена — "
            "отдельным fact_replace. Возможность уровня pro (memory-facts); в "
            "сборке без модуля отвечает причиной, а не пустым ответом."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "description": "о чём факт"},
                "predicate": {"type": "string", "description": "что именно утверждается"},
                "value": {"type": "string", "description": "значение факта (до 4000 символов)"},
                "namespace": {"type": "string", "description": "пространство имён, по умолчанию default"},
                "confidence": {"type": "number", "description": "достоверность 0..1"},
                "ttl_days": {"type": "integer", "description": "срок жизни в сутках; 0 — бессрочно; явный переопределяет ttl_class"},
                "ttl_class": {"type": "string",
                              "enum": ["identity", "topic", "stance", "tone", "link", "rule"],
                              "description": "класс срока жизни: identity 0, topic 90, stance 180, tone 14, link 365, rule 0 суток"},
                "tags": {"type": "string", "description": "метки через запятую"},
                "path": {"type": "string", "description": "файл, к которому относится факт"},
                "task": {"type": "string", "description": "задача, в которой факт записан"},
                "source_kind": {"type": "string",
                                "enum": ["stated", "derived", "document", "system"],
                                "description": "вид источника: сказано / выведено / документ / служебное; без него — legacy с предупреждением"},
                "source_ref": {"type": "string",
                               "description": "URL, путь или идентификатор источника (обязателен для stated/document)"},
                "stated_at": {"type": "number", "description": "когда утверждено (unix-время)"},
                "author": {"type": "string", "description": "кто утверждает"},
                "importance": {"type": "integer", "minimum": 1, "maximum": 10,
                               "description": "важность 1..10 для порядка recall (по умолчанию 5)"},
                "reason": {"type": "string",
                           "description": "причина записи; при противоречии >= 0.8 (тот же субъект, близкий предикат, другое значение) обязательна — иначе отказ reason_required"},
                "scope_id": {"type": "string", "description": "область видимости (проект/домен/тенант); без неё — область сессии"},
                "cross_scope": {"type": "string", "description": "причина доступа к чужой области; пишется в аудит"},
            },
            "required": ["subject", "predicate", "value"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_observe",
        "description": (
            "Отметить новое наблюдение факта: N += 1, версия += 1, значение то же. "
            "Правило из одного прогона несёт N=1 и хранится как «одно наблюдение» "
            "(гипотеза, не закон); наблюдение append-only (прежняя версия — в "
            "историю со своим N, строкой в журнал наблюдений), срок жизни не "
            "продлевает. Смена значения — ragraf_fact_replace. Возможность уровня "
            "pro (memory-facts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fact_id": {"type": "string", "description": "идентификатор факта"},
                "source_kind": {
                    "type": "string",
                    "enum": ["stated", "derived", "document", "system"],
                    "description": "вид источника наблюдения (stated/document требуют source_ref)",
                },
                "source_ref": {"type": "string", "description": "URL, путь или идентификатор источника"},
                "stated_at": {"type": "number", "description": "когда наблюдение сделано (unix-время)"},
                "author": {"type": "string", "description": "кто наблюдал"},
                "note": {"type": "string", "description": "заметка наблюдения"},
                "expected_version": {
                    "type": "integer",
                    "description": "версия, на которой основано решение: если факт уже изменился — version_conflict",
                },
                "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
                "cross_scope": {"type": "string", "description": "причина доступа к чужой области"},
            },
            "required": ["fact_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_recall",
        "description": (
            "Прочитать активные факты: свежие первыми, истёкшие скрыты (но "
            "сосчитаны в expired_hidden). Факт — знание АГЕНТА, а не факт "
            "индекса: source=fact. Возможность уровня pro (memory-facts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "подстрока по subject/predicate/значению"},
                "namespace": {"type": "string", "description": "только это пространство имён"},
                "tags": {"type": "string", "description": "метки через запятую (все обязательны)"},
                "include_expired": {"type": "boolean", "description": "показать истёкшие"},
                "include_pending": {"type": "boolean", "description": "показать кандидатов pending (карантин)"},
                "limit": {"type": "integer", "description": "сколько вернуть (до 500)"},
                "order_by": {"type": "string",
                             "enum": ["updated", "confidence", "relevance", "importance"],
                             "default": "updated",
                             "description": "порядок: свежие (по умолчанию), достоверность, релевантность FTS5 или важность"},
                "min_confidence": {"type": "number", "minimum": 0, "maximum": 1,
                                   "description": "порог уверенности 0..1"},
                "as_of": {"type": ["string", "number"],
                          "description": "что действовало на момент: число эпохи или ГГГГ-ММ-ДД"},
                "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
                "cross_scope": {"type": "string", "description": "причина доступа к чужой области"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_recall_many",
        "description": (
            "Прочитать несколько областей раздельными блоками, не смешивая "
            "значения: каждый блок несёт свой scope_id. Чужая область без "
            "cross_scope отвергается scope_violation. Возможность уровня pro "
            "(memory-facts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scopes": {"type": "string", "description": "области через запятую"},
                "query": {"type": "string", "description": "подстрока по subject/predicate/значению"},
                "namespace": {"type": "string", "description": "только это пространство имён"},
                "tags": {"type": "string", "description": "метки через запятую"},
                "include_expired": {"type": "boolean", "description": "показать истёкшие"},
                "include_pending": {"type": "boolean", "description": "показать кандидатов pending"},
                "limit": {"type": "integer", "description": "сколько вернуть в каждом блоке"},
                "order_by": {"type": "string",
                             "enum": ["updated", "confidence", "relevance", "importance"],
                             "default": "updated"},
                "min_confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "as_of": {"type": ["string", "number"]},
                "cross_scope": {"type": "string", "description": "причина доступа к чужим областям"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_approve",
        "description": "Подтвердить кандидата факта: review_state → active, решение в истории. Возможность уровня pro (memory-facts).",
        "inputSchema": {"type": "object", "properties": {
            "fact_id": {"type": "string", "description": "идентификатор факта"},
            "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
            "cross_scope": {"type": "string", "description": "причина доступа к чужой области"}},
            "required": ["fact_id"], "additionalProperties": False},
    },
    {
        "name": "ragraf_fact_reject",
        "description": "Отклонить факт с причиной: review_state → rejected, причина в истории. Возможность уровня pro (memory-facts).",
        "inputSchema": {"type": "object", "properties": {
            "fact_id": {"type": "string", "description": "идентификатор факта"},
            "reason": {"type": "string", "description": "причина отклонения"},
            "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
            "cross_scope": {"type": "string", "description": "причина доступа к чужой области"}},
            "required": ["fact_id", "reason"], "additionalProperties": False},
    },
    {
        "name": "ragraf_fact_consolidate",
        "description": (
            "Принять готовые выводы консолидации фактов: проверить because_of "
            "(существующие активные факты той же области), запрет "
            "самоподтверждения, лимит 1..3 и derived_depth > 1 (только с "
            "подтверждением); dry_run=true — только предложение, иначе запись "
            "ТОЛЬКО в pending. Модель внутри ядра не вызывается. Возможность "
            "уровня pro (memory-facts)."
        ),
        "inputSchema": {"type": "object", "properties": {
            "candidates": {"type": "string",
                           "description": "JSON-список выводов: subject, predicate, value, because_of: [fact_id...]"},
            "dry_run": {"type": "boolean", "default": True},
            "max_outputs": {"type": "integer", "minimum": 1, "maximum": 3,
                            "default": 3},
            "confirm_derived_depth": {"type": "boolean", "default": False},
            "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
            "cross_scope": {"type": "string", "description": "причина доступа к чужой области"}},
            "required": ["candidates"], "additionalProperties": False},
    },
    {
        "name": "ragraf_fact_replace",
        "description": (
            "Заменить значение факта, сохранив прежнюю версию в истории. Без "
            "ttl_days срок жизни не пересчитывается: правка текста не продлевает "
            "жизнь факту. Возможность уровня pro (memory-facts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fact_id": {"type": "string", "description": "идентификатор факта"},
                "value": {"type": "string", "description": "новое значение"},
                "reason": {"type": "string", "description": "почему значение изменилось"},
                "confidence": {"type": "number", "description": "новая достоверность (не указана — не меняется)"},
                "ttl_days": {"type": "integer", "description": "новый срок жизни (не указан — не меняется)"},
                "importance": {"type": "integer", "minimum": 1, "maximum": 10,
                               "description": "новая важность 1..10 (не указана — не меняется)"},
                "expected_version": {
                    "type": "integer",
                    "description": (
                        "версия, на которой основано решение: если факт уже изменился, "
                        "замена не применяется (отказ version_conflict)"
                    ),
                },
                "valid_to": {"type": "string",
                             "description": "ГГГГ-ММ-ДД или число эпохи: когда новое значение перестаёт действовать (пусто — бессрочно)"},
                "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
                "cross_scope": {"type": "string", "description": "причина доступа к чужой области"},
            },
            "required": ["fact_id", "value"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_forget",
        "description": (
            "Мягко удалить факт: надгробие, полная история и причина в журнале "
            "заметок. Строка не удаляется: иначе нечем объяснить, почему факт "
            "менялся. Возможность уровня pro (memory-facts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fact_id": {"type": "string", "description": "идентификатор факта"},
                "reason": {"type": "string", "description": "почему факт больше не верен"},
                "expected_version": {
                    "type": "integer",
                    "description": (
                        "версия, на которой основано решение: если факт уже изменился, "
                        "забвение не применяется (отказ version_conflict)"
                    ),
                },
                "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
                "cross_scope": {"type": "string", "description": "причина доступа к чужой области"},
            },
            "required": ["fact_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_history",
        "description": (
            "История факта: чем он был, когда и по какой причине перестал быть "
            "правдой. Активная версия названа полем active_version. Возможность "
            "уровня pro (memory-facts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fact_id": {"type": "string", "description": "идентификатор факта"},
                "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
                "cross_scope": {"type": "string", "description": "причина доступа к чужой области"},
            },
            "required": ["fact_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_neighbors",
        "description": (
            "Соседи факта по рёбрам about/supersedes в пределах области: узлы "
            "и рёбра (направление, kind, provenance), глубина 1..3. Удалённые, "
            "rejected и pending (без include_pending) узлы скрыты и сосчитаны в "
            "hidden; рёбра не пересекают границу области. Возможность уровня pro "
            "(memory-facts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fact_id": {"type": "string", "description": "идентификатор факта или версии fact_id:vN"},
                "depth": {"type": "integer", "minimum": 1, "maximum": 3,
                          "default": 1, "description": "глубина обхода 1..3"},
                "include_pending": {"type": "boolean", "default": False,
                                    "description": "показать pending-узлы"},
                "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
                "cross_scope": {"type": "string", "description": "причина доступа к чужой области"},
            },
            "required": ["fact_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_asof",
        "description": (
            "Что было верно на момент at: версии фактов, чей интервал действия "
            "[valid_from, valid_to) его накрывал (включая заменённые и забытые "
            "позже — superseded_later/deleted_later). Момент — число эпохи или "
            "ГГГГ-ММ-ДД. Возможность уровня pro (memory-facts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "at": {"type": ["string", "number"],
                       "description": "момент: число эпохи или ГГГГ-ММ-ДД"},
                "namespace": {"type": "string", "description": "фильтр по пространству имён"},
                "subject": {"type": "string", "description": "фильтр по subject"},
                "predicate": {"type": "string", "description": "фильтр по predicate"},
                "limit": {"type": "integer", "description": "предел выдачи (по умолчанию 50)"},
                "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
                "cross_scope": {"type": "string", "description": "причина доступа к чужой области"},
            },
            "required": ["at"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_timeline",
        "description": (
            "Интервалы жизни факта и причины закрытия каждого: активная версия — "
            "valid_to=null, заменённая/забытая — action и reason. Фильтр по "
            "fact_id либо по ключу. Возможность уровня pro (memory-facts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fact_id": {"type": "string", "description": "идентификатор факта"},
                "namespace": {"type": "string", "description": "фильтр по пространству имён"},
                "subject": {"type": "string", "description": "фильтр по subject"},
                "predicate": {"type": "string", "description": "фильтр по predicate"},
                "limit": {"type": "integer", "description": "предел выдачи (по умолчанию 200)"},
                "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
                "cross_scope": {"type": "string", "description": "причина доступа к чужой области"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_supersede",
        "description": (
            "Явная замена факта С ПРИЧИНОЙ и датой окончания действия. Пустой "
            "reason — отказ reason_required; valid_to закрывает интервал нового "
            "значения; в истории прежней версии — reason и superseded_by. "
            "Возможность уровня pro (memory-facts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fact_id": {"type": "string", "description": "идентификатор факта"},
                "value": {"type": "string", "description": "новое значение"},
                "reason": {"type": "string", "description": "почему значение изменилось (обязательно)"},
                "valid_to": {"type": "string",
                             "description": "ГГГГ-ММ-ДД или число эпохи: когда новое значение перестаёт действовать (пусто — бессрочно)"},
                "confidence": {"type": "number", "description": "новая достоверность (не указана — не меняется)"},
                "ttl_days": {"type": "integer", "description": "новый срок жизни (не указан — не меняется)"},
                "importance": {"type": "integer", "minimum": 1, "maximum": 10,
                               "description": "новая важность 1..10 (не указана — не меняется)"},
                "expected_version": {"type": "integer",
                                     "description": "предусловие версии (отказ version_conflict)"},
                "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
                "cross_scope": {"type": "string", "description": "причина доступа к чужой области"},
            },
            "required": ["fact_id", "value", "reason"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_contradictions",
        "description": (
            "Отчёт противоречий: пары активных фактов одного субъекта с близкими "
            "предикатами, разными значениями и уверенностью >= порога; у каждой "
            "пары — провенанс обоих фактов. Возможность уровня pro (memory-facts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string", "description": "фильтр по пространству имён"},
                "subject": {"type": "string", "description": "фильтр по subject"},
                "min_confidence": {"type": "number", "minimum": 0, "maximum": 1,
                                   "description": "порог уверенности (по умолчанию 0.8)"},
                "limit": {"type": "integer", "description": "предел числа пар (по умолчанию 200)"},
                "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
                "cross_scope": {"type": "string", "description": "причина доступа к чужой области"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_export",
        "description": (
            "Экспорт фактов: все строки и версии с источниками (facts + history, "
            "провенанс, интервалы, reason, superseded_by). Фильтры fact_id / "
            "subject / namespace; пусто — вся область сессии. Читающая операция. "
            "Возможность уровня pro (memory-facts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fact_id": {"type": "string", "description": "фильтр по идентификатору факта"},
                "subject": {"type": "string", "description": "фильтр по subject"},
                "namespace": {"type": "string", "description": "фильтр по пространству имён"},
                "scope_id": {"type": "string", "description": "область видимости; без неё — область сессии"},
                "cross_scope": {"type": "string", "description": "причина доступа к чужой области"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_fact_erase",
        "description": (
            "Физически стереть факты, их историю и производные записи (FTS) — "
            "необратимо. Нужны reason, область (fact_id / subject / namespace) "
            "и confirm=true; без confirm — отказ confirmation_required со "
            "счётом. Перед удалением — бэкап в .ragraf/backups/, после — аудит "
            "заметкой (fact_erase). Право — admin. Возможность уровня pro "
            "(memory-facts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fact_id": {"type": "string", "description": "область: один факт"},
                "subject": {"type": "string", "description": "область: все факты субъекта"},
                "namespace": {"type": "string", "description": "область: всё пространство имён"},
                "reason": {"type": "string", "description": "основание стирания (обязательно)"},
                "confirm": {"type": "boolean", "description": "подтверждение необратимого стирания"},
                "scope_id": {"type": "string", "description": "область видимости; без неё — область текущей сессии"},
                "cross_scope": {"type": "string", "description": "причина доступа к чужой области"},
            },
            "required": ["reason"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_source_add",
        "description": "Зарегистрировать внешний источник импорта фактов (file|mbox|imap|chat-export) в области; повторный locator идемпотентен. Возможность уровня pro (memory-facts).",
        "inputSchema": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": ["file", "mbox", "imap", "chat-export"]},
            "locator": {"type": "string"},
            "consent_ref": {"type": "string", "description": "ссылка на согласие/основание"},
            "scope_id": {"type": "string"},
            "cross_scope": {"type": "string"}},
            "required": ["kind", "locator"], "additionalProperties": False},
    },
    {
        "name": "ragraf_source_import",
        "description": "Импортировать источник в pending-кандидаты с source_kind=stated, source_ref и дедупликацией sha256; секреты отсекаются, полный текст в факт не переносится. Возможность уровня pro (memory-facts).",
        "inputSchema": {"type": "object", "properties": {
            "source_id": {"type": "string"},
            "limit": {"type": "integer", "description": "сколько сообщений обработать (0 — все)"},
            "scope_id": {"type": "string"},
            "cross_scope": {"type": "string"}},
            "required": ["source_id"], "additionalProperties": False},
    },
    {
        "name": "ragraf_source_status",
        "description": "Состояние источника импорта или список источников области. Возможность уровня pro (memory-facts).",
        "inputSchema": {"type": "object", "properties": {
            "source_id": {"type": "string"},
            "scope_id": {"type": "string"},
            "cross_scope": {"type": "string"}},
            "additionalProperties": False},
    },
    {
        "name": "ragraf_skill_catalog",
        "description": (
            "Что есть в каталоге навыков корпуса: имя, описание, размер тела и "
            "остаток бюджета инструкций. Цена названа ДО чтения: агент решает, "
            "читать ли тело или сразу справку. Возможность уровня pro "
            "(skills-catalog); в сборке без модуля отвечает причиной."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_skill_load",
        "description": (
            "Тело навыка (SKILL.md) по требованию: постранично, с sha256 и "
            "next_offset=0 в конце. Дорогое чтение целиком не навязывается. "
            "Возможность уровня pro (skills-catalog)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "имя навыка (слаг)"},
                "offset": {"type": "integer", "description": "с какого символа тела читать"},
                "limit": {"type": "integer", "description": "сколько символов отдать; 0 — всё тело"},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_skill_reference",
        "description": (
            "Файл справки навыка (reference/<имя>.md) по требованию: половина "
            "тела навыка, и целиком её читать ради одного раздела не надо. "
            "Путь за пределы каталога навыка отклоняется. Возможность уровня "
            "pro (skills-catalog)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "имя навыка (слаг)"},
                "file": {"type": "string", "description": "имя файла справки вида <имя>.md"},
            },
            "required": ["name", "file"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_skill_sources",
        "description": (
            "Источники навыков: корпус, объявленные харнессы (AutoClaw, DSH, "
            "MultiTool, Claude Code…) и явный каталог. У каждого — корни, "
            "число навыков, публикуемые, пропущенные с причиной. Отвечает на "
            "вопрос «где ещё лежат навыки», чтобы перенос не начинался с "
            "догадки. Возможность community (skills-mcp)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "skill_dir": {"type": "string",
                               "description": "явный каталог навыков (через запятую)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_skill_entry",
        "description": (
            "Запись навыка по SEP-2640: URI skill://<источник>/<имя>/SKILL.md, "
            "дословный frontmatter и полный манифест файлов с sha256 и "
            "размером. Это то же, что отдаёт skills/get, и годится клиенту, "
            "который не умеет расширение навыков. Возможность community "
            "(skills-mcp)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "uri": {"type": "string",
                        "description": "skill://<источник>/<имя>/SKILL.md"},
            },
            "required": ["uri"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_skill_export",
        "description": (
            "Собрать бандл навыков для переноса в другой харнесс: файлы, "
            "инструкции агента, профиль и манифест с хэшами. Каталог по "
            "умолчанию — .ragraf/exchange/<имя>; вне его внутри корпуса "
            "отказ, иначе экспорт меняет сумму корпуса. Тексты сверяются с "
            "хранилищем секретов. Возможность pro (skill-exchange)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle": {"type": "string", "description": "имя бандла (слаг)"},
                "source": {"type": "string",
                           "description": "источники через запятую (corpus, autoclaw…)"},
                "skills": {"type": "string", "description": "имена навыков через запятую"},
                "instructions": {"type": "string",
                                 "description": "файл AGENTS.md для бандла"},
                "out": {"type": "string", "description": "куда собрать бандл"},
                "agent_id": {"type": "string", "description": "идентификатор агента"},
                "agent_name": {"type": "string", "description": "имя агента"},
                "agent_body": {"type": "string", "description": "файл с телом профиля"},
                "skill_dir": {"type": "string", "description": "явный каталог навыков"},
                "http_catalog": {"type": "boolean",
                                 "description": "записать HTTP-каталог рядом с бандлом"},
                "base_url": {"type": "string",
                             "description": "внешний адрес каталога для well-known"},
            },
            "required": ["bundle"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_skill_import",
        "description": (
            "Перенести бандл в харнесс: план изменений, а с dry_run=false — "
            "запись с резервной копией каждого файла и откатом. Форма агента "
            "выбирается по схеме ЦЕЛЕВОЙ сборки (V1 agent / V2 agents), а не "
            "по названию продукта. Возможность pro (skill-exchange)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle": {"type": "string", "description": "каталог бандла"},
                "to": {"type": "string", "description": "харнесс-получатель (slug)"},
                "materialize": {"type": "boolean",
                                "description": "копировать файлы в каталог клиента"},
                "on_conflict": {"type": "string",
                                "description": "skip | overwrite | keep-both"},
                "project": {"type": "boolean",
                            "description": "писать в проектный каталог"},
                "with_agent": {"type": "boolean",
                               "description": "создавать файл агента (по умолчанию да)"},
                "dry_run": {"type": "boolean",
                            "description": "только план (по умолчанию да)"},
            },
            "required": ["bundle", "to"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_skill_verify",
        "description": (
            "Сверить бандл с его манифестом: каждый файл на месте, размер и "
            "sha256 совпадают, отпечаток содержимого тот же. Импорт делает эту "
            "сверку сам и без неё не начинает работу. Возможность pro "
            "(skill-exchange)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle": {"type": "string", "description": "каталог бандла"},
            },
            "required": ["bundle"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_skill_sign",
        "description": (
            "Подписать бандл ключом Ed25519: подпись ложится в манифест, а "
            "skill_verify её проверяет и отказывает при расхождении. Без ключа "
            "— отказ с причиной, а не «подписи нет, но выглядит как подписано». "
            "Возможность enterprise (skill-attestation)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle": {"type": "string", "description": "каталог бандла"},
                "key": {"type": "string",
                        "description": "файл ключа Ed25519 (по умолчанию — ключ аудита)"},
            },
            "required": ["bundle"],
            "additionalProperties": False,
        },
    },
]


# ---------------------------------------------------------------------------
# Классификация инструментов для клиента: `title` и `annotations`.
#
# Зачем. Клиент по протоколу MCP различает «прочитать» и «изменить» ТОЛЬКО по
# полям `annotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`,
# `openWorldHint`). Пока их не было, для клиента все инструменты выглядели
# одинаково, и он не мог построить политику подтверждений: `ragraf_ensure`
# пересобирает индекс (22 с работы и запись ревизии), но снаружи был неотличим
# от `ragraf_search`. Замерено в сессии HARNESS 13.10.2026.
#
# Таблица отдельная, а не поля в каждом описании, по двум причинам:
#   * одно место правки, и весь набор виден сразу — пропущенный инструмент
#     ловится проверкой `_apply_tool_meta`, а не глазами;
#   * описания инструментов менять нельзя (на имена и схемы завязаны правило
#     `AGENTS.md` §6, навык ragraf-core, AutoClaw и SagaAI), а `annotations` —
#     аддитивное поле.
#
# Что означает каждое поле применительно к RAGRAF:
#   * `readOnlyHint` — не меняет ни индекс, ни состояние сервера. Запись
#     телеметрии о самом вызове сюда не считается: это не данные владельца,
#     и её делают все операции одинаково.
#   * `destructiveHint` — ничего не удаляет и не перезаписывает безвозвратно.
#     Такого нет ни у одного инструмента: `ensure` пересобирает индекс из кода,
#     `drift_ack` только помечает записи (журнал append-only).
#   * `idempotentHint` — повтор с теми же аргументами даёт то же состояние.
#   * `openWorldHint` — выходит за пределы индекса: файловая система, сеть
#     (модель эмбеддингов), внешние СУБД.
# ---------------------------------------------------------------------------
_TOOL_META: dict[str, dict[str, Any]] = {
    "ragraf_doc_search": {
        "title": "Поиск по документам с адресом и провенансом",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_doc_asof": {
        "title": "Поиск по документам, действительным на дату, с интервалом и редакцией",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_dependents": {
        "title": "Зависимые факты: что опиралось на утверждение и что пересчитать",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_stale_cascade": {
        "title": "Что пересчитать после изменения входов: каскад по рёбрам "
                 "факт → факт",
        "readOnlyHint": False, "destructiveHint": False,
        "idempotentHint": True, "openWorldHint": False,
    },
    "ragraf_entity_card": {
        "title": "Карточка сущности: кто она, кто над/под ней, кто использует и как",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_entity_neighbors": {
        "title": "Соседи сущности по документному графу, с адресами цитат",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_doc_relations": {
        "title": "Связи документов через общие сущности, с адресами с двух сторон",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_themes": {
        "title": "Темы документного графа: кластеры, участники с адресами, сводки",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_global_overview": {
        "title": "Карта документного графа: состав и главные темы с цитатами",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_doc_search_levels": {
        "title": "Dual-level поиск: чанки с адресами и сущности графа со связями",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_doc_get": {
        "title": "Текст документа по адресу (индекс или диск)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_doc_status": {
        "title": "Состояние документного слоя: статусы и причины",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_doc_ocr": {
        "title": "Состояние OCR: включено ли, есть ли движок",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_doc_crop": {
        "title": "Кроп визуального доказательства: страница PDF, лист Excel, слайд, таблица",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_doc_validate": {
        "title": "Валидатор чанкинга документов",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_index_status": {
        "title": "Состояние индекса: ревизия, полнота, возможности",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_context": {
        "title": "Какой корпус выбран: имя, корень, ревизия, свежесть",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_drift_report": {
        "title": "Журнал расхождений индекса и кода",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_sso_login": {
        "title": "Единый вход: проверка id_token и роли из групп каталога",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
        "openWorldHint": True,
    },
    "ragraf_sso_map_roles": {
        "title": "Отображение групп каталога на роли панели",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_siem_export": {
        "title": "Выгрузка журналов во внешнюю SIEM (только метаданные)",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
        "openWorldHint": True,
    },
    "ragraf_siem_test": {
        "title": "Пробная доставка в приёмник SIEM",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
        "openWorldHint": True,
    },
    "ragraf_license_offline": {
        "title": "Офлайн-лицензия: заявка, выпуск, приёмка, перенос",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
    },
    "ragraf_attest_bundle": {
        "title": "Аттестация поставки: подписанный набор доказательств и его проверка",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
    },
    "ragraf_broker_issue": {
        "title": "Брокер секретов: аренда со сроком и распорядителем",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
        "openWorldHint": False,
    },
    "ragraf_broker_rotate": {
        "title": "Брокер секретов: план и смена значения",
        "readOnlyHint": False, "destructiveHint": True, "idempotentHint": False,
        "openWorldHint": False,
    },
    "ragraf_contract_pin_status": {
        "title": "Пиннинг подписи операций: что подтверждено и что разошлось",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_contract_pin_sample": {
        "title": "Проба поведения: что операция возвращает",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_contract_pin_history": {
        "title": "Журнал смен набора: кто менял, когда и с какого хеша",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_contract_pin_approve": {
        "title": "Подтвердить текущее описание операции (пин на релиз)",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_contract_diff": {
        "title": "Сводка изменений контракта между двумя выпусками",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_preflight": {
        "title": "Цена и границы до старта: время, слепые зоны, готовность",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_quality_suite": {
        "title": "Набор проверок индекса и запись прогона",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_quality_diff": {
        "title": "Расхождения между двумя прогонами качества",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_recheck": {
        "title": "Recheck перед записью: живой файл против ревизии индекса",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_route_question": {
        "title": "Маршрут вопроса: режим, ключи и план операций (с причинами)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_answer": {
        "title": "Ответ модели по контексту с проверкой цитат (без ссылки — отказ)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": False,
        "openWorldHint": True,
    },
    "ragraf_answer_rubric": {
        "title": "Оценка ответа по рубрике: факты, цитаты, отказы (без модели)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_answer_validator_regressions": {
        "title": "Валидатор ответа включён/выключен: исправления и регрессии на одних генерациях",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_graph_coverage": {
        "title": "Покрытие графа кода: извлечено, внешние заглушки, доля разрешённых",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_ranking": {
        "title": "PageRank/PPR по графу кода: с чего начать чтение",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_embedding_drift": {
        "title": "Дрейф индекса и сборки эмбеддера: проба косинуса и паспорт сборки",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_embedder_manifest": {
        "title": "Контракт GGUF/llama.cpp эмбеддера: манифест артефакта и совместимость сборок",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_embedding_contract": {
        "title": "Контракт вывода эмбеддера: pooling, роль-метки, окно, нормализация, эталон",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_communities": {
        "title": "Иерархия сообществ: подсистемы корпуса и отчёты (связи помечены)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_bench_run": {
        "title": "Оценочный прогон: набор вопросов с эталоном против индекса (вердикты без модели)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_quality_pair": {
        "title": "Парный прогон по фиксированным кейсам (регрессия видна сразу)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_quality_trace": {
        "title": "Трасса подтверждённого сбоя: запись, список и повтор",
        "readOnlyHint": False, "destructiveHint": False,
        "idempotentHint": True, "openWorldHint": False,
    },
    "ragraf_quality_prune": {
        "title": "Прореживание журнала прогонов качества (с копией и подтверждением)",
        "readOnlyHint": False, "destructiveHint": True, "idempotentHint": False,
    },
    "ragraf_invariant_pin": {
        "title": "Записать инвариант: утверждение, проба и происхождение",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
    },
    "ragraf_invariant_release": {
        "title": "Первая часть снятия: ограничение убрано из системы",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
    },
    "ragraf_invariant_unpin": {
        "title": "Вторая часть снятия: убрать из набора только при доказанном отсутствии",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
    },
    "ragraf_invariant_list": {
        "title": "Набор инвариантов: активные, снятые, последний вердикт",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_invariant_verify": {
        "title": "Перепроверить весь набор по текущему состоянию",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_invariant_mutation": {
        "title": "Мутация под охраной: снимок области, проверка, откат всей области",
        "readOnlyHint": False, "destructiveHint": True, "idempotentHint": False,
    },
    "ragraf_grep": {
        "title": "Исчерпывающий перебор по тексту индекса",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_search": {
        "title": "Гибридный поиск по коду и документации",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_search_multi": {
        "title": "Поиск по нескольким запросам с группировкой копий",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_search_corpora": {
        "title": "Поиск по нескольким корпусам (RRF, бюджет, чужая ревизия)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_corpora_map": {
        "title": "Карта корпусов: ревизия, файлы, идёт ли индексация (дёшево)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_duplicates": {
        "title": "Группы копий файлов и доказательство активности",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_entrypoints": {
        "title": "Точки входа и достижимость файлов",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_dead_code": {
        "title": "Файлы и подпрограммы без ссылок",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_symbol": {
        "title": "Найти символ по имени или полному имени",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_references": {
        "title": "Все места использования символа",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_callers": {
        "title": "Кто вызывает символ",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_edge_evidence": {
        "title": "Рёбра символа и чем они подтверждены",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_diff": {
        "title": "Что изменилось между ревизиями индекса",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_note": {
        "title": "Записать заметку о решении (знание между сессиями)",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
    },
    "ragraf_compact": {
        "title": "Политика хранения: план уборки и (по запросу) уборка",
        "readOnlyHint": False, "destructiveHint": True, "idempotentHint": True,
    },
    "ragraf_excludes": {
        "title": "Профиль шумных каталогов: что исключается и чего это стоит",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_notes": {
        "title": "Прочитать заметки о решениях",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_task_stats": {
        "title": "Отчёт по задаче: обращения к индексу и решения гейта",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_task": {
        "title": "Назвать текущую задачу (RAGRAF_TASK)",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
    },
    "ragraf_callees": {
        "title": "Кого вызывает символ",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_impact": {
        "title": "Что затронет правка символа или таблицы",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_slice": {
        "title": "Структурный срез вокруг символа (без тел функций)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_code": {
        "title": "Тела символов по явному запросу",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_repo_map": {
        "title": "Карта репозитория в заданном бюджете токенов",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_schema": {
        "title": "Схема БД из миграций",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_table_usage": {
        "title": "Кто читает и кто пишет таблицу БД",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_policy_trace": {
        "title": "Трассировка решений о правах",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_routes": {
        "title": "HTTP-маршруты и обработчики",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_class_usage": {
        "title": "Классы оформления: определение, применение, расхождения",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_db_schema": {
        "title": "Схема живой базы данных",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": True,
    },
    "ragraf_db_table": {
        "title": "Описание живой таблицы: колонки, ключи, связи",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": True,
    },
    "ragraf_db_relations": {
        "title": "Связи живой таблицы (stated и derived)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": True,
    },
    "ragraf_db_sample": {
        "title": "Пример строк живой таблицы без персональных данных",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": True,
    },
    "ragraf_db_drift": {
        "title": "Изменения структуры живых баз между ревизиями",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": True,
    },
    "ragraf_db_cross": {
        "title": "Сверка «код ↔ база»: какие таблицы упоминает код",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": True,
    },
    "ragraf_contract_drift": {
        "title": "Сверка замысла и кода по FQN: модули, контракты, дрейф",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": True,
    },
    "ragraf_write_check": {
        "title": "Сверка плана записи со схемой (до SQL)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_usage": {
        "title": "Статистика обращений к индексу",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    # Свежесть может запустить переиндексацию — это не только чтение.
    "ragraf_freshness": {
        "title": "Свежесть индекса (может пересобрать его)",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": True,
    },
    "ragraf_route": {
        "title": "Маршрут к локальному индексу: где лежит и что отвечает",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": True,
    },
    "ragraf_neighbors": {
        "title": "Соседние контуры: готовая реализация того же стека",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": True,
    },
    "ragraf_catalog": {
        "title": "Реестр разработок: какие проекты проиндексированы",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    # Переключение корпуса меняет состояние СЕРВЕРА, а не диска.
    "ragraf_use_project": {
        "title": "Выбрать корпус для этого сервера",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_ensure": {
        "title": "Привести корпус в актуальное состояние (пересобрать индекс)",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": True,
    },
    "ragraf_live_read": {
        "title": "Прочитать актуальный файл и сравнить с индексом",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": True,
    },
    "ragraf_drift_ack": {
        "title": "Отметить записи журнала расхождений учтёнными",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
    },    # Хранилище секретов. `secret_reveal` — чтение по смыслу, но именно оно
    # выдаёт значение, поэтому `idempotentHint` ложен: каждый вызов меняет
    # счётчик и журнал.
    "ragraf_secret_list": {
        "title": "Список секретов (значений не отдаёт)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_secret_show": {
        "title": "Метаданные секрета и маска значения",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_secret_reveal": {
        "title": "Выдать значение секрета (право + аудит)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": False,
        "openWorldHint": False,
    },
    "ragraf_secret_set": {
        "title": "Сохранить секрет (шифрование на диске)",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_secret_grant": {
        "title": "Выдать доступ к секрету агентам",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_secret_revoke": {
        "title": "Забрать доступ к секрету у агентов",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_secret_delete": {
        "title": "Удалить секрет",
        "readOnlyHint": False, "destructiveHint": True, "idempotentHint": False,
    },
    "ragraf_secret_policy": {
        "title": "Правила работы с секретами для агента",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_fact_store": {
        "title": "Память фактов: записать факт с ключом и сроком жизни",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
        "openWorldHint": False,
    },
    "ragraf_fact_recall": {
        "title": "Память фактов: прочитать активные факты",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_fact_recall_many": {
        "title": "Память фактов: несколько областей раздельными блоками",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_fact_approve": {
        "title": "Память фактов: подтвердить кандидата (active)",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_fact_reject": {
        "title": "Память фактов: отклонить факт с причиной (rejected)",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_fact_consolidate": {
        "title": "Память фактов: принять выводы консолидации в pending (без модели в ядре)",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
        "openWorldHint": False,
    },
    "ragraf_fact_observe": {
        "title": "Память фактов: наблюдение факта (N += 1, версия += 1)",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
        "openWorldHint": False,
    },
    "ragraf_fact_replace": {
        "title": "Память фактов: заменить значение, сохранив версию",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
        "openWorldHint": False,
    },
    "ragraf_fact_forget": {
        "title": "Память фактов: забыть факт (надгробие и история)",
        "readOnlyHint": False, "destructiveHint": True, "idempotentHint": False,
        "openWorldHint": False,
    },
    "ragraf_fact_history": {
        "title": "Память фактов: история версий факта",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_fact_neighbors": {
        "title": "Память фактов: соседи по about и supersedes",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_fact_asof": {
        "title": "Память фактов: что было верно на момент",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_fact_timeline": {
        "title": "Память фактов: интервалы и причины закрытия",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_fact_supersede": {
        "title": "Память фактов: замена с причиной и датой окончания",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
        "openWorldHint": False,
    },
    "ragraf_fact_contradictions": {
        "title": "Память фактов: отчёт противоречий",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_fact_export": {
        "title": "Память фактов: экспорт версий и источников",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_fact_erase": {
        "title": "Память фактов: физическое стирание с бэкапом и аудитом",
        "readOnlyHint": False, "destructiveHint": True, "idempotentHint": False,
        "openWorldHint": False,
    },
    "ragraf_source_add": {
        "title": "Импорт фактов: зарегистрировать источник",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_source_import": {
        "title": "Импорт фактов: создать pending-кандидатов",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_source_status": {
        "title": "Импорт фактов: состояние источников",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_skill_catalog": {
        "title": "Каталог навыков: что есть и сколько это стоит",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_skill_load": {
        "title": "Каталог навыков: тело навыка по требованию",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_skill_reference": {
        "title": "Каталог навыков: файл справки по требованию",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_skill_sources": {
        "title": "Навыки: где они есть (корпус и харнессы)",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_skill_entry": {
        "title": "Навыки: запись навыка с манифестом файлов",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_skill_export": {
        "title": "Навыки: собрать бандл для другого харнесса",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_skill_import": {
        "title": "Навыки: перенести бандл в харнесс",
        "readOnlyHint": False, "destructiveHint": True, "idempotentHint": False,
        "openWorldHint": False,
    },
    "ragraf_skill_verify": {
        "title": "Навыки: сверить бандл с манифестом",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
        "openWorldHint": False,
    },
    "ragraf_skill_sign": {
        "title": "Навыки: подписать бандл ключом Ed25519",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
        "openWorldHint": False,
    },

}


# Схема машинного ответа (`structuredContent`). Она общая для всех операций,
# потому что конверт ответа у них один — это контракт проекта, а не совпадение:
# `op`, `index_rev`, `capability`, `provenance`, `found`, `freshness`,
# `stale_warnings`, `drift`, `corpus`, `result`. Поле `result` намеренно без
# ограничений: у каждой операции своя форма, и описывать её в одном месте
# значило бы обещать больше, чем проверяется.
#
# Зачем это нужно. До сих пор ответ уходил ОДНИМ текстовым блоком (JSON плюс
# шапка), и клиент не мог ничего проверить машиной: ни наличие `stale`, ни
# `capability`. Теперь тот же объект приходит ещё и как `structuredContent`.
#
# Ограничение клиента HARNESS, измеренное по его коду: он принимает схему
# только после своей проверки (`assertSupportedJsonSchema`), иначе молча
# отбрасывает её; а модель всё равно видит ТОЛЬКО текстовые блоки
# (`extractText` склеивает блоки `text`). Поэтому схема намеренно простая —
# без объединений типов вида `["string","null"]`, — а факты по-прежнему
# обязаны лежать в `content[].text`.
_OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "op": {"type": "string"},
        "index_rev": {},
        "capability": {"type": "string"},
        "provenance": {"type": "string"},
        "found": {"type": "boolean"},
        "result": {},
        "freshness": {},
        "drift": {},
        "stale_warnings": {"type": "array"},
        "corpus": {"type": "object"},
        "error": {},
        "brief": {"type": "boolean"},
    },
    "required": ["op"],
    "additionalProperties": True,
}

# Общий аргумент всех инструментов: убрать служебную часть ответа.
# `brief` НЕ трогает факты (ссылки `path:line`, найденные символы, строки схемы):
# он убирает книжку учёта — суммы, подробности журнала расхождений, длинные
# хвосты предупреждений. Размер ответа ограничивается не «на глаз», а тем, что
# именно выброшено: список выброшенного виден в поле `brief_omitted`.
_BRIEF_PROP: dict[str, Any] = {
    "type": "boolean",
    "default": False,
    "description": (
        "краткий ответ: убрать служебные поля (суммы контрольных сумм, "
        "подробности журнала расхождений, хвост предупреждений), не трогая "
        "факты. Что именно убрано — перечислено в поле brief_omitted"
    ),
}


def _apply_tool_meta() -> list[str]:
    """Проставить `title`, `annotations`, `outputSchema` и аргумент `brief`.

    Возвращает имена инструментов, оставшихся без классификации. Молча отдать
    инструмент без `annotations` нельзя: клиент тогда не отличит запись от
    чтения, а это ровно тот дефект, ради которого таблица заведена. Поэтому
    неполнота видна и в stderr, и в отпечатке сборки (проверка чекера).
    """
    missing: list[str] = []
    for tool in TOOLS:
        name = str(tool.get("name"))
        meta = _TOOL_META.get(name)
        if meta is None:
            missing.append(name)
            tool.setdefault("title", name)
            tool["annotations"] = {}
        else:
            tool["title"] = meta["title"]
            tool["annotations"] = {
                key: meta[key]
                for key in ("readOnlyHint", "destructiveHint", "idempotentHint",
                            "openWorldHint")
                if key in meta
            }
        # Схема вывода и режим `brief` — общие для всех инструментов, поэтому
        # проставляются здесь, а не в тридцати описаниях: расхождение между
        # описаниями и кодом ловится проверкой, а не глазами.
        tool["outputSchema"] = _OUTPUT_SCHEMA
        props = tool.get("inputSchema", {}).get("properties")
        if isinstance(props, dict):
            props.setdefault("brief", dict(_BRIEF_PROP))
    return missing


UNCLASSIFIED_TOOLS = _apply_tool_meta()


def build_fingerprint() -> str:
    """Короткий отпечаток СБОРКИ сервера: содержимое ВСЕГО пакета + версия.

    Зачем. Измеренное расхождение: в исходнике 30 инструментов, а клиент показал
    24 — живой процесс MCP был старше правки кода, и увидеть это было нечем:
    `serverInfo` нёс только `version` пакета, одинаковую у всех сборок.

    Замер 06.11.2026 показал, что одного файла мало: правки в `watch.py`,
    `catalog.py`, `ensure.py` живой сервер не замечал, потому что отпечаток
    считался по `mcp_server.py`. Теперь в него входят ВСЕ модули пакета, а
    `code_drift()` сравнивает отпечаток живого процесса с диском.

    Считается по СОДЕРЖИМОМУ файлов, а не по времени правки: время меняется при
    копировании и не меняется при откате, а содержимое — всегда.
    """
    digest = hashlib.sha256()
    digest.update(__version__.encode("utf-8"))
    package = Path(__file__).resolve().parent
    sources = sorted(package.rglob("*.py"))
    if not sources:
        # Файлы недоступны (запуск без исходников): отпечаток остаётся
        # отпечатком версии, а не выдумкой.
        digest.update(b"no-source")
        return digest.hexdigest()[:12]
    for path in sources:
        try:
            digest.update(path.name.encode("utf-8"))
            digest.update(path.read_bytes())
        except OSError:
            digest.update(b"unreadable")
    return digest.hexdigest()[:12]


def _note_contact(agent: str, method: str, tool: str = "",
                  client: str = "") -> None:
    """Записать след обращения клиента.

    `client` — имя из `clientInfo` запроса `initialize`: оно важнее
    параметра запуска, потому что HTTP-сервис поднимается с
    `--agent AutoClaw`.

    Панель показывает по этим следам состояние подключения: сервис поднят, но
    обращений нет (жёлтое), обращение было (зелёное). Сбой учёта не должен
    ломать сервер — поэтому исключение гасится здесь, а не в обработчике.
    """
    try:
        contact_mod.record(agent, method, tool, client_name=client)
    except Exception:
        pass


def _config_stamp(path: str | None) -> tuple[int, int] | None:
    """Отпечаток файла конфигурации: время правки и размер.

    Нужен долгоживущему процессу (MCP): по такому отпечатку видно, что файл
    правили после запуска. Не читаем файл целиком и не считаем хеш: цена
    такой проверки — один `stat`, а выигрыш — правка исключений и порогов
    начинает действовать без перезапуска сервера (замер 05.11.2026: без неё
    переиндексация от сервера дала 979 файлов вместо 927).
    """
    if not path:
        return None
    try:
        info = os.stat(path)
    except OSError:
        return None
    return (int(info.st_mtime_ns), int(info.st_size))


def pin_break_reason(exc: BaseException) -> str:
    """Причина поломки контракта по исключению вызова. Пусто — не про аргументы.

    Список закрытый (`pin.BREAK_REASONS`) и короткий: `TypeError` — вызов не
    сошёлся по составу аргументов (лишний, недостающий, не тот тип),
    `KeyError` — обработчик не нашёл переданного ключа. Всё прочее (нет индекса,
    сбой хранилища, ошибка внутри операции) — НЕ повод писать в журнал
    контракта: там ищут расхождение описания, а не любой сбой.

    Граница названа прямо: `TypeError` из недр операции тоже сюда попадёт.
    Он станет событием только после расхождения и только один раз, а в `detail`
    уйдёт текст исключения — поэтому ошибка видна, а не замаскирована.
    """
    if isinstance(exc, (TypeError, KeyError)):
        return "bad_arguments"
    return ""


class McpServer:
    """Обработчик JSON-RPC: чтение строк из stdin, запись ответов в stdout.

    Учёт агента. Сервер должен отвечать на вопрос владельца «какой агент
    использовал RAGRAF». Имя берётся из двух источников, в порядке
    надёжности:

      1. параметр запуска `--agent` (и `--agent-kind`) — задаёт владелец
         в конфигурации MCP, и он же может дать понятное имя;
      2. поле `clientInfo.name` из запроса `initialize` — по протоколу MCP
         клиент обязан себя назвать.

    Раньше не использовалось НИ ОДНО из них: фасад создавался без указания
    себя, и все вызовы агентов попадали в журнал как `unknown` (замер:
    113 из 138 вызовов в корпусе z). Из-за этого фильтрация статистики
    по агенту была невозможна.
    """

    def __init__(self, config_path: str | None, agent: str = "unknown",
                 agent_kind: str = "unknown",
                 access_label: str = "",
                 corpus_source: str = "",
                 watch: bool = True,
                 access_scopes: list[str] | None = None) -> None:
        self.config_path = config_path
        self.cfg: ProjectConfig | None = None
        # Отпечаток файла конфигурации: по нему видно, что конфиг правили
        # после запуска, и кэш перечитывается (см. `config()`).
        self._cfg_stamp: tuple[int, int] | None = None
        self._facade: Facade | None = None
        # Выбор корпуса НА ОДИН ВЫЗОВ (этап 1 много-корпусного режима).
        # `corpus`/`corpora`/`context` в аргументах операции чтения не меняют
        # сессионный выбор (инвариант 1 задания: никакого молчаливого
        # переключения): значение живёт ровно на время обработчика и само
        # называет источник выбора в ответе.
        self._call_corpus: contextvars.ContextVar[dict | None] = (
            contextvars.ContextVar("ragraf_call_corpus", default=None)
        )
        self._pool: FacadePool | None = None
        # Вывод протокола общий на все рабочие потоки (этап 4): без замка две
        # строки JSON могли переплестись внутри одной записи.
        self._send_lock = threading.Lock()
        # Сколько потоков обслуживают запросы. 4 — умолчание: больше OpenClaw
        # не присылает одновременно, а меньше — длинный fan-out блокировал бы
        # быстрые вызовы.
        try:
            self.dispatcher_workers = max(
                1, min(8, int(os.environ.get("RAGRAF_MCP_WORKERS", "4") or 4)))
        except ValueError:
            self.dispatcher_workers = 4
        # Имя из параметров запуска: считается приоритетным, потому что
        # задано владельцем явно и не зависит от клиента.
        self.agent_arg = (agent or "").strip() or "unknown"
        self.agent_kind_arg = (agent_kind or "").strip() or "unknown"
        # ACCESS-LABEL-PATCH: метка выданного доступа. Пусто — вызов без доступа
        # (локальный CLI, тесты). Значение доступа здесь НЕ хранится:
        # серверу нужна только метка для статистики.
        self.access_label = (access_label or "").strip()
        # Уровни выданного доступа (этап 14). `None` — уровень не объявлен:
        # так приходит локальный stdio-вызов, CLI и тесты, и для них проверка
        # прав не применяется (они и так работают от владельца). Пустой список
        # — объявлен и пуст: это отказ на любом уровне.
        self.access_scopes: list[str] | None = (
            None if access_scopes is None else [str(s) for s in access_scopes])
        # Метка задачи (P0-4): `RAGRAF_TASK` выставляет вызывающий агент на ход
        # работы. Без неё журнал обращений не отвечает на вопрос «на какую
        # задачу ушёл индекс» — все записи из HARNESS шли как «(без задачи)».
        # Читается при создании сервера: переменная окружения — свойство
        # ПРОЦЕССА (как и метка доступа), а не отдельного вызова.
        self.task = (os.environ.get("RAGRAF_TASK") or "").strip()
        # Имя, полученное от клиента в initialize.
        self.agent_client = "unknown"
        self.agent_kind_client = "unknown"
        # Откуда взялся корпус (B1): "arg" — задан владельцем в конфигурации
        # клиента, "auto" — найден по рабочему каталогу процесса, "none" — не
        # выбран вовсе. Это НЕ украшение ответа: конфигурация MCP-клиента задаёт
        # рабочий каталог дочернего процесса (`cwd`), поэтому при "auto" сервер
        # видит каталог СВОЕГО процесса, а не проект сессии. Замерено в HARNESS:
        # `cwd: RAGRAF`, а задача была о другом проекте — факты о
        # чужом корпусе приходили молча. Теперь источник корпуса виден в каждом
        # ответе, а неподтверждённый корпус называется явно.
        self.corpus_source = (
            (corpus_source or "").strip()
            or ("arg" if (config_path or "").strip() else "none")
        )
        # Имя разработки в реестре для выбранного корпуса: считается один раз
        # (это чтение реестра), а нужно в каждом ответе.
        self._category_cache: str | None = None
        # Сторож свежести в фасаде. True — рабочее поведение: перед работой
        # сверяются суммы и при расхождении индекс пересобирается. False нужен
        # проверкам, которые обязаны быть воспроизводимыми и не запускать
        # индексацию (она занимает десятки секунд и пишет ревизию).
        self.watch_enabled = bool(watch)
        # Корни (roots), если клиент их пришлёт. HARNESS объявляет
        # `capabilities: {}`, поэтому сейчас их не бывает; читать их всё равно
        # надо — клиент, который их отдаёт, решает B1 сам, без угадывания.
        self.roots: list[str] = []
        self.corpus_mismatch: list[str] = []
        # Отпечаток сборки: различить устаревший живой процесс и текущий файл.
        self.build = build_fingerprint()
        # Фоновая переиндексация: идентификатор запроса, отменившего её, и
        # признак того, что отмена запрошена. Нужны для `notifications/cancelled`.
        self._cancelled_reindex: str = ""

    # ---------------- состояние ----------------

    @property
    def agent(self) -> str:
        """Действующее имя агента: параметр запуска важнее clientInfo."""
        if self.agent_arg != "unknown":
            return self.agent_arg
        return self.agent_client

    @property
    def agent_kind(self) -> str:
        """Действующее семейство агента.

        Если владелец не задал явно, семейство ВЫВОДИТСЯ из имени:
        клиенты AutoClaw содержат в clientInfo имя платформы, а всё прочее
        считается внешним агентом. Это нужно, чтобы общая статистика
        «все агенты AutoClaw» работала без ручной настройки каждого клиента.
        """
        if self.agent_kind_arg != "unknown":
            return self.agent_kind_arg
        if self.agent_kind_client != "unknown":
            return self.agent_kind_client
        name = self.agent.lower()
        if "autoclaw" in name or "autoclaw" in name.replace("-", ""):
            return "autoclaw"
        if name == "unknown":
            return "unknown"
        return "external"

    def note_client(self, params: dict) -> None:
        """Запомнить, кто представился в initialize.

        Разбор терпимый: поля может не быть, оно может быть не строкой,
        а имя бывает вида `AutoClaw/2.0` или `autoclaw-desktop`.
        Приводится к короткому виду: отбрасывается всё после разделителя
        версии и лишние пробелы.
        """
        info = params.get("clientInfo")
        if not isinstance(info, dict):
            return
        raw = info.get("name")
        if not isinstance(raw, str) or not raw.strip():
            return
        name = raw.strip()
        # Отбрасывается только хвост ВЕРСИИ: `AutoClaw/1.2.3` → `AutoClaw`.
        #
        # По дефису и пробелу резать НЕЛЬЗЯ: первая версия делала это и
        # превращала `autoclaw-desktop` в `autoclaw`, а `Claude Desktop`
        # в `Claude` — то есть теряла часть имени клиента, по которой
        # владелец мог хотеть различать агентов.
        short = name.split("/", 1)[0].strip()
        self.agent_client = short or "unknown"

    def _reset_facade(self) -> None:
        """Забыть текущий фасад (закрыв его), чтобы следующий вызов создал новый.

        Нужно и при смене корпуса, и после реиндексации: фасад держит дескриптор
        файла графа и кэш ревизии, поэтому без пересоздания следующие операции
        отдавали бы факты прежней ревизии — тот самый дефект, ради которого
        заведён сторож.
        """
        try:
            if self._facade is not None:
                self._facade.close()
                self._facade = None
            # Фасады живут в пуле ПО ПОТОКАМ, поэтому «забыть» надо не только
            # свой: свой отпускаем явно, а остальные потоки получат новый сами
            # (ключ пула — путь конфига, а его сменил set_project).
            if self._pool is not None and self.config_path:
                self._pool.release(str(self.config_path))
        except Exception:  # noqa: BLE001 — закрытие не должно мешать ответу
            pass
        # Имя разработки для поля `corpus` берётся из реестра и относится к
        # прежнему корпусу — после смены его надо посчитать заново.
        self._category_cache = None

    def set_project(self, config_path: str) -> dict:
        """Переключить сервер на другой корпус, возвратив состояние нового.

        Зачем. У клиента может быть ОДИН долгоживущий процесс сервера на все
        проекты (так делает DeepSeek Harness для профиля): тогда корпус
        выбирается по задаче, а не при запуске. Смена обязана быть видимой:
        в ответе идёт фактическая ревизия и режим нового корпуса — иначе
        агент работал бы по фактам прежнего и не знал об этом.
        """
        self._reset_facade()
        self.config_path = config_path
        self.cfg = None
        # Корпус выбран ЯВНО — это подтверждение, а не догадка по рабочему
        # каталогу процесса (B1). Именно после этого ответы перестают быть
        # «фактами о чужом проекте»: агент назвал проект сам.
        self.corpus_source = "use_project"
        self._category_cache = None
        self._note_corpus_mismatch()
        # Фасад создаётся ленивым свойством уже на новом конфиге; свежесть
        # считается принудительно, чтобы не отдать факты по старому кэшу.
        #
        # Переиндексация здесь НЕ запускается, и это решение, а не мелочь.
        # Замер 28.10.2026 (задание И42): после честного выбора активной
        # ревизии вызов `use_project revoap.com` увидел реальное отставание
        # корпуса на 1 ГБ и запустил его пересборку — четыре прерванных
        # ревизии и таймаут вместо ответа. Переключение корпуса — чтение;
        # пересборка ЧУЖОГО корпуса решение владельца, а не следствие
        # запроса. Отставание при этом названо в ответе, а не скрыто.
        env = self.facade().op_freshness(force=True, auto_reindex=False)
        status = self.facade().op_index_status()
        data = dict(status.get("result") or {})
        data["config"] = config_path
        freshness = dict(env.get("result") or {})
        if freshness.get("stale"):
            # Причина названа явно: иначе агент видел бы «отстал» и не знал,
            # что пересборка не идёт по решению, а не по забывчивости.
            freshness["reindex_skipped"] = (
                "переключение корпуса не запускает переиндексацию: "
                "пересборка этого корпуса — решение владельца"
            )
        data["freshness"] = freshness
        return data

    def config(self) -> ProjectConfig:
        """Конфигурация корпуса; перечитывается, если файл изменился.

        ЗАЧЕМ ПРОВЕРКА. Процесс MCP живёт часами, а `config/<корпус>.yaml`
        правит человек или агент — исключения, пороги, режим CPG. Кэш без
        проверки означал, что правка не действует до перезапуска сервера.
        Замер 05.11.2026: после исключения `**/config/*.yaml` из корпуса RAGRAF
        переиндексация, запущенная ЭТИМ сервером, построила ревизию с ПРЕЖНИМ
        списком — 979 файлов вместо 927, и активной стала ревизия,
        противоречащая файлу конфигурации. Цена проверки — один `stat`, как у
        `rev_info` (`facade.rev_info`), а не полная перечитка на каждый вызов.
        """
        if self.cfg is None:
            if not self.config_path:
                raise ConfigError(
                    "корпус не выбран. Вызовите ragraf_use_project с именем разработки "
                    "(список даёт ragraf_catalog) или с путём к каталогу проекта."
                )
            self.cfg = load_config(self.config_path)
            self._cfg_stamp = _config_stamp(self.config_path)
            return self.cfg
        if _config_stamp(self.config_path) != self._cfg_stamp:
            # Конфигурацию сменили на диске: фасад держит ПРЕЖНЮЮ, поэтому он
            # сбрасывается вместе с кэшем — иначе исключения и пороги были бы
            # старыми в одном месте и новыми в другом.
            self.log(f"конфигурация изменена на диске, перечитываю: {self.config_path}")
            self._reset_facade()
            self.cfg = load_config(self.config_path)
            self._cfg_stamp = _config_stamp(self.config_path)
        return self.cfg

    @property
    def pool(self) -> FacadePool:
        """Пул фасадов: один на процесс, фасад — во владении создавшего потока.

        Зачем не `self.facade()` на каждый корпус: открытие фасада стоит
        6–20 мс и +3 МБ, а закрывать его сразу нельзя — поиск требует
        прогретых соединений и кэшей. Пул держит открытые и закрывает
        просроченные (`sweep`).
        """
        if self._pool is None:
            self._pool = FacadePool(
                tool="mcp", agent=self.agent, agent_kind=self.agent_kind,
                task=self.task, token_label=self.access_label,
                watch=self.watch_enabled,
            )
        return self._pool

    def facade(self) -> Facade:
        # Корпус, названный в аргументах вызова, сильнее сессионного: он живёт
        # ровно на время обработчика и сессию не меняет.
        selected = self._call_corpus.get()
        if selected is not None:
            return selected["facade"]
        # Фасад берётся из ПУЛА, а не из одного поля: запросы обслуживаются
        # несколькими потоками (этап 4), а `sqlite` не разрешает пользоваться
        # соединением из чужого потока. Пул отдаёт фасад потоку-владельцу, и
        # один и тот же поток получает тот же объект на повторный вызов.
        self.config()  # бросит ConfigError, если корпус не выбран
        return self.pool.facade(str(self.config_path))

    def close(self) -> None:
        if self._facade is not None:
            self._facade.close()
            self._facade = None
        if self._pool is not None:
            self._pool.close_all()
            self._pool = None

    # ---------------- транспорт ----------------

    def send(self, message: dict) -> None:
        with self._send_lock:
            sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
            sys.stdout.flush()

    def log(self, text: str) -> None:
        """Диагностика идёт в stderr: stdout занят протоколом."""
        sys.stderr.write(f"[ragraf-mcp] {text}\n")
        sys.stderr.flush()

    def run(self) -> int:
        """Цикл чтения: запросы обслуживаются ПУЛОМ потоков (этап 4).

        Почему не по очереди. Протокол разрешает отвечать не в порядке
        запросов: ответ несёт `id`. Последовательный цикл заставлял КАЖДЫЙ
        быстрый вызов (`symbol`) ждать длинный fan-out по сотне корпусов —
        замер задания: второй вызов ждал до 4 с. Здесь чтение stdin остаётся
        одним, а обработка идёт в рабочих потоках, и ответ уходит по готовности
        под замком вывода.
        """
        from concurrent.futures import ThreadPoolExecutor

        self.log(f"запуск, версия {__version__}, проект {self.config_path}")
        executor = ThreadPoolExecutor(max_workers=self.dispatcher_workers,
                                      thread_name_prefix="ragraf-mcp-req")

        def serve(request: dict) -> None:
            try:
                response = self.handle(request)
            except Exception as exc:  # noqa: BLE001 — сбой одного запроса не рушит цикл
                self.log(f"ошибка обработки: {type(exc).__name__}: {exc}")
                return
            if response is not None:
                self.send(response)

        try:
            for line in _stdin_request_lines():
                line = line.strip()
                if not line:
                    continue
                try:
                    request = json.loads(line)
                except json.JSONDecodeError as exc:
                    self.send(self._error(None, -32700, f"не удалось разобрать JSON: {exc}"))
                    continue
                executor.submit(serve, request)
        finally:
            executor.shutdown(wait=True)
            self.close()
        return 0

    # ---------------- обработка ----------------

    def handle(self, request: dict) -> dict | None:
        method = request.get("method")
        req_id = request.get("id")
        params = request.get("params") or {}

        if method in ("notifications/initialized", "initialized"):
            return None
        # Уведомления отмены: клиент сообщает, что запрос больше не нужен.
        # Обрабатывается ровно то, что можно обработать честно: фоновая
        # переиндексация, запущенная этим запросом, не начинается. Уже идущую
        # пересборку рвать нельзя — ревизия пишется в несколько таблиц, и
        # прерывание посередине оставило бы битый индекс (см. `_on_cancelled`).
        if method == "notifications/cancelled":
            return self._on_cancelled(params)
        if method == "notifications/progress":
            # Уведомления о ходе — от клиента к серверу их не бывает; молча
            # принимаем, чтобы не отвечать ошибкой на корректный поток.
            return None
        if method == "initialize":
            # Клиент представляется здесь — имя запоминается для телеметрии.
            # Фасад на этот момент ещё не создан, поэтому агент из clientInfo
            # успевает попасть в журнал с первого же вызова.
            self.note_client(params)
            self.note_roots(params)
            # След подключения: именно это обращение показывает панели, что
            # клиент ДОШЁЛ до RAGRAF, а не только записан в своих настройках.
            _note_contact(self.agent, "initialize",
                          client=str(((params.get("clientInfo") or {})
                                      .get("name")) or ""))
            return self._ok(req_id, self._initialize_result())
        if method == "ping":
            return self._ok(req_id, {})
        if method == "tools/list":
            _note_contact(self.agent, "tools/list")
            return self._ok(req_id, self._tools_list())
        if method == "tools/call":
            _note_contact(self.agent, "tools/call", str(params.get("name") or ""))
            return self._call_tool(req_id, params)
        if method == "resources/list":
            return self._ok(req_id, self._resources_list())
        if method == "resources/templates/list":
            return self._ok(req_id, self._resource_templates_list())
        if method == "resources/read":
            return self._read_resource(req_id, params)
        if method == "skills/list":
            _note_contact(self.agent, "skills/list")
            return self._skills_list(req_id, params)
        if method == "skills/get":
            _note_contact(self.agent, "skills/get", str(params.get("uri") or ""))
            return self._skills_get(req_id, params)
        if method == "resources/directory/read":
            _note_contact(self.agent, "resources/directory/read",
                          str(params.get("uri") or ""))
            return self._directory_read(req_id, params)
        if method == "prompts/list":
            return self._ok(req_id, self._prompts_list())
        if method == "prompts/get":
            return self._get_prompt(req_id, params)
        return self._error(req_id, -32601, f"метод не поддерживается: {method}")

    # ---------------- initialize, корни, поверхность инструментов ----------------

    def _initialize_result(self) -> dict:
        """Ответ на `initialize`: версия протокола, возможности, отпечаток сборки.

        Три вещи здесь несут смысл, а не заполняют форму:

        * `instructions` — то, что клиент обязан показать агенту. Раньше поля не
          было вовсе, и правило «первым шагом вызови ensure» жило только в
          навыке и в тексте описания инструмента.
        * `serverInfo.build` — отпечаток СОДЕРЖИМОГО файла сервера. Измерено:
          в исходнике 30 инструментов, а клиент показывал 24, потому что живой
          процесс был старше правки кода. Сравнив отпечаток живого процесса с
          `python -c "from ragraf.mcp_server import build_fingerprint; ..."`,
          расхождение видно сразу, а не выясняется догадкой.
        * `serverInfo.tools` — сколько инструментов сервер отдал ФАКТИЧЕСКИ
          (после сверки состава с обработчиками), а не сколько их в списке.
        """
        listed = self._tools_list()
        registry, reason = self._skill_view()
        skills = 0
        sources: list[str] = []
        if registry is not None:
            skills = len(registry.publishable())
            sources = sorted({s.id for s in registry.sources if s.available})
        elif reason:
            self.log(f"навыки на initialize недоступны: {reason}")
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {
                # `listChanged: False` — честно: состав инструментов статичен,
                # уведомлений об изменении списка сервер не шлёт. Клиент узнаёт
                # о смене сборки по отпечатку, а не по обещанию, которого нет.
                "tools": {"listChanged": False},
                "resources": {"subscribe": False, "listChanged": False},
                "prompts": {"listChanged": False},
                # SEP-2640: расширение объявляет само себя, а `directoryRead`
                # обещает `resources/directory/read`. Без поля `resources`
                # объявление недействительно — поэтому оно есть выше.
                "extensions": {
                    SKILLS_EXTENSION: {"directoryRead": True},
                },
            },
            "serverInfo": {
                "name": SERVER_NAME,
                "version": __version__,
                "build": self.build,
                "tools": len(listed["tools"]),
                # Числа навыков и имена источников — ответ на «почему модель не
                # видит навык», до первого вызова `skills/list`.
                "skills": skills,
                "skillSources": sources,
            },
            "instructions": INSTRUCTIONS,
        }

    # ---------------- навыки: SEP-2640 ----------------

    def _skill_view(self):
        """(реестр, причина) — без исключений: initialize не должен падать.

        Корпус может быть не выбран (клиент запустил сервер без `--project`).
        Это штатное состояние, и ответ на него — пустой список навыков с
        записью в журнал, а не мёртвый процесс.
        """
        try:
            cfg = self.config()
        except Exception as exc:  # noqa: BLE001 — корпус не выбран — это причина
            return None, f"{type(exc).__name__}: {exc}"
        try:
            from . import skillregistry

            return skillregistry.registry_from_config(cfg), ""
        except Exception as exc:  # noqa: BLE001
            return None, f"{type(exc).__name__}: {exc}"

    def _skills_list(self, req_id: Any, params: dict) -> dict:
        """`skills/list`: записи навыков с полным манифестом, постранично."""
        registry, reason = self._skill_view()
        if registry is None:
            self.log(f"skills/list без корпуса: {reason}")
            return self._ok(req_id, {"skills": [], "reason": reason})
        raw = params.get("cursor", params.get("offset", 0))
        try:
            offset = int(raw or 0)
        except (TypeError, ValueError):
            return self._error(req_id, -32602,
                               "курсор skills/list должен быть числом: его выдаёт "
                               "предыдущий ответ в поле nextCursor")
        entries, next_offset = registry.listing(limit=SKILL_PAGE, offset=offset)
        result: dict[str, Any] = {"skills": entries}
        if next_offset:
            result["nextCursor"] = str(next_offset)
        return self._ok(req_id, result)

    def _skills_get(self, req_id: Any, params: dict) -> dict:
        """`skills/get`: запись одного навыка по URI, включая вне листинга."""
        from . import skillregistry

        uri = str(params.get("uri") or "").strip()
        registry, reason = self._skill_view()
        if registry is None:
            return self._error(req_id, -32602,
                               f"навыки недоступны: {reason}")
        try:
            entry = registry.entry(uri)
        except skillregistry.RegistryError as exc:
            return self._error(req_id, -32602,
                               f"{exc.code}: {exc.message}")
        return self._ok(req_id, {"skill": entry})

    def _directory_read(self, req_id: Any, params: dict) -> dict:
        """`resources/directory/read`: прямые дети каталога навыка."""
        from . import skillregistry

        uri = str(params.get("uri") or "").strip()
        registry, reason = self._skill_view()
        if registry is None:
            return self._error(req_id, -32602, f"навыки недоступны: {reason}")
        try:
            children = registry.directory(uri)
        except skillregistry.RegistryError as exc:
            return self._error(req_id, -32602, f"{exc.code}: {exc.message}")
        return self._ok(req_id, {"resources": children})

    def note_roots(self, params: dict) -> None:
        """Запомнить корни проекта, если клиент их прислал.

        По протоколу корни приходят либо в `initialize` (поле `roots`), либо
        ответом на запрос `roots/list`, который сервер вправе сделать, только
        если клиент объявил возможность `roots`. HARNESS объявляет
        `capabilities: {}`, поэтому там корней не будет — но клиент, который их
        отдаёт, решает B1 сам: корень и есть проект задачи, и его надо
        предпочесть рабочему каталогу процесса.
        """
        raw = params.get("roots")
        if raw is None:
            return
        items = raw.get("roots") if isinstance(raw, dict) else raw
        if not isinstance(items, list):
            return
        roots: list[str] = []
        for item in items:
            if isinstance(item, dict):
                uri = item.get("uri") or item.get("path")
            else:
                uri = item
            if not isinstance(uri, str) or not uri.strip():
                continue
            path = uri.strip()
            if path.startswith("file://"):
                path = path[7:]
            # Windows-путь в URI приходит как /C:/dir — ведущий слэш отбрасывается,
            # иначе путь не существует ни для одного потребителя.
            if len(path) > 2 and path[0] == "/" and path[2] == ":":
                path = path[1:]
            roots.append(path)
        self.roots = roots
        self._note_corpus_mismatch()

    def _note_corpus_mismatch(self) -> None:
        """Сравнить выбранный корпус с корнями клиента и запомнить расхождение.

        Это и есть серверная часть B1: когда клиент называет проект задачи, а
        сервер работает с другим корпусом, подмена обязана быть видна в КАЖДОМ
        ответе. Молчаливая выдача фактов о чужом проекте — не неудобство:
        по таким фактам принимают решения о коде, которого перед агентом нет.
        """
        self.corpus_mismatch = []
        if not self.roots or not self.config_path:
            return
        current = ""
        try:
            current = str(self.config().root)
        except Exception:  # noqa: BLE001 — конфиг может не читаться; это не повод падать
            return
        if not current:
            return
        from pathlib import PurePath

        cur_norm = str(PurePath(current).as_posix()).rstrip("/").lower()
        for root in self.roots:
            try:
                root_norm = str(PurePath(root).as_posix()).rstrip("/").lower()
            except Exception:  # noqa: BLE001
                continue
            if not root_norm:
                continue
            if root_norm == cur_norm or root_norm.startswith(cur_norm + "/"):
                # Корень задачи внутри корпуса — это нормальный случай.
                continue
            self.corpus_mismatch.append(root)

    def _corpus_block(self) -> dict:
        """Компактное состояние корпуса для поля `corpus` каждого ответа."""
        # Корпус, названный в аргументах вызова, называется В ОТВЕТЕ со своим
        # источником: агент не должен догадываться, почему факты из другого
        # проекта. Сессионный выбор при этом остаётся прежним.
        selected = self._call_corpus.get()
        if selected is not None:
            block = dict(selected.get("block") or {})
            block["source"] = str(selected.get("source") or "arg")
            block["confirmed"] = True
            block["requested"] = list(selected.get("requested") or [])
            return block
        data: dict[str, Any] = {
            "source": self.corpus_source,
            # Подтверждён — значит назван явно (`--project`) или выбран
            # операцией `use_project`; «auto» — угадан по рабочему каталогу
            # процесса и потому подлежит проверке агентом.
            "confirmed": self.corpus_source in ("arg", "use_project"),
        }
        if self.config_path:
            data["config"] = self.config_path
        try:
            from .watch import category_for

            cfg = self.config()
            data["root"] = str(cfg.root)
            # Имя разработки в реестре — не поле конфига: его знает реестр
            # (`watch.category_for`). Считается один раз на корпус: это чтение
            # реестра, а поле нужно в КАЖДОМ ответе.
            if self._category_cache is None:
                self._category_cache = category_for(cfg)
            data["category"] = self._category_cache
        except Exception as exc:  # noqa: BLE001 — корпус может быть не выбран
            data["error"] = f"{type(exc).__name__}"
        if self.roots:
            data["roots_from_client"] = list(self.roots)
        if self.corpus_mismatch:
            data["mismatch"] = list(self.corpus_mismatch)
        if not data["confirmed"]:
            data["how_to_change"] = (
                "вызовите ragraf_context (какой корпус выбран) и ragraf_use_project "
                "(имя разработки из ragraf_catalog или путь к каталогу проекта)"
            )
        return data

    def _tools_list(self) -> dict:
        """Список инструментов, сверенный с ФАКТИЧЕСКИМИ обработчиками.

        Зачем сверка. `TOOLS` — статический список описаний, `_handlers()` —
        словарь исполняемых обработчиков. Пока их состав совпадает, разницы не
        видно; при расхождении клиент получает инструмент, который отвечает
        «неизвестный инструмент», либо теряет работающий, не узнав об этом.
        Поэтому список строится по обработчикам: клиенту уходит только то, что
        действительно исполняется, а расхождение печатается в stderr.
        """
        handlers = set(self._handlers().keys())
        listed = [tool for tool in TOOLS if str(tool.get("name")) in handlers]
        orphan_handlers = sorted(handlers - {str(t.get("name")) for t in TOOLS})
        dropped = sorted({str(t.get("name")) for t in TOOLS} - handlers)
        if dropped or orphan_handlers or UNCLASSIFIED_TOOLS:
            self.log(
                "поверхность инструментов расходится с обработчиками: "
                f"без обработчика {dropped or '—'}, "
                f"без описания {orphan_handlers or '—'}, "
                f"без классификации {sorted(UNCLASSIFIED_TOOLS) or '—'}"
            )
        return {"tools": listed}

    # ---------------- ресурсы (MCP resources) ----------------

    def _resources_list(self) -> dict:
        """Ресурсы: состояние и реестр — без вызова инструмента и без его цены.

        Зачем. Операции `index_status` и `catalog` отвечают на вопрос «с чем я
        работаю», но стоят вызова инструмента: 3,4 КБ и 10,3 КБ контекста
        (замерено). Ресурс — это тот же ответ, который клиент читает ТОЛЬКО
        когда он ему нужен, и он не занимает место в списке инструментов.
        """
        return {
            "resources": [
                {
                    "uri": STATUS_URI,
                    # Имя ресурса без префикса `ragraf_`: имена ресурсов — не
                    # идентификаторы для клиента (адресует URI), а проверка
                    # чекера считает инструменты по образцу `"name": "ragraf_..."`.
                    # Одинаковый образец в двух разных местах делает счёт
                    # недостоверным — то есть правило перестало бы что-либо
                    # доказывать.
                    "name": "status",
                    "title": "Состояние индекса и корпуса",
                    "description": (
                        "Корпус, корень, ревизия, capability, свежесть. "
                        "Замена вызову ragraf_context без его стоимости."
                    ),
                    "mimeType": "application/json",
                },
                {
                    "uri": CATALOG_URI,
                    "name": "catalog",
                    "title": "Реестр разработок",
                    "description": (
                        "Какие проекты проиндексированы, их ревизии и совпадение "
                        "контрольных сумм."
                    ),
                    "mimeType": "application/json",
                },
                {
                    "uri": CORPUS_MAP_URI.format(name="current"),
                    "name": "corpus_map",
                    "title": "Карта текущего корпуса",
                    "description": (
                        "Модули и файлы корпуса с ключевыми символами в бюджете "
                        "токенов. Для другого корпуса — шаблон ragraf://corpus/{name}/map."
                    ),
                    "mimeType": "application/json",
                },
            ]
        }

    def _resource_templates_list(self) -> dict:
        """Шаблоны ресурсов: корпус задаётся именем разработки или путём."""
        return {
            "resourceTemplates": [
                {
                    "uriTemplate": CORPUS_MAP_URI,
                    "name": "corpus_map",
                    "title": "Карта корпуса по имени разработки",
                    "description": (
                        "Карта модулей корпуса. {name} — имя из ragraf_catalog "
                        "(например ragraf) или путь к каталогу проекта."
                    ),
                    "mimeType": "application/json",
                }
            ]
        }

    def _read_resource(self, req_id: Any, params: dict) -> dict:
        """Прочитать ресурс. Неизвестный URI — честная ошибка, а не пустой ответ."""
        uri = str(params.get("uri") or "").strip()
        if uri.startswith(SKILL_URI_PREFIX):
            return self._read_skill_resource(req_id, uri)
        if uri == STATUS_URI:
            payload = self._op_context({"probe": False})
            return self._ok(req_id, self._resource_contents(uri, payload))
        if uri == CATALOG_URI:
            payload = self.facade().op_catalog()
            return self._ok(req_id, self._resource_contents(uri, payload))
        prefix = CORPUS_MAP_URI_PREFIX
        if uri.startswith(prefix) and uri.endswith("/map"):
            name = uri[len(prefix):-len("/map")].strip("/")
            payload = self._op_corpus_map(name)
            if payload is None:
                return self._error(
                    req_id, -32602,
                    f"корпус не найден: «{name}». Список разработок даёт ресурс {CATALOG_URI}",
                )
            return self._ok(req_id, self._resource_contents(uri, payload))
        return self._error(
            req_id, -32602,
            f"ресурс не поддерживается: {uri}. Доступны {STATUS_URI}, {CATALOG_URI}, "
            f"{CORPUS_MAP_URI.format(name='имя')}",
        )

    def _resource_contents(self, uri: str, payload: dict) -> dict:
        """Ресурс отдаётся и текстом, и структурированно — как и ответ инструмента."""
        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "application/json",
                    "text": json.dumps(payload, ensure_ascii=False),
                }
            ]
        }

    def _read_skill_resource(self, req_id: Any, uri: str) -> dict:
        """Файл навыка по `skill://`: байты, MIME и хэш; без активации навыка.

        Чтение через `resources/read` — транспорт, а не загрузка: согласие
        пользователя и окно «хост действует на навыке» — на стороне хоста
        (SEP-2640). Сервер об этом говорит полем `_meta`, а не молчанием.
        """
        from . import skillregistry

        registry, reason = self._skill_view()
        if registry is None:
            return self._error(req_id, -32602, f"навыки недоступны: {reason}")
        try:
            data = registry.read(uri)
        except skillregistry.RegistryError as exc:
            return self._error(req_id, -32602, f"{exc.code}: {exc.message}")
        item: dict[str, Any] = {
            "uri": uri,
            "mimeType": data["mimeType"],
            "_meta": {
                "io.modelcontextprotocol.skills/source": data["source"],
                "io.modelcontextprotocol.skills/sha256": data["sha256"],
                "io.modelcontextprotocol.skills/bytes": data["bytes"],
                "io.modelcontextprotocol.skills/activate": False,
            },
        }
        if data.get("binary"):
            item["blob"] = data["blob"]
        else:
            item["text"] = data["text"]
        return self._ok(req_id, {"contents": [item]})

    def _op_corpus_map(self, name: str) -> dict | None:
        """Карта КОНКРЕТНОГО корпуса, не переключая сервер.

        Почему не переключением. `use_project` меняет состояние сервера: после
        него все последующие ответы были бы о другом проекте, а клиент читает
        ресурс ради справки. Поэтому для чужого корпуса создаётся ВРЕМЕННЫЙ
        фасад только для чтения (`watch=False`): он не переиндексирует чужой
        проект и не трогает текущий выбор.
        """
        from .catalog import Catalog
        from .config import load as load_config

        target = (name or "").strip()
        if not target or target == "current":
            return self.facade().op_repo_map(budget_tokens=2000)

        config_path: str | None = None
        try:
            catalog = Catalog()
        except Exception:  # noqa: BLE001 — реестр недоступен: остаётся путь
            catalog = None
        if catalog is not None:
            for category, entry in catalog.entries().items():
                if str(category).lower() == target.lower():
                    config_path = str(entry.get("config") or "")
                    break
            if config_path is None:
                try:
                    category = catalog.category_for_root(Path(target))
                except Exception:  # noqa: BLE001
                    category = None
                if category:
                    entry = catalog.get(category)
                    if entry is not None:
                        config_path = str(entry.config)
        if not config_path:
            candidate = Path(target) / ".ragraf" / "config.yaml"
            config_path = str(candidate) if candidate.is_file() else ""
        if not config_path or not Path(config_path).is_file():
            return None

        peer = Facade(load_config(config_path), tool="mcp", agent=self.agent,
                      agent_kind=self.agent_kind, token_label=self.access_label,
            task=os.environ.get("RAGRAF_TASK", "").strip(),
                      watch=False)
        try:
            data = peer.op_repo_map(budget_tokens=2000)
            data.setdefault("corpus", {})
            try:
                from .watch import category_for

                data["corpus"]["category"] = category_for(peer.cfg)
            except Exception:  # noqa: BLE001 — имя разработки необязательное поле
                data["corpus"]["category"] = str(getattr(peer, "category", "") or "")
            data["corpus"]["root"] = str(peer.cfg.root)
            data["corpus"]["source"] = "resource"
            return data
        finally:
            peer.close()

    # ---------------- подсказки (MCP prompts) ----------------

    def _prompts_list(self) -> dict:
        """Готовые запросы к агенту: проверка индекса и восстановление.

        Живут отдельно от правил проекта, потому что формулировка — часть
        контракта, а не пожелание: `/ragraf-check` требует начать с `ensure` и
        назвать ревизию, `/ragraf-repair` — не выдумывать факты, когда индекса нет.
        """
        return {
            "prompts": [
                {
                    "name": "ragraf-check",
                    "title": "Проверить индекс перед работой",
                    "description": (
                        "Сверить индекс с кодом, назвать корпус и ревизию, "
                        "честно сказать про stale."
                    ),
                    "arguments": [
                        {
                            "name": "project",
                            "description": "проект задачи, если он не совпадает с текущим корпусом",
                            "required": False,
                        }
                    ],
                },
                {
                    "name": "ragraf-repair",
                    "title": "Восстановить работу, когда фактов нет",
                    "description": (
                        "Что делать, если инструменты RAGRAF не отвечают или "
                        "корпус не выбран: порядок восстановления без выдумывания фактов."
                    ),
                    "arguments": [],
                },
            ]
        }

    def _get_prompt(self, req_id: Any, params: dict) -> dict:
        """Текст подсказки. Незнакомое имя — ошибка со списком доступных."""
        name = str(params.get("name") or "").strip()
        args = params.get("arguments") or {}
        if name == "ragraf-check":
            project = str(args.get("project") or "").strip()
            extra = ""
            if project:
                extra = (f"\nЕсли окажется, что выбран другой корпус, вызови "
                         f"ragraf_use_project с project={project!r}.")
            return self._ok(req_id, {
                "description": "Проверка индекса перед работой",
                "messages": [{
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": (
                            "Перед выводами о коде сделай ровно это:\n"
                            "1. Вызови ragraf_context — назови корпус, корень и ревизию, "
                            "и скажи, подтверждён ли корпус явно.\n"
                            "2. Вызови ragraf_ensure — приведи индекс в актуальное состояние.\n"
                            "3. Если в ответе stale=true, повтори ragraf_ensure и не делай "
                            "выводов по устаревшим фактам.\n"
                            "4. Дальше отвечай по фактам со ссылкой файл:строка; факт без "
                            "ссылки называй догадкой." + extra
                        ),
                    },
                }],
            })
        if name == "ragraf-repair":
            return self._ok(req_id, {
                "description": "Восстановление работы без выдумывания фактов",
                "messages": [{
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": (
                            "Если инструменты ragraf_* недоступны или отвечают отказом:\n"
                            "1. Вызови ragraf_catalog — какие корпуса вообще есть.\n"
                            "2. Если корпус не выбран, вызови ragraf_use_project с именем "
                            "разработки или путём к каталогу.\n"
                            "3. Если корпуса нет, вызови ragraf_ensure с root — он создаст "
                            "корпус, только если каталог похож на проект, и честно ответит "
                            "not_a_project с причиной.\n"
                            "4. Пока индекс не поднят, НЕ выдавай догадки за факты: скажи "
                            "прямо, что факты не подтверждены индексом."
                        ),
                    },
                }],
            })
        return self._error(
            req_id, -32602,
            f"подсказка не найдена: «{name}». Доступны ragraf-check, ragraf-repair",
        )

    def _on_cancelled(self, params: dict) -> None:
        """Обработать `notifications/cancelled`.

        Что можно отменить честно, а что нельзя. Отменяется ФОНОВАЯ
        переиндексация, ещё не начатая: она помечается и не запускается. Уже
        идущая пересборка НЕ прерывается: ревизия пишется в несколько таблиц
        (graph, coverage, rev_history, реестр), и обрыв посередине оставил бы
        индекс, которому нельзя верить, — то есть отмена навредила бы больше,
        чем помогла. Это ограничение названо прямо, а не спрятано.
        """
        request_id = params.get("requestId")
        self._cancelled_reindex = str(request_id) if request_id is not None else "*"
        self.log(f"запрошена отмена запроса {request_id}: фоновая переиндексация не начнётся")
        return None

    # ---------------- выбор корпуса на один вызов ----------------

    def _corpus_config(self, name: str) -> tuple[str, str]:
        """Имя разработки, путь к конфигу или каталогу → (путь конфига, имя)."""
        from .catalog import Catalog

        catalog = Catalog()
        candidate = Path(name).expanduser()
        if candidate.is_file() and candidate.suffix.lower() in (".yaml", ".yml"):
            return str(candidate), candidate.stem
        if candidate.is_dir():
            category = catalog.category_for_root(str(candidate))
            if category:
                entry = catalog.get(category)
                if entry is not None and entry.config and Path(entry.config).is_file():
                    return str(entry.config), str(entry.category)
        entry = catalog.get(name)
        if entry is None or not entry.config:
            known = sorted(catalog.entries().keys())[:12]
            raise _CorpusRefusal(
                f"корпус «{name}» не найден в реестре. Известные: {', '.join(known)}… "
                "(полный список — инструмент ragraf_catalog)"
            )
        if not Path(entry.config).is_file():
            raise _CorpusRefusal(
                f"у корпуса «{name}» нет файла конфигурации: {entry.config}")
        return str(entry.config), str(entry.category)

    def _context_members(self, name: str) -> list[str]:
        """Состав именованного набора `contexts` — одним способом с fan-out."""
        from . import fanout as fanout_mod

        if not self.config_path:
            raise _CorpusRefusal(
                "корпус процесса не выбран: набор `context` неоткуда взять; "
                "назовите корпус аргументом `corpus`")
        try:
            return fanout_mod.context_members(self.config_path, name)
        except KeyError as exc:
            raise _CorpusRefusal(str(exc).strip("'\"")) from exc

    def _corpus_selection(self, args: dict) -> tuple[dict, dict | None]:
        """Выбор корпуса из аргументов вызова: `corpora` → `corpus` → `context`.

        Без этих аргументов возвращается исходный словарь и `None`: сессионное
        поведение не меняется вовсе. С аргументом — фасад берётся из пула, а
        выбор живёт ровно на время обработчика: `use_project` другого агента
        (если он когда-нибудь появится) этого выбора не видит и не меняет.
        """
        raw_corpus = args.get("corpus")
        raw_list = args.get("corpora")
        raw_context = args.get("context")
        has_list = isinstance(raw_list, (list, tuple)) and len(raw_list) > 0
        if not (raw_corpus or has_list or raw_context):
            return args, None
        cleaned = {key: value for key, value in args.items()
                   if key not in ("corpus", "corpora", "context")}
        if has_list and len(raw_list) == 1:
            raw_corpus, source = str(raw_list[0]), "corpora"
        elif has_list:
            raise _CorpusRefusal(
                f"в одном вызове названо корпусов: {len(raw_list)}, а операция "
                "обслуживает ОДИН корпус. Несколько за раз — отдельная операция "
                "search_corpora (этап 2 задания); здесь назовите один корпус "
                "или вызывайте инструмент по разу.")
        elif raw_corpus:
            source = "corpus"
        else:
            members = self._context_members(str(raw_context))
            if len(members) != 1:
                raise _CorpusRefusal(
                    f"набор «{raw_context}» содержит {len(members)} корпусов, а "
                    "операция обслуживает ОДИН. Состав набора: "
                    f"{', '.join(members)[:300]}")
            raw_corpus, source = members[0], "context"
        cfg_path, category = self._corpus_config(str(raw_corpus))
        facade = self.pool.facade(cfg_path)
        block: dict[str, Any] = {
            "config": cfg_path,
            "root": str(facade.cfg.root),
            "category": category,
        }
        try:
            block["index_rev"] = facade.current_rev()
            from . import inlets as inlets_mod

            block["index_rev_composite"] = inlets_mod.composite_rev(
                (facade.rev_info() or {}).get("inlets") or {},
                fallback=str(block["index_rev"] or ""),
            )
        except Exception:  # noqa: BLE001 — ревизия не обязана быть у пустого корпуса
            block["index_rev"] = ""
            block["index_rev_composite"] = ""
        return cleaned, {
            "facade": facade,
            "source": source,
            "requested": [str(raw_corpus)],
            "block": block,
        }

    def _call_tool(self, req_id: Any, params: dict) -> dict:
        name = params.get("name")
        args = params.get("arguments") or {}

        # ФТ-15: никаких языков запросов к графу, в том числе через свободный аргумент.
        joined = " ".join(str(v) for v in args.values()
                          if isinstance(v, (str, int, float))).lower()
        for marker in ("match (", "return ", "cpgql", "gremlin", "create (", "merge ("):
            if marker in joined:
                return self._error(
                    req_id, -32602,
                    "язык запросов к графу не поддерживается: используйте фиксированные операции",
                )

        # Права проверяются ДО обработчика и в одной точке: второй такой точки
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
        if handler is None:
            # Журнал контракта: клиент зовёт инструмент, которого у сервера уже
            # нет. Само по себе это обычная ошибка вызова, и событие появится
            # только если расхождение описания уже записано.
            self._note_pin_break(str(name or ""), reason="unknown_name",
                                 detail="имени нет среди инструментов сервера")
            return self._ok(
                req_id,
                {"isError": True, "content": [{"type": "text", "text": f"неизвестный инструмент: {name}"}]},
            )
        # Каждый вызов известного инструмента пишет свой хеш в журнал контракта:
        # инструмент можно переименовать или сузить его схему, не тронув ни
        # одной операции, — без этой записи такой клиент остался бы без события.
        self._observe_pin(str(name or ""))
        # Уведомления о ходе отправляются ТОЛЬКО по запросу клиента: у HARNESS
        # незапрошенное уведомление о ходе — ошибка («получено уведомление о
        # ходе для неизвестного токена»), а не подсказка. Замерено по коду
        # клиента 13.10.2026.
        progress_id = (params.get("_meta") or {}).get(PROGRESS_FIELD)
        if progress_id is not None:
            self._notify_progress(progress_id, 0.0, f"начато: {name}")
        # Корпус может быть назван аргументами вызова (этап 1): выбор живёт до
        # конца обработчика и сессионный выбор не меняет.
        try:
            if name in CORPUS_SELF_MANAGED:
                selection = None
            else:
                args, selection = self._corpus_selection(args)
        except _CorpusRefusal as exc:
            return self._ok(req_id, {
                "isError": True,
                "content": [{"type": "text", "text": str(exc)}],
                "structuredContent": {"tool": str(name or ""), "refused": True,
                                      "reason": "corpus_selection",
                                      "detail": str(exc)},
            })
        if selection is not None:
            self._call_corpus.set(selection)
        # Блок корпуса считается ЗДЕСЬ, пока выбор в силе: в `finally` контекст
        # уже снят, и ответ назвал бы сессионный корпус вместо запрошенного.
        selected_block = self._corpus_block() if selection is not None else None
        try:
            result = handler(args)
        except ConfigError as exc:
            # Корпус ещё не выбран (клиент запустил сервер без --project и не
            # вызывал use_project) либо его конфиг не читается. Это штатная
            # ветвь, а не сбой сервера: агент получает причину и подсказку,
            # а не тип исключения и не мёртвый процесс.
            self.log(f"корпус недоступен для {name}: {exc}")
            return self._ok(
                req_id,
                {"isError": True, "content": [{"type": "text", "text": f"{exc}"}]},
            )
        except Exception as exc:  # ошибка операции не должна ронять сервер
            self.log(f"ошибка {name}: {type(exc).__name__}: {exc}")
            # Плагин обновился, клиент остался на старом контракте: снаружи это
            # выглядит как невнятная ошибка вызова. Ошибка аргументов пишется в
            # журнал контракта — но только после расхождения и только первая.
            reason = pin_break_reason(exc)
            if reason:
                self._note_pin_break(str(name or ""), reason=reason,
                                     detail=f"{type(exc).__name__}: {exc}")
            if "--debug" in sys.argv:
                traceback.print_exc(file=sys.stderr)
            return self._ok(
                req_id,
                {
                    "isError": True,
                    # Текст причины идёт в ответ ВМЕСТЕ с именем класса. Раньше
                    # уходило только имя (`OperationalError`), и по ответу нельзя
                    # было ничего ни понять, ни исправить: агент видел
                    # «ошибка операции ensure: OperationalError» и начинал
                    # чинить несуществующую поломку (замер 04.11.2026: в корпусе
                    # не было `.ragraf`, а причина — «индекс не создан» — была
                    # выброшена на этом самом месте).
                    "content": [{"type": "text",
                                 "text": f"ошибка операции {name}: {type(exc).__name__}: {exc}"}],
                },
            )
        finally:
            # Выбор корпуса снимается ВСЕГДА: иначе следующий вызов этого же
            # потока унаследовал бы чужой корпус через контекст.
            if selection is not None:
                self._call_corpus.set(None)
        if progress_id is not None:
            self._notify_progress(progress_id, 1.0, f"готово: {name}")
        if isinstance(result, dict):
            # Корпус идёт в КАЖДЫЙ ответ: при источнике "auto" он не
            # подтверждён, и агент обязан это видеть, а не догадываться,
            # о каком проекте ему ответили (B1). При выборе на вызов блок
            # ЗАМЕНЯЕТСЯ — иначе ответ назвал бы не тот корпус.
            if selected_block is not None:
                result["corpus"] = selected_block
            result.setdefault("corpus", self._corpus_block())
            # Единая точка: если свежесть говорит «устарел», предупреждение
            # обязано попасть в `stale_warnings`, а оттуда — в ТЕКСТ ответа.
            # Иначе агент видит «found=True, provenance=index» и не знает, что
            # факты отстали (замер 06.11.2026: `freshness.warning` была, а
            # `stale_warnings` пуст).
            self._warn_if_stale(result)
            if args.get("brief"):
                result = self._brief_view(result)
        return self._ok(req_id, self._content(result))

    def _note_pin_break(self, name: str, *, reason: str, detail: str = "",
                        kind: str = "tool") -> None:
        """Отметить неуспешный вызов в журнале контракта.

        Точка нужна именно здесь: сценарий «плагин обновился, а клиент работает
        по старому контракту» приходит через MCP, а не через командную строку, и
        без неё в журнале не было бы ни одного события от настоящих клиентов.
        `pin.note_break` сам решает, писать ли: до расхождения описания он молчит,
        а повтор того же вызова после того же расхождения не пишет.

        Соединение открывается своё и короткое: строить ради журнала весь фасад
        (он сверяет суммы корпуса) нельзя — отказ клиента не повод переиндексировать
        проект. Сбой записи не меняет ответ клиенту.
        """
        conn = None
        try:
            from . import pin as pin_mod
            from . import store as store_mod

            conn = store_mod.connect(self.config().control_db)
            pin_mod.note_break(conn, str(name), reason=reason, detail=detail, kind=kind)
        except Exception:  # noqa: BLE001 — журнал не имеет права ломать ответ
            return
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:  # noqa: BLE001 — закрытие уже закрытого
                    pass

    def _observe_pin(self, name: str) -> None:
        """Записать наблюдённый хеш инструмента в журнал контракта (X10).

        Пишется на КАЖДЫЙ вызов известного инструмента — так же, как для
        операции. Соединение берётся у живого фасада, если он уже построен:
        лишняя запись не должна стоить клиенту второго открытия базы.
        """
        conn = None
        fresh = False
        try:
            from . import pin as pin_mod
            from . import store as store_mod

            cfg = self.config()
            root = cfg.root
            observed = pin_mod.tool_hash_of(root, str(name))
            if not observed:
                return
            facade = self._facade
            if facade is None:
                selected = self._call_corpus.get()
                if selected is not None:
                    facade = selected.get("facade")
                else:
                    facade = self.facade()
            if facade is not None:
                conn = facade.control.conn
            else:
                conn = store_mod.connect(cfg.control_db)
                fresh = True
            pin_mod.observe(conn, str(name), observed, root=root, kind="tool")
        except Exception:  # noqa: BLE001 — журнал не имеет права ломать ответ
            return
        finally:
            if fresh and conn is not None:
                try:
                    conn.close()
                except Exception:  # noqa: BLE001 — закрытие уже закрытого
                    pass

    # ---------------- инструменты ----------------

    def _handlers(self) -> dict[str, Callable[[dict], dict]]:
        f = self.facade
        return {
            "ragraf_index_status": lambda a: f().op_index_status(),
            # Политика хранения: план по умолчанию, выполнение — только по явному
            # apply=true. Инструмент добавлен после замера 30.10.2026, когда
            # `.ragraf` занимал 26,8 ГБ при 8,8 ГБ данных индекса.
            "ragraf_compact": lambda a: f().op_compact(
                apply=bool(a.get("apply")),
                vacuum=(None if a.get("vacuum") is None else bool(a.get("vacuum"))),
                retain=(int(a["retain"]) if a.get("retain") not in (None, "") else None),
            ),
            # Контекст корпуса: единственная операция, которая обязана отвечать
            # даже когда корпус не выбран вовсе (B1).
            "ragraf_context": lambda a: self._op_context(a),
            "ragraf_drift_report": lambda a: f().op_drift_report(
                since=a.get("since"), limit=a.get("limit", 500)
            ),
            # Внешний доступ (ПРОМТ-И7). Операции издания enterprise: гейт
            # возвращает отказ с причиной раньше, чем начинается работа.
            "ragraf_sso_login": lambda a: f().op_sso_login(
                code=a.get("code", ""), state=a.get("state", ""),
                provider=a.get("provider", ""),
                redirect_uri=a.get("redirect_uri", ""),
            ),
            "ragraf_sso_map_roles": lambda a: f().op_sso_map_roles(
                groups=list(a.get("groups") or [])
            ),
            "ragraf_siem_export": lambda a: f().op_siem_export(
                source=a.get("source", "all"), limit=int(a.get("limit") or 0),
                dry_run=bool(a.get("dry_run")),
            ),
            "ragraf_siem_test": lambda a: f().op_siem_test(),
            "ragraf_doc_search": lambda a: f().op_doc_search(
                a.get("query", ""), limit=int(a.get("limit") or 20),
                kind=a.get("kind"), doc=a.get("doc"),
                with_text=bool(a.get("with_text", True)),
                text_width=int(a.get("text_width") or 240),
            ),
            "ragraf_doc_asof": lambda a: f().op_doc_asof(
                a.get("query", ""), a.get("date", ""),
                limit=int(a.get("limit") or 20), kind=a.get("kind"),
                with_text=bool(a.get("with_text", True)),
                text_width=int(a.get("text_width") or 240),
            ),
            "ragraf_dependents": lambda a: f().op_dependents(
                fact=a.get("fact", ""), locator=a.get("locator", ""),
                depth=int(a.get("depth") or 3),
                include_stated=bool(a.get("include_stated", True)),
            ),
            "ragraf_stale_cascade": lambda a: f().op_stale_cascade(
                changed=str(a.get("changed") or ""),
                depth=int(a.get("depth") or 3),
                apply=bool(a.get("apply", False)),
                clear=bool(a.get("clear", False)),
                limit=int(a.get("limit") or 50),
            ),
            "ragraf_entity_card": lambda a: f().op_entity_card(
                a.get("name", ""), limit=int(a.get("limit") or 20),
            ),
            "ragraf_entity_neighbors": lambda a: f().op_entity_neighbors(
                a.get("entity", ""), depth=int(a.get("depth") or 1),
                kind=str(a.get("kind") or "entity"),
                limit=int(a.get("limit") or 50),
            ),
            "ragraf_doc_relations": lambda a: f().op_doc_relations(
                doc=a.get("doc"), entity=a.get("entity"),
                limit=int(a.get("limit") or 50),
            ),
            "ragraf_themes": lambda a: f().op_themes(
                scope=a.get("scope"), limit=int(a.get("limit") or 20),
            ),
            "ragraf_global_overview": lambda a: f().op_global_overview(
                limit=int(a.get("limit") or 20),
            ),
            "ragraf_doc_search_levels": lambda a: f().op_doc_search_levels(
                a.get("query", ""), limit=int(a.get("limit") or 20),
                mode=str(a.get("mode") or "both"),
            ),
            "ragraf_doc_get": lambda a: f().op_doc_get(
                a.get("locator", ""), with_provenance=bool(a.get("with_provenance", True)),
            ),
            "ragraf_doc_status": lambda a: f().op_doc_status(a.get("doc")),
            "ragraf_doc_validate": lambda a: f().op_doc_validate(a.get("doc")),
            "ragraf_doc_ocr": lambda a: f().op_doc_ocr(a.get("path", "")),
            "ragraf_doc_crop": lambda a: f().op_doc_crop(
                a.get("locator", ""), quote=a.get("quote", ""),
                dpi=int(a.get("dpi") or 110), inline=bool(a.get("inline", False)),
            ),
            # Офлайн-лицензия и аттестация (ПРОМТ-И8): возможности издания
            # enterprise, поэтому на Community отвечает причиной издания.
            "ragraf_license_offline": lambda a: f().op_license_offline(
                mode=a.get("mode", "accept"), request=a.get("request", ""),
                license=a.get("license", ""), out=a.get("out", ""),
                edition_name=a.get("edition_name", ""), licensee=a.get("licensee", ""),
                days=int(a.get("days") or 365), note=a.get("note", ""),
                public_key=a.get("public_key", ""),
            ),
            "ragraf_attest_bundle": lambda a: f().op_attest_bundle(
                verify=bool(a.get("verify")), out=a.get("out", ""),
                bundle=a.get("bundle", ""), tree=a.get("tree", ""),
                with_sbom=bool(a.get("with_sbom")),
                with_editions=bool(a.get("with_editions", True)),
                gate_report=a.get("gate_report", ""),
                sign=bool(a.get("sign", True)),
            ),
            # Контур качества (ПРОМТ-И9): возможность pro, на Community
            # отвечает причиной издания, а не отсутствием инструмента.
            "ragraf_contract_pin_status": lambda a: f().op_contract_pin_status(
                limit=int(a.get("limit") or 50),
            ),
            "ragraf_contract_pin_sample": lambda a: f().op_contract_pin_sample(
                mode=str(a.get("mode") or "compare"),
                op=str(a.get("op") or ""),
                limit=int(a.get("limit") or 50),
                by=str(a.get("by") or ""),
                note=str(a.get("note") or ""),
                only_changed=bool(a.get("only_changed") or False),
                except_ops=str(a.get("except_ops") or ""),
            ),
            "ragraf_contract_pin_history": lambda a: f().op_contract_pin_history(
                kind=str(a.get("kind") or ""),
                op=str(a.get("op") or ""),
                limit=int(a.get("limit") or 50),
            ),
            "ragraf_contract_pin_approve": lambda a: f().op_contract_pin_approve(
                op=str(a.get("op") or ""),
                everything=bool(a.get("everything") or False),
                by=str(a.get("by") or ""),
                note=str(a.get("note") or ""),
                kind=str(a.get("kind") or "op"),
            ),
            "ragraf_contract_diff": lambda a: f().op_contract_diff(
                before=str(a.get("before") or ""),
                after=str(a.get("after") or ""),
            ),
            "ragraf_preflight": lambda a: f().op_preflight(
                root=str(a.get("root") or ""),
                sample=int(a.get("sample") or 50),
            ),
            "ragraf_quality_suite": lambda a: f().op_quality_suite(
                label=a.get("label", ""),
                record=bool(a.get("record", True)),
            ),
            "ragraf_quality_diff": lambda a: f().op_quality_diff(
                from_run=int(a.get("from_run") or 0),
                to_run=int(a.get("to_run") or 0),
            ),
            # Прореживание журнала прогонов (ПРОМТ-И10). Инструмент помечен
            # destructiveHint: удаление записей необратимо, и клиент обязан
            # спросить человека хотя бы за счёт этой пометки.
            "ragraf_recheck": lambda a: f().op_recheck(
                paths=str(a.get("paths") or ""),
                claims=str(a.get("claims") or ""),
            ),
            "ragraf_route_question": lambda a: f().op_route_question(
                str(a.get("question") or ""),
                entity=str(a.get("entity") or ""),
            ),
            "ragraf_answer": lambda a: f().op_answer(
                str(a.get("question") or ""),
                mode=str(a.get("mode") or "auto"),
                limit=int(a.get("limit") or 5),
                max_passages=int(a.get("max_passages") or 8),
            ),
            "ragraf_answer_rubric": lambda a: f().op_answer_rubric(
                rubric=str(a.get("rubric") or ""),
                answers=str(a.get("answers") or ""),
                live=bool(a.get("live")),
                limit=int(a.get("limit") or 5),
            ),
            "ragraf_answer_validator_regressions": lambda a: f().op_answer_validator_regressions(
                rubric=str(a.get("rubric") or ""),
                generations=str(a.get("generations") or ""),
            ),
            "ragraf_graph_coverage": lambda a: f().op_graph_coverage(),
            "ragraf_embedding_drift": lambda a: f().op_embedding_drift(
                sample=int(a.get("sample") or 50),
                seed=int(a.get("seed") or 0),
                threshold=(None if a.get("threshold") is None
                           else float(a.get("threshold"))),
            ),
            "ragraf_embedder_manifest": lambda a: f().op_embedder_manifest(
                manifest=str(a.get("manifest") or ""),
                save=bool(a.get("save")),
            ),
            "ragraf_embedding_contract": lambda a: f().op_embedding_contract(
                action=str(a.get("action") or "check"),
                threshold=(None if a.get("threshold") is None
                           else float(a.get("threshold"))),
            ),
            "ragraf_ranking": lambda a: f().op_ranking(
                seeds=str(a.get("seeds") or ""),
                limit=int(a.get("limit") or 20),
                reverse=bool(a.get("reverse")),
                damping=float(a.get("damping") or 0.85),
                iterations=int(a.get("iterations") or 30),
            ),
            "ragraf_communities": lambda a: f().op_communities(
                mode=str(a.get("mode") or "paths"),
                level=int(a.get("level") or 0),
                limit=int(a.get("limit") or 20),
                min_size=int(a.get("min_size") or 0),
                llm=bool(a.get("llm")),
            ),
            "ragraf_bench_run": lambda a: f().op_bench_run(
                path=str(a.get("path") or ""),
                k=int(a.get("k") or 5),
                limit=int(a.get("limit") or 0),
                include_context=bool(a.get("include_context")),
                baseline=str(a.get("baseline") or ""),
                split=str(a.get("split") or "dev"),
                seed=int(a.get("seed") or 0),
                read_position=int(a.get("read_position") or 1),
            ),
            "ragraf_quality_pair": lambda a: f().op_quality_pair(
                from_run=int(a.get("from_run") or 0),
                to_run=int(a.get("to_run") or 0),
                reruns=a.get("reruns"),
            ),
            "ragraf_quality_trace": lambda a: f().op_quality_trace(
                action=str(a.get("action") or "list"),
                case_id=str(a.get("case_id") or ""),
                trace_id=int(a.get("trace_id") or 0),
                session=str(a.get("session") or ""),
                label=str(a.get("label") or ""),
            ),
            "ragraf_quality_prune": lambda a: f().op_quality_prune(
                # Отсутствие `keep` — «из предела журнала»; явный 0 остаётся
                # отказом по причине «удалить всё — не прореживание».
                keep=None if a.get("keep") is None else int(a.get("keep")),
                dry_run=bool(a.get("dry_run", True)),
                confirm=bool(a.get("confirm", False)),
            ),
            "ragraf_invariant_pin": lambda a: f().op_invariant_pin(
                key=str(a.get("key") or ""),
                statement=str(a.get("statement") or ""),
                probe=a.get("probe") or {},
                source=str(a.get("source") or ""),
                anchor=str(a.get("anchor") or ""),
                reason=str(a.get("reason") or ""),
            ),
            "ragraf_invariant_release": lambda a: f().op_invariant_release(
                key=str(a.get("key") or ""),
                reason=str(a.get("reason") or ""),
                anchor=str(a.get("anchor") or ""),
            ),
            "ragraf_invariant_unpin": lambda a: f().op_invariant_unpin(
                key=str(a.get("key") or ""),
                mode=str(a.get("mode") or "release"),
                reason=str(a.get("reason") or ""),
                reindex=bool(a.get("reindex", False)),
            ),
            "ragraf_invariant_list": lambda a: f().op_invariant_list(
                include_retired=bool(a.get("include_retired", False)),
            ),
            "ragraf_invariant_verify": lambda a: f().op_invariant_verify(
                reindex=bool(a.get("reindex", False)),
                record=bool(a.get("record", True)),
            ),
            "ragraf_invariant_mutation": lambda a: f().op_invariant_mutation(
                action=str(a.get("action") or "begin"),
                mutation_id=str(a.get("mutation_id") or ""),
                paths=[str(item) for item in (a.get("paths") or [])],
                note=str(a.get("note") or ""),
                reindex=bool(a.get("reindex", True)),
                on_violation=str(a.get("on_violation") or "rollback"),
            ),
            "ragraf_search": lambda a: f().op_search(
                a.get("query", ""), limit=a.get("limit", 20),
                with_text=bool(a.get("with_text")),
                text_width=int(a.get("text_width", 160)),
                answer=bool(a.get("answer")),
                mode=str(a.get("mode") or "auto"),
                full=bool(a.get("full")),
            ),
            # Поиск «одним ответом» и структура корпуса (P1-1, P1-2).
            "ragraf_search_multi": lambda a: f().op_search_multi(
                a.get("queries") or [], limit=a.get("limit", 20),
                scope=a.get("scope"), regex=bool(a.get("regex")),
                answer=bool(a.get("answer")),
            ),
            "ragraf_corpora_map": lambda a: f().op_corpora_map(
                context=a.get("context", "") or "",
                check_stale=bool(a.get("check_stale", False)),
                detail=bool(a.get("detail", False)),
            ),
            "ragraf_search_corpora": lambda a: f().op_search_corpora(
                a.get("query", ""),
                corpora=list(a.get("corpora") or []),
                context=a.get("context", "") or "",
                limit_per_corpus=int(a.get("limit_per_corpus") or 3),
                workers=int(a.get("workers") or 8),
                budget_ms=int(a.get("budget_ms") or 4000),
                check_stale=bool(a.get("check_stale", True)),
            ),
            "ragraf_duplicates": lambda a: f().op_duplicates(
                scope=a.get("scope"), limit=a.get("limit", 100)
            ),
            "ragraf_entrypoints": lambda a: f().op_entrypoints(
                path=a.get("path"), scope=a.get("scope"), limit=a.get("limit", 200)
            ),
            "ragraf_dead_code": lambda a: f().op_dead_code(
                scope=a.get("scope"), limit=a.get("limit", 200),
                full=bool(a.get("full")),
            ),
            "ragraf_diff": lambda a: f().op_diff(
                since=a.get("since"), limit=a.get("limit", 50)
            ),
            "ragraf_excludes": lambda a: f().op_excludes(
                action=a.get("action", "show"), dirs=a.get("dirs", ""),
                force=bool(a.get("force")),
            ),
            "ragraf_note": lambda a: f().op_note(
                a.get("text", ""), task=a.get("task", ""),
                tags=list(a.get("tags") or []), path=a.get("path", ""),
            ),
            "ragraf_notes": lambda a: f().op_notes(
                task=a.get("task"), query=a.get("query"), limit=a.get("limit", 50)
            ),
            "ragraf_task_stats": lambda a: f().op_task_stats(
                task=a.get("task"), fmt=a.get("format", "markdown"),
                limit=a.get("limit", 10),
            ),
            "ragraf_task": lambda a: f().op_task_set(
                a.get("name", ""), clear=bool(a.get("clear")),
            ),
            "ragraf_symbol": lambda a: f().op_symbol(
                a.get("name", ""), path=a.get("path"), limit=a.get("limit", 20),
                answer=bool(a.get("answer")), full=bool(a.get("full")),
            ),
            "ragraf_references": lambda a: f().op_references(
                a.get("fqn", ""), limit=a.get("limit", 100),
                min_confidence=a.get("min_confidence"),
            ),
            "ragraf_callers": lambda a: f().op_callers(
                a.get("fqn", ""), depth=a.get("depth", 1),
                hard_only=bool(a.get("hard_only")), limit=a.get("limit", 100),
                answer=bool(a.get("answer")),
                min_confidence=a.get("min_confidence"),
                full=bool(a.get("full")),
            ),
            "ragraf_callees": lambda a: f().op_callees(
                a.get("fqn", ""), depth=a.get("depth", 1),
                hard_only=bool(a.get("hard_only")), limit=a.get("limit", 100),
                min_confidence=a.get("min_confidence"),
            ),
            "ragraf_edge_evidence": lambda a: f().op_edge_evidence(
                a.get("fqn", ""), kind=a.get("kind"), limit=a.get("limit", 200)
            ),
            "ragraf_impact": lambda a: f().op_impact(
                a.get("target", ""), mode=a.get("mode", "full"),
                depth=a.get("depth", 3), limit=a.get("limit", 200),
                answer=bool(a.get("answer")),
                min_confidence=a.get("min_confidence"),
            ),
            "ragraf_slice": lambda a: f().op_slice(
                a.get("fqn", ""), direction=a.get("direction", "back"),
                limit=a.get("limit", 200),
                min_confidence=a.get("min_confidence"),
            ),
            "ragraf_code": lambda a: f().op_code(
                fqn=a.get("fqn"), path=a.get("path"),
                style=a.get("style", "compact"), limit=a.get("limit", 5),
                entry_ids=a.get("entry_ids"),
                start=a.get("start"), end=a.get("end"),
                source=a.get("source", "auto"),
                include_containers=bool(a.get("include_containers")),
                full=bool(a.get("full")),
            ),
            "ragraf_repo_map": lambda a: f().op_repo_map(
                scope=a.get("scope"), budget_tokens=a.get("budget_tokens", 2000),
                detail=a.get("detail", "normal"),
            ),
            "ragraf_grep": lambda a: f().op_grep(
                pattern=a.get("pattern", ""), path=a.get("path"),
                ignore_case=bool(a.get("ignore_case")),
                all_hits=bool(a.get("all_hits", True)),
                limit=int(a.get("limit") or 0),
            ),
            "ragraf_schema": lambda a: f().op_schema(
                table=a.get("table"), limit=a.get("limit", 200)
            ),
            "ragraf_table_usage": lambda a: f().op_table_usage(
                a.get("table", ""), limit=a.get("limit", 200), mode=a.get("mode", "all")
            ),
            # Трассировка решений о правах (U6): точки применения и поведение
            # по умолчанию. Дефект с расширением прав был невидим при обычном чтении
            # кода, потому что лежал в большой ветви switch.
            "ragraf_policy_trace": lambda a: f().op_policy_trace(
                a.get("symbol", ""), action=a.get("action"),
                depth=a.get("depth", 3), limit=a.get("limit", 300),
                min_confidence=a.get("min_confidence"),
            ),
            "ragraf_routes": lambda a: f().op_routes(
                path=a.get("path"), limit=a.get("limit", 200)
            ),
            # Сверка плана записи со схемой (U1): вызов ДО сохранения закрывает
            # ошибки вроде «Unknown column», которые иначе видны только при запуске.
            # Классы оформления: где определён, где использован, что расходится.
            # 32 класса подсистемы agreements использовались в разметке внутри
            # PHP и не имели ни одного правила в стилях — теперь это видно.
            "ragraf_class_usage": lambda a: f().op_class_usage(
                name=a.get("name"), limit=a.get("limit", 200),
                mode=a.get("mode", "all")
            ),
            # Слой живых баз данных: структура, связи, примеры, сверки.
            # Источник — сама СУБД, а не миграции (для миграций есть ragraf_schema).
            "ragraf_db_schema": lambda a: f().op_db_schema(
                table=a.get("table"), database=a.get("database"),
                limit=a.get("limit", 200),
            ),
            "ragraf_db_table": lambda a: f().op_db_table(
                a.get("table", ""), database=a.get("database"),
            ),
            "ragraf_db_relations": lambda a: f().op_db_relations(a.get("table", "")),
            "ragraf_db_sample": lambda a: f().op_db_sample(
                a.get("table", ""), database=a.get("database"),
            ),
            "ragraf_db_drift": lambda a: f().op_db_drift(
                previous_rev=a.get("previous_rev"),
            ),
            "ragraf_db_cross": lambda a: f().op_db_cross(),
            # Сверка замысла и кода по FQN: манифест пишет проект, операция
            # только читает его и индекс. Нет манифеста — found=false, код 0.
            "ragraf_contract_drift": lambda a: f().op_contract_drift(
                manifest_path=a.get("manifest_path"),
                source=str(a.get("source") or "manifest"),
            ),
            "ragraf_write_check": lambda a: f().op_write_check(
                a.get("table", ""),
                list(a.get("columns") or []),
                operation=(a.get("operation") or "insert"),
                values=a.get("values"),
            ),
            "ragraf_usage": lambda a: self._op_usage(a),
            # Свежесть индекса и реестр разработок (сторож контрольных сумм).
            "ragraf_freshness": lambda a: f().op_freshness(force=bool(a.get("force"))),
            "ragraf_catalog": lambda a: f().op_catalog(),
            "ragraf_route": lambda a: f().op_route(
                a.get("query", ""), limit=a.get("limit", 10),
                verify=bool(a.get("verify", True)),
            ),
            "ragraf_neighbors": lambda a: f().op_neighbors(
                query=str(a.get("query") or ""),
                name=str(a.get("name") or ""),
                limit=int(a.get("limit", 20)),
                per_corpus=int(a.get("per_corpus", 5)),
                stack=a.get("stack"),
                min_shared=int(a.get("min_shared", 1)),
                with_text=bool(a.get("with_text", True)),
                verify=bool(a.get("verify", True)),
                kinds=([str(a["kind"])] if a.get("kind") else None),
            ),
            # Приведение корпуса в актуальное состояние: проверяет сумму и
            # пересобирает индекс при расхождении. Вызывается первым шагом.
            "ragraf_use_project": lambda a: self._op_use_project(a),
            "ragraf_ensure": lambda a: self._op_ensure(a),
            "ragraf_live_read": lambda a: f().op_live_read(
                a.get("path", ""), start=a.get("start"), end=a.get("end"),
                full=bool(a.get("full")),
            ),
            "ragraf_drift_ack": lambda a: f().op_drift_ack(
                [int(x) for x in (a.get("entry_ids") or [])], note=a.get("note")
            ),
            # Хранилище секретов: своя точка входа, потому что это не факт
            # индекса и не фасадная операция корпуса.
            "ragraf_secret_list": lambda a: self._op_vault("secret_list", a),
            "ragraf_secret_show": lambda a: self._op_vault("secret_show", a),
            "ragraf_secret_reveal": lambda a: self._op_vault("secret_reveal", a),
            "ragraf_secret_set": lambda a: self._op_vault("secret_set", a),
            "ragraf_secret_grant": lambda a: self._op_vault("secret_grant", a),
            "ragraf_secret_revoke": lambda a: self._op_vault("secret_revoke", a),
            "ragraf_secret_delete": lambda a: self._op_vault("secret_delete", a),
            # Брокер секретов (этап И18): через фасад, потому что гейт издания
            # один и стоит на `op_*`. Значение проходит в ответ и не пишется ни
            # в журнал обращений, ни в журнал доступа.
            "ragraf_broker_issue": lambda a: f().op_broker_issue(
                secret=str(a.get("secret") or ""),
                agent=str(a.get("agent") or ""),
                ttl_minutes=int(a.get("ttl_minutes") or 0),
                reason=str(a.get("reason") or ""),
                reveal=bool(a.get("reveal", True)),
            ),
            "ragraf_broker_rotate": lambda a: f().op_broker_rotate(
                secret=str(a.get("secret") or ""),
                mode=str(a.get("mode") or "status"),
                every_days=int(a.get("every_days") or 0),
                value=str(a.get("value") or ""),
                reason=str(a.get("reason") or ""),
            ),
            "ragraf_secret_policy": lambda a: self._op_vault("secret_policy", a),
            "ragraf_fact_store": lambda a: f().op_fact_store(
                subject=str(a.get("subject") or ""),
                predicate=str(a.get("predicate") or ""),
                value=str(a.get("value") or ""),
                namespace=str(a.get("namespace") or "default"),
                confidence=float(a.get("confidence") or 1.0),
                ttl_days=(None if a.get("ttl_days") is None else int(a.get("ttl_days"))),
                ttl_class=str(a.get("ttl_class") or ""),
                tags=str(a.get("tags") or ""),
                path=str(a.get("path") or ""),
                task=str(a.get("task") or ""),
                source_kind=str(a.get("source_kind") or ""),
                source_ref=str(a.get("source_ref") or ""),
                stated_at=float(a.get("stated_at") or 0.0),
                author=str(a.get("author") or ""),
                importance=int(a.get("importance") or 5),
                reason=str(a.get("reason") or ""),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_recall": lambda a: f().op_fact_recall(
                query=str(a.get("query") or ""),
                namespace=str(a.get("namespace") or ""),
                tags=str(a.get("tags") or ""),
                include_expired=bool(a.get("include_expired", False)),
                include_pending=bool(a.get("include_pending", False)),
                limit=int(a.get("limit") or 50),
                order_by=str(a.get("order_by") or "updated"),
                min_confidence=float(a.get("min_confidence") or 0.0),
                as_of=("" if a.get("as_of") is None else str(a.get("as_of"))),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_recall_many": lambda a: f().op_fact_recall_many(
                scopes=str(a.get("scopes") or ""),
                query=str(a.get("query") or ""),
                namespace=str(a.get("namespace") or ""),
                tags=str(a.get("tags") or ""),
                include_expired=bool(a.get("include_expired", False)),
                include_pending=bool(a.get("include_pending", False)),
                limit=int(a.get("limit") or 50),
                order_by=str(a.get("order_by") or "updated"),
                min_confidence=float(a.get("min_confidence") or 0.0),
                as_of=("" if a.get("as_of") is None else str(a.get("as_of"))),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_observe": lambda a: f().op_fact_observe(
                fact_id=str(a.get("fact_id") or ""),
                source_kind=str(a.get("source_kind") or ""),
                source_ref=str(a.get("source_ref") or ""),
                stated_at=float(a.get("stated_at") or 0.0),
                author=str(a.get("author") or ""),
                note=str(a.get("note") or ""),
                expected_version=(None if a.get("expected_version") is None
                                  else int(a.get("expected_version"))),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_replace": lambda a: f().op_fact_replace(
                fact_id=str(a.get("fact_id") or ""),
                value=str(a.get("value") or ""),
                reason=str(a.get("reason") or ""),
                confidence=(None if a.get("confidence") is None
                            else float(a.get("confidence"))),
                ttl_days=(None if a.get("ttl_days") is None
                          else int(a.get("ttl_days"))),
                expected_version=(None if a.get("expected_version") is None
                                  else int(a.get("expected_version"))),
                importance=(None if a.get("importance") is None
                            else int(a.get("importance"))),
                valid_to=str(a.get("valid_to") or ""),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_forget": lambda a: f().op_fact_forget(
                fact_id=str(a.get("fact_id") or ""),
                reason=str(a.get("reason") or ""),
                expected_version=(None if a.get("expected_version") is None
                                  else int(a.get("expected_version"))),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_history": lambda a: f().op_fact_history(
                fact_id=str(a.get("fact_id") or ""),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_neighbors": lambda a: f().op_fact_neighbors(
                fact_id=str(a.get("fact_id") or ""),
                depth=int(a.get("depth") or 1),
                include_pending=bool(a.get("include_pending", False)),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_approve": lambda a: f().op_fact_approve(
                fact_id=str(a.get("fact_id") or ""),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_reject": lambda a: f().op_fact_reject(
                fact_id=str(a.get("fact_id") or ""),
                reason=str(a.get("reason") or ""),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_consolidate": lambda a: f().op_fact_consolidate(
                candidates=str(a.get("candidates") or ""),
                dry_run=bool(a.get("dry_run", True)),
                max_outputs=int(a.get("max_outputs") or 3),
                confirm_derived_depth=bool(a.get("confirm_derived_depth", False)),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_asof": lambda a: f().op_fact_asof(
                at=str(a.get("at") if a.get("at") is not None else ""),
                namespace=str(a.get("namespace") or ""),
                subject=str(a.get("subject") or ""),
                predicate=str(a.get("predicate") or ""),
                limit=int(a.get("limit") or 50),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_timeline": lambda a: f().op_fact_timeline(
                fact_id=str(a.get("fact_id") or ""),
                namespace=str(a.get("namespace") or ""),
                subject=str(a.get("subject") or ""),
                predicate=str(a.get("predicate") or ""),
                limit=int(a.get("limit") or 200),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_supersede": lambda a: f().op_fact_supersede(
                fact_id=str(a.get("fact_id") or ""),
                value=str(a.get("value") or ""),
                reason=str(a.get("reason") or ""),
                valid_to=str(a.get("valid_to") or ""),
                confidence=(None if a.get("confidence") is None
                            else float(a.get("confidence"))),
                ttl_days=(None if a.get("ttl_days") is None
                          else int(a.get("ttl_days"))),
                expected_version=(None if a.get("expected_version") is None
                                  else int(a.get("expected_version"))),
                importance=(None if a.get("importance") is None
                            else int(a.get("importance"))),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_contradictions": lambda a: f().op_fact_contradictions(
                namespace=str(a.get("namespace") or ""),
                subject=str(a.get("subject") or ""),
                min_confidence=float(a.get("min_confidence") if a.get("min_confidence") is not None else 0.8),
                limit=int(a.get("limit") or 200),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_export": lambda a: f().op_fact_export(
                namespace=str(a.get("namespace") or ""),
                subject=str(a.get("subject") or ""),
                fact_id=str(a.get("fact_id") or ""),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_fact_erase": lambda a: f().op_fact_erase(
                fact_id=str(a.get("fact_id") or ""),
                subject=str(a.get("subject") or ""),
                namespace=str(a.get("namespace") or ""),
                reason=str(a.get("reason") or ""),
                confirm=bool(a.get("confirm", False)),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_source_add": lambda a: f().op_source_add(
                kind=str(a.get("kind") or ""),
                locator=str(a.get("locator") or ""),
                consent_ref=str(a.get("consent_ref") or ""),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_source_import": lambda a: f().op_source_import(
                source_id=str(a.get("source_id") or ""),
                limit=int(a.get("limit") or 0),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_source_status": lambda a: f().op_source_status(
                source_id=str(a.get("source_id") or ""),
                scope_id=str(a.get("scope_id") or ""),
                cross_scope=str(a.get("cross_scope") or ""),
            ),
            "ragraf_skill_catalog": lambda a: f().op_skill_catalog(),
            "ragraf_skill_load": lambda a: f().op_skill_load(
                name=str(a.get("name") or ""),
                offset=int(a.get("offset") or 0),
                limit=int(a.get("limit") or 0),
            ),
            "ragraf_skill_reference": lambda a: f().op_skill_reference(
                name=str(a.get("name") or ""),
                file=str(a.get("file") or ""),
            ),
            "ragraf_skill_sources": lambda a: f().op_skill_sources(
                extra=str(a.get("skill_dir") or ""),
            ),
            "ragraf_skill_entry": lambda a: f().op_skill_entry(
                uri=str(a.get("uri") or ""),
            ),
            "ragraf_skill_export": lambda a: f().op_skill_export(
                bundle=str(a.get("bundle") or ""),
                source=str(a.get("source") or ""),
                skills=str(a.get("skills") or ""),
                instructions=str(a.get("instructions") or ""),
                out=str(a.get("out") or ""),
                agent_id=str(a.get("agent_id") or ""),
                agent_name=str(a.get("agent_name") or ""),
                agent_body=str(a.get("agent_body") or ""),
                extra=str(a.get("skill_dir") or ""),
                http_catalog=bool(a.get("http_catalog")),
                base_url=str(a.get("base_url") or ""),
            ),
            "ragraf_skill_import": lambda a: f().op_skill_import(
                bundle=str(a.get("bundle") or ""),
                to=str(a.get("to") or ""),
                materialize=bool(a.get("materialize")),
                on_conflict=str(a.get("on_conflict") or "skip"),
                project=bool(a.get("project")),
                with_agent=bool(a.get("with_agent", True)),
                dry_run=bool(a.get("dry_run", True)),
            ),
            "ragraf_skill_verify": lambda a: f().op_skill_verify(
                bundle=str(a.get("bundle") or ""),
            ),
            "ragraf_skill_sign": lambda a: f().op_skill_sign(
                bundle=str(a.get("bundle") or ""),
                key=str(a.get("key") or ""),
            ),
        }

    def _op_vault(self, op: str, args: dict) -> dict:
        """Операция хранилища секретов (реализация — ``vault_ops``).

        Зачем тонкая обёртка. Сервер не должен знать про права и шифрование:
        второе место, где решается «кому можно», неизбежно разойдётся с первым.
        Здесь только имя агента (``self.agent``) и передача аргументов.
        """
        from . import vault_ops

        handler = getattr(vault_ops, op, None)
        if handler is None:
            return {"op": f"secret_{op}", "found": False,
                    "error": {"code": "unknown_operation", "message": op}}
        return handler(self, args)

    def _op_usage(self, args: dict) -> dict:
        """Статистика обращений — в общем конверте ответа.

        Зачем обёртка, а не прямой `usage_summary`. Сводка журнала — «сырой»
        словарь (`calls_total`, `by_agent`, `filter`): её читают CLI
        (`cli.py`), админ-панель (`admin_server.py`) и проверки, и менять её
        форму нельзя. Но ответ ИНСТРУМЕНТА обязан нести конверт контракта
        (`op`, `index_rev`, `capability`, `provenance`, `found`): клиент
        проверяет `outputSchema`, где `op` обязателен, и без него отбрасывает
        ответ ЦЕЛИКОМ. Замерено 13.10.2026 в HARNESS: агент вместо данных
        получал «Structured content does not match the tool's output schema:
        data must have required property 'op'», а шапка текстового блока
        печатала `op=None rev=None capability=None provenance=None found=None`.
        Источник данных остаётся один — `usage_summary`.

        `scope=session` отвечает на вопрос «видит ли журнал МОИ вызовы»: до
        этого проверить его было нечем (замер: 12 вызовов за ход не изменили
        сводку) — B7. Фильтры по агенту: агент может спросить «сколько работал
        я» или «сколько работали все агенты AutoClaw».

        Оговорка о смысле числа, чтобы его не прочитали как «число моих
        вызовов»: журнал считает ОПЕРАЦИИ фасада, а не вызовы инструментов.
        `ragraf_context` читает статус и потому виден как `index_status`;
        `ragraf_ensure` и `ragraf_usage` в журнал не пишутся вовсе. Поэтому
        `calls_in_session` не равен числу обращений агента — различие измерено
        и нарочно не «исправляется» подгонкой числа.
        """
        f = self.facade
        env = f().make_env("usage")
        env.result = f().usage_summary(
            since_session=False,
            agent=args.get("agent"),
            agent_kind=args.get("agent_kind"),
            scope=args.get("scope") or "all",
            session_id=args.get("session_id"),
        )
        env.found = True
        return env.to_dict()

    def _op_use_project(self, args: dict) -> dict:
        """Выбрать корпус по имени разработки в реестре или по каталогу проекта.

        Разрешение намеренно неброское: непонятный корпус — это честный отказ
        с подсказкой, а не выбор «похожего» проекта: агент, работающий не с тем
        корпусом, выдаёт чужие факты за свои.
        """
        from . import ensure as ensure_mod
        from .catalog import Catalog

        target = str(args.get("project") or "").strip()
        if not target:
            env = self.facade().make_env("use_project")
            env.found = False
            env.error = "не указан корпус: нужен аргумент project"
            return env.to_dict()

        config_path: str | None = None
        resolved: str | None = None

        # 1. Имя разработки в реестре. Регистр не важен: имя приходит от человека.
        try:
            catalog = Catalog()
            entries = catalog.entries()
        except Exception:  # noqa: BLE001 — реестр недоступен: пробуем путь
            catalog = None
            entries = {}

        for category, entry in entries.items():
            if str(category).lower() == target.lower():
                candidate = Path(entry.get("config", ""))
                if candidate.is_file():
                    config_path = str(candidate)
                    resolved = str(entry.get("root") or category)
                break

        # 2. Путь к каталогу проекта: корпус берётся из реестра по КОРНЮ, а для
        # чужого проекта с непустым `.ragraf` годится и конфиг рядом с корнем.
        if config_path is None:
            root = Path(target)
            if root.is_dir():
                category = None
                if catalog is not None:
                    try:
                        category = catalog.category_for_root(root)
                    except Exception:  # noqa: BLE001
                        category = None
                if category:
                    entry = catalog.get(category)
                    if entry is not None and Path(entry.config).is_file():
                        config_path = str(entry.config)
                        resolved = str(entry.root)
                if config_path is None:
                    outcome = ensure_mod.ensure(root, create=False, index=False)
                    if outcome.config and Path(outcome.config).is_file():
                        config_path = str(outcome.config)
                        resolved = str(outcome.root)

        if config_path is None:
            env = self.facade().make_env("use_project")
            env.found = False
            env.error = (
                f"корпус не найден: «{target}» нет в реестре и это не каталог проекта. "
                "Список разработок даёт операция catalog."
            )
            return env.to_dict()

        data = self.set_project(config_path)
        t0 = time.perf_counter()
        env = self.facade().make_env("use_project")
        env.result = data
        env.found = True
        if resolved:
            env.result["root"] = resolved
        # Операция меняет корпус сервера и тоже живёт вне фасада: без этой
        # записи нельзя было бы увидеть, каким проектом агент работал.
        try:
            self.facade().record_external_call(
                "use_project", env.to_dict(), (time.perf_counter() - t0) * 1000.0
            )
        except Exception:  # noqa: BLE001
            pass
        return env.to_dict()

    def _op_context(self, args: dict) -> dict:
        """Какой корпус выбран, на каком основании и насколько ему можно верить.

        Зачем отдельная операция (B1). Конфигурация MCP-клиента задаёт рабочий
        каталог дочернего процесса (`cwd`), поэтому корпус определяется по
        каталогу ПРОЦЕССА, а не по проекту задачи. Замерено в HARNESS: `cwd`
        указывал на RAGRAF, задача была о другом проекте, и факты о чужом
        репозитории приходили МОЛЧА. Ни один инструмент не отвечал на вопрос
        «о каком проекте мне сейчас отвечают» — теперь отвечает этот.

        Работает и без выбранного корпуса: это первое, что вызывают, когда
        непонятно, с чем работаешь, поэтому отказ здесь был бы вреден.
        """
        probe = bool(args.get("probe", True))
        payload: dict[str, Any] = {
            "op": "context",
            "index_rev": None,
            "capability": "unknown",
            "provenance": "index",
            "drift": {},
            "limits": [],
            "result": {},
            "stale_warnings": [],
            "found": False,
            "corpus": self._corpus_block(),
        }
        payload["corpus_source"] = self.corpus_source
        payload["corpus_confirmed"] = bool(payload["corpus"].get("confirmed"))
        payload["roots_from_client"] = list(self.roots)
        payload["corpus_mismatch"] = list(self.corpus_mismatch)
        # Отпечаток и число инструментов — здесь тоже: расхождение «в исходнике
        # 30, у клиента 24» объясняется устаревшим живым процессом, и увидеть
        # это можно, только имея отпечаток рядом с ответом.
        payload["build"] = self.build
        # КОД НА ДИСКЕ ПРОТИВ КОДА В ПРОЦЕССЕ. Живой сервер держит модули,
        # загруженные при старте, и правка исходников его не меняет — это
        # измерено не раз (см. `build_fingerprint`). Молчать об этом нельзя:
        # агент получает ответ от кода, которого уже нет на диске.
        drift = self.code_drift()
        payload["code_stale"] = bool(drift)
        if drift:
            payload["code_stale_reason"] = drift
        payload["tools"] = len(self._tools_list()["tools"])
        # Издание и его возможности — в конверте контекста тоже: это первое, что
        # вызывают, когда непонятно, с чем работаешь, и «что мне разрешено»
        # относится к тому же вопросу. Набор берётся тем же кодом, что и в поле
        # `edition` остальных ответов, поэтому разойтись с ними не может.
        try:
            from . import edition as edition_mod

            edition_state = edition_mod.resolve()
            payload["edition"] = edition_state.effective
            payload["features"] = list(edition_state.features)
            if edition_state.notes:
                payload["edition_notes"] = list(edition_state.notes)
        except Exception as exc:  # noqa: BLE001 — контекст обязан ответить всегда
            payload["edition"] = "unresolved"
            payload["features"] = []
            payload["edition_notes"] = [
                f"слой изданий не разрешён: {type(exc).__name__}: {exc}"
            ]
        if not self.config_path:
            payload["note"] = (
                "корпус не выбран: список разработок даёт ragraf_catalog, "
                "выбор — ragraf_use_project"
            )
            return payload
        try:
            status = self.facade().op_index_status()
        except Exception as exc:  # noqa: BLE001 — контекст обязан ответить всегда
            payload["error"] = f"{type(exc).__name__}: {exc}"
            return payload
        res = status.get("result") or {}
        payload["found"] = True
        payload["index_rev"] = status.get("index_rev")
        payload["capability"] = status.get("capability")
        payload["drift"] = status.get("drift") or {}
        payload["limits"] = status.get("limits") or []
        payload["stale_warnings"] = list(status.get("stale_warnings") or [])
        payload["freshness"] = status.get("freshness")
        payload["result"] = {
            "project": res.get("project"),
            "root": res.get("root"),
            "rev": (res.get("rev") or {}).get("rev_id"),
            "coverage": res.get("coverage"),
            "vector_available": res.get("vector_available"),
            "embedding_model": res.get("embedding_model"),
        }
        # Ревизия, заявленная реестром, против диска (registry-index-consistency).
        # Расхождение видно полем catalog_consistency и предупреждением, а не
        # тихой разницей двух ответов.
        try:
            from .catalog import Catalog

            cat_name = str((payload.get("corpus") or {}).get("category") or "")
            entry = Catalog().get(cat_name) if cat_name else None
            disk_rev = str((res.get("rev") or {}).get("rev_id")
                           or payload.get("index_rev") or "")
            claimed = str(entry.rev_id or "") if entry is not None else ""
            mismatch = bool(entry is not None and claimed != disk_rev)
            reason = ("" if not mismatch else
                      f"реестр называет ревизию {claimed or '(пусто)'}, "
                      f"диск — {disk_rev or '(пусто)'}: расхождение учёта")
            payload["catalog_consistency"] = {
                "catalog_rev": claimed, "disk_rev": disk_rev,
                "mismatch": mismatch, "reason": reason,
            }
            if mismatch:
                payload["stale_warnings"].append({
                    "path": "", "reason": reason, "suggest": "ragraf_ensure"})
        except Exception as exc:  # noqa: BLE001 — контекст обязан ответить всегда
            payload["catalog_consistency"] = {
                "mismatch": None, "reason": f"сверка не выполнена: {type(exc).__name__}"}
        if probe:
            try:
                fresh = self.facade().op_freshness(force=bool(args.get("force")))
                payload["freshness"] = fresh.get("result")
                payload["stale"] = bool((fresh.get("result") or {}).get("stale"))
            except Exception as exc:  # noqa: BLE001
                payload["freshness"] = {"checked": False, "stale": True,
                                        "warning": type(exc).__name__}
                payload["stale"] = True
        # Расхождение корней клиента с выбранным корпусом идёт в те же
        # предупреждения: агент читает их одним полем, а не тремя.
        for root in self.corpus_mismatch:
            payload["stale_warnings"].append({
                "path": root,
                "reason": "корень клиента не входит в выбранный корпус",
                "suggest": "ragraf_use_project",
            })
        self._warn_if_stale(payload)
        return payload

    def code_drift(self) -> str:
        """Расхождение кода: живой процесс собран раньше, чем файлы на диске.

        Сравнение стоит чтения всех модулей пакета, поэтому результат
        запоминается на 30 секунд: ответ не должен платить за проверку на
        каждом вызове, но и молчать полчаса нельзя.
        """
        now = time.time()
        if now - getattr(self, "_code_checked_at", 0.0) < 30.0:
            return getattr(self, "_code_drift", "")
        self._code_checked_at = now
        current = build_fingerprint()
        if current == self.build:
            self._code_drift = ""
            return ""
        self._code_drift = (
            f"процесс работает на коде сборки {self.build}, на диске {current}: "
            "правки исходников не действуют до перезапуска сервера")
        return self._code_drift

    def _warn_if_stale(self, payload: dict) -> None:
        """Поднять устаревание корпуса в `stale_warnings`, а значит и в текст.

        Измеренный дефект 06.11.2026: `freshness` несла `stale: true` и готовую
        причину («индекс старше 295 мин: пересбор стоит ~335 с при бюджете
        120 с»), но `stale_warnings` оставался ПУСТ, а модель видит только
        текстовую сводку — то есть агент получал «found=True, provenance=index»
        и не знал, что факты отстали. Молчание здесь — тот самый «зелёный
        ответ, который ничего не осмотрел».
        """
        fresh = payload.get("freshness")
        # СТАРЫЙ КОД В ЖИВОМ ПРОЦЕССЕ — тем же полем предупреждений.
        # Ответ от кода, которого на диске уже нет, — тот же класс, что и
        # «факты отстали»: агент видит „found=True“ и не знает, что правка
        # не действует до перезапуска.
        drift = self.code_drift()
        if drift:
            payload["code_stale"] = True
            payload["code_stale_reason"] = drift
            warnings = payload.setdefault("stale_warnings", [])
            if not any(isinstance(item, dict) and str(item.get("reason") or "") == drift
                       for item in warnings):
                warnings.append({"path": "", "reason": drift, "suggest": "restart"})
        if not isinstance(fresh, dict):
            return
        # ОГРАНИЧЕНИЕ СВЕРКИ — ТОЖЕ ПРЕДУПРЕЖДЕНИЕ.
        # Замер 06.11.2026: в процессе с отведённым каталогом состояния
        # свежесть НЕ ПРОВЕРЯЕТСЯ (индекс принадлежит другому каталогу), и
        # ответ молчал об этом: модель видела только `found=True`.
        limitation = str(fresh.get("freshness_limitation") or "")
        if limitation and not fresh.get("stale"):
            warnings = payload.setdefault("stale_warnings", [])
            for item in warnings:
                if isinstance(item, dict) and str(item.get("reason") or "") == limitation:
                    return
            warnings.append({"path": "", "reason": limitation,
                             "suggest": "ragraf_ensure"})
            return
        if not fresh.get("stale"):
            return
        reason = str(fresh.get("warning") or fresh.get("note")
                     or "индекс устарел: факты могут не соответствовать коду")
        result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
        root = (payload.get("corpus") or {}).get("root") or result.get("root") or ""
        warnings = payload.setdefault("stale_warnings", [])
        for item in warnings:
            if isinstance(item, dict) and str(item.get("reason") or "") == reason:
                return
        warnings.append({"path": root, "reason": reason, "suggest": "ragraf_reindex"})

    def _op_ensure(self, args: dict) -> dict:
        """Привести корпус в актуальное состояние.

        Своей реализации операции у фасада нет: фасад читает готовый индекс,
        а `ensure` может его изменить. Поэтому вызывается модуль `ensure`
        напрямую, а результат заворачивается в тот же конверт, что отдают
        операции фасада — иначе агент получал бы два разных формата ответа
        на одну и ту же задачу «актуален ли индекс».
        """
        from . import ensure as ensure_mod

        f = self.facade
        root = args.get("root")

        if not root:
            # Без аргумента проверяется СВОЙ корпус: сервер привязан к одному
            # конфигу, и это основной случай — «актуален ли индекс проекта,
            # с которым я работаю».
            outcome = ensure_mod.ensure(
                Path(self.config().root),
                create=False,
                index=not args.get("no_index"),
                force_reindex=bool(args.get("force")),
            )
        else:
            outcome = ensure_mod.ensure(
                Path(root),
                create=not args.get("no_create"),
                index=not args.get("no_index"),
                force_reindex=bool(args.get("force")),
            )

        data = outcome.to_dict()
        t0 = time.perf_counter()
        env = f().make_env("ensure")
        env.result = data
        env.found = data["status"] not in ("not_a_project", "error")
        if not env.found:
            env.extra["note"] = data["reason"]
        # После реиндексации фасад пересоздаётся: он держит дескриптор файла
        # графа и кэш ревизии, поэтому без пересоздания следующие операции
        # отдавали бы факты прежней ревизии — тот самый дефект, ради которого
        # заведён сторож.
        if data["status"] in ("reindexed", "created"):
            try:
                self._reset_facade()
                # Фасад создаётся заново ленивым свойством; свежесть берётся уже
                # у нового экземпляра, поэтому в ответе видна новая ревизия.
                env.freshness = self.facade().op_freshness(force=True).get("result")
            except Exception:  # noqa: BLE001 — пересоздание не должно ронять ответ
                pass
        # Журнал статистики: `ensure` — первый шаг работы агента по правилам,
        # поэтому он обязан быть виден в сводке. Фасадная обёртка его не
        # покрывает (операция живёт в сервере), запись идёт явно.
        try:
            self.facade().record_external_call(
                "ensure", env.to_dict(), (time.perf_counter() - t0) * 1000.0
            )
        except Exception:  # noqa: BLE001
            pass
        payload = env.to_dict()
        self._warn_if_stale(payload)
        return payload

    def _notify_progress(self, progress_id: Any, progress: float, message: str) -> None:
        """Уведомление о ходе — ТОЛЬКО по запросу клиента.

        Клиент HARNESS не передаёт `progressToken` (замерено по его коду), а
        незапрошенное уведомление о ходе он превращает в ОШИБКУ «получено
        уведомление о ходе для неизвестного токена». Поэтому механизм
        поддержан, но молчит, пока его не попросят: уведомление без токена
        навредило бы, а не помогло.
        """
        try:
            self.send({
                "jsonrpc": "2.0",
                "method": "notifications/progress",
                "params": {PROGRESS_FIELD: progress_id, "progress": progress,
                           "total": 1.0, "message": message},
            })
        except Exception:  # noqa: BLE001 — уведомление не должно ронять вызов
            pass

    def _brief_view(self, data: dict) -> dict:
        """Краткий вид ответа — общее правило обоих каналов.

        Тело живёт в `src/ragraf/brief.py`: тот же режим есть у CLI (`--brief`),
        и две копии правила разошлись бы молча. Замеренные размеры, из которых
        он вырос (`catalog` ≈ 10,3 КБ, `index_status` ≈ 3,4 КБ), названы там же.
        """
        from .brief import brief_view

        return brief_view(data)

    # ---------------- формат ответов ----------------

    def _content(self, data: dict) -> dict:
        """Ответ инструмента: машиночитаемый JSON + короткая сводка для чтения.

        Сводка ставится первой: агент видит ревизию, режим и предупреждения об
        устаревании ДО самих данных, а не после.
        """
        warnings = data.get("stale_warnings") or []
        parts = [
            f"op={data.get('op')} rev={data.get('index_rev')} "
            f"capability={data.get('capability')} provenance={data.get('provenance')} "
            f"found={data.get('found')}"
        ]
        # Корпус — сразу после конверта: при источнике "auto" он определён по
        # рабочему каталогу ПРОЦЕССА, и молчать об этом нельзя (B1).
        corpus = data.get("corpus") or {}
        if corpus:
            parts.append(
                f"КОРПУС: {corpus.get('category') or '?'} "
                f"({corpus.get('root') or '—'}) источник={corpus.get('source')} "
                f"подтверждён={corpus.get('confirmed')}"
            )
            if not corpus.get("confirmed", True):
                parts.append(
                    "ВНИМАНИЕ: корпус определён по рабочему каталогу процесса, а не "
                    "по проекту задачи. Если задача о другом проекте — вызовите "
                    "ragraf_context, затем ragraf_use_project"
                )
        drift = data.get("drift") or {}
        if drift.get("entries"):
            parts.append(
                f"ВНИМАНИЕ: журнал содержит {drift['entries']} записей о расхождениях "
                f"({drift['files']} файлов) — проверьте поля stale_warnings и при "
                "необходимости вызовите ragraf_live_read"
            )
        for w in warnings[:10]:
            parts.append(f"УСТАРЕЛО: {w.get('path')} ({w.get('reason')}) → {w.get('suggest')}")
        for lim in data.get("limits") or []:
            parts.append(f"ОГРАНИЧЕНИЕ: {lim}")
        if data.get("error"):
            parts.append(f"ОШИБКА: {data['error']}")
        if data.get("brief"):
            parts.append(
                "КРАТКО: выброшено "
                + (", ".join(data.get("brief_omitted") or []) or "ничего")
            )
        summary = "\n".join(parts)
        return {
            "content": [
                {"type": "text", "text": summary},
                {"type": "text", "text": json.dumps(data, ensure_ascii=False)},
            ],
            # Машинная копия того же ответа: клиент валидирует её по
            # `outputSchema` и сохраняет. НО модель видит только текстовые блоки
            # (клиент HARNESS склеивает блоки `text`), поэтому текстовые блоки
            # остаются обязательными и структурой не заменяются.
            "structuredContent": data,
        }

    @staticmethod
    def _ok(req_id: Any, result: dict) -> dict:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _error(req_id: Any, code: int, message: str) -> dict:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _resolve_default_project() -> Path | None:
    """Найти конфиг корпуса, когда `--project` не задан.

    Зачем. Клиент может запускать сервер без аргументов — так удобнее
    подключать его к любому проекту одним блоком конфигурации. Тогда корпус
    определяется по рабочему каталогу процесса: сначала реестр разработок
    (корпус ищется по КОРНЮ проекта, а не по каталогу, в котором лежит конфиг),
    затем — сам каталог как корень корпуса.

    Второй ветвь нужна для ИНДЕКСИРУЕМОГО проекта: для него конфиг живёт не
    в конфиге RAGRAF, а рядом с кодом, и в реестр корпус попадает только после
    первого `ensure`/`init`. Если каталог не похож на проект, `ensure` вернёт
    `not_a_project`, и мы честно сообщаем об этом, а не выдумываем корпус.

    Ничего не создаётся и не индексируется: это только поиск конфигурации.
    Создание нового корпуса — отдельное решение владельца (команда `ensure`).
    """
    from . import ensure as ensure_mod
    from .catalog import Catalog

    cwd = Path.cwd()
    try:
        catalog = Catalog()
    except Exception:
        catalog = None

    category = None
    if catalog is not None:
        try:
            category = catalog.category_for_root(cwd)
        except Exception:
            category = None
    if category:
        entry = catalog.get(category)
        if entry is not None and entry.config:
            candidate = Path(entry.config)
            if candidate.is_file():
                return candidate

    ok, _reason = ensure_mod.looks_like_project(cwd)
    if not ok:
        return None

    outcome = ensure_mod.ensure(cwd, create=False, index=False)
    if outcome.config:
        candidate = Path(outcome.config)
        if candidate.is_file():
            return candidate
    return None


def main(argv: list[str] | None = None) -> int:
    import argparse

    # Сторож зависимостей стоит первым: без него сервер поднялся бы и на каждый
    # запрос отвечал ConfigError без причины (см. bootstrap).
    from .bootstrap import ensure_runtime

    ensure_runtime("ragraf-mcp", sys.argv[1:] if argv is None else list(argv))
    # Диагностика (лог в stderr) должна быть UTF-8 до всего остального.
    force_utf8_stdio()

    parser = argparse.ArgumentParser(prog="ragraf-mcp", description="MCP-сервер RAGRAF (stdio)")
    parser.add_argument(
        "--project", "-p",
        # Значение можно передать переменной окружения: у клиента AutoClaw
        # (тип «Local program») нет поля рабочего каталога, а есть переменные
        # окружения — без этого корпус определялся по каталогу процесса и мог
        # не найтись (замер 15.10.2026).
        default=(os.environ.get("RAGRAF_PROJECT")
                 or os.environ.get("RAGRAF_CONFIG") or None),
        help="конфигурация корпуса; если не задана, берётся из RAGRAF_PROJECT, "
             "затем из реестра по рабочему каталогу, а если и там нет — "
             "выбирается операцией use_project",
    )
    # Имя агента: используется для статистики «какой агент использовал RAGRAF».
    # Не обязательно: если не задано, имя берётся из clientInfo в initialize,
    # а затем из переменной окружения (клиент может дать урезанное окружение).
    parser.add_argument(
        "--agent", default=os.environ.get("RAGRAF_AGENT", "unknown"),
        help="имя агента для статистики (например AutoClaw); если не задано, "
             "берётся из clientInfo запроса initialize или из RAGRAF_AGENT",
    )
    parser.add_argument(
        "--agent-kind", default=os.environ.get("RAGRAF_AGENT_KIND", "unknown"),
        help="семейство агента: autoclaw, external или internal; если не задано, "
             "определяется по имени",
    )
    parser.add_argument(
        "--access-label", default=os.environ.get("RAGRAF_ACCESS_LABEL", ""),
        help="метка выданного доступа, которым вызван сервер; попадает "
             "в статистику и отвечает на вопрос «кто и по какому праву работал»",
    )
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args(argv)

    project = args.project
    # Источник корпуса различается, потому что цена ошибки разная: `arg` —
    # владелец назвал корпус явно, `auto` — он угадан по рабочему каталогу
    # ПРОЦЕССА сервера, а клиент задаёт этот каталог своей конфигурацией
    # (в HARNESS профиле — `cwd: RAGRAF`). При `auto` корпус
    # неподтверждён, и это видно в каждом ответе (B1).
    source = "arg" if project else "none"
    if not project:
        found = _resolve_default_project()
        if found is not None:
            project = str(found)
            source = "auto"
        else:
            # Не выход с ошибкой: клиент может работать с НЕСКОЛЬКИМИ проектами
            # одним процессом, и корпус тогда выбирается операцией
            # `ragraf_use_project`. Сервер без корпуса отвечает на catalog,
            # context и use_project и честно отказывает остальным операциям,
            # называя причину, — вместо трассировки и мёртвого процесса.
            sys.stderr.write(
                "[ragraf-mcp] корпус не определён по рабочему каталогу: "
                "он будет выбран операцией ragraf_use_project (список — ragraf_catalog)\n"
            )

    if source == "auto":
        sys.stderr.write(
            f"[ragraf-mcp] корпус определён по рабочему каталогу процесса ({project}) "
            "и НЕ подтверждён: если задача о другом проекте, вызовите ragraf_context "
            "и ragraf_use_project\n"
        )

    server = McpServer(project, agent=args.agent,
                       agent_kind=args.agent_kind,
                       access_label=args.access_label,
                       corpus_source=source)
    # Регистрация живого сервера в реестре. Без неё «restart» в ответе —
    # подсказка без команды: штатный перезапуск (`ragraf server restart`) не
    # смог бы найти процесс. Реестр пишется только при известном корпусе:
    # без корпуса писать некуда, и это состояние законно (сервер поднимается
    # без корпуса и ждёт `ragraf_use_project`).
    registered_cfg = None
    if project:
        try:
            registered_cfg = load_config(project)
            from . import server_control
            server_control.register(registered_cfg, os.getpid(),
                                    build=server.build, corpus=str(project))
        except Exception:  # noqa: BLE001 - реестр не должен мешать серверу
            registered_cfg = None
    try:
        return server.run()
    finally:
        if registered_cfg is not None:
            try:
                from . import server_control
                server_control.unregister(registered_cfg, os.getpid())
            except Exception:  # noqa: BLE001
                pass


# ---------------- корпус как параметр операции чтения (этап 1) ----------------

class _CorpusRefusal(Exception):
    """Выбор корпуса невозможен; причина называется в ответе, а не глотается."""


#: Аргументы выбора корпуса — одни на все операции чтения.
CORPUS_ARG_KEYS = ("corpus", "corpora", "context")

CORPUS_ARG_SCHEMA = {
    "corpus": {
        "type": "string",
        "description": (
            "корпус ОДНОГО вызова: имя разработки из реестра, путь к конфигу "
            "или каталог корпуса. Сессионный выбор не меняет; источник выбора "
            "называется в ответе полем corpus.source"
        ),
    },
    "corpora": {
        "type": "array", "items": {"type": "string"},
        "description": (
            "список корпусов; операция чтения обслуживает один — несколько "
            "за раз делает отдельная операция search_corpora (этап 2)"
        ),
    },
    "context": {
        "type": "string",
        "description": "имя набора `contexts` из конфигурации корпуса",
    },
}

#: Операции, которые ЧИТАЮТ индекс. Только им добавляется выбор корпуса:
#: записывающие и служебные операции (ensure, use_project, compact, secret_*,
#: invariant_*) корпус на вызов НЕ принимают — иначе один агент мог бы менять
#: чужой индекс, назвав его в аргументе.
CORPUS_AWARE_TOOLS = frozenset({
    "ragraf_search", "ragraf_search_multi", "ragraf_symbol", "ragraf_references",
    "ragraf_callers", "ragraf_callees", "ragraf_edge_evidence", "ragraf_impact",
    "ragraf_slice", "ragraf_code", "ragraf_repo_map", "ragraf_grep",
    "ragraf_schema", "ragraf_table_usage", "ragraf_policy_trace",
    "ragraf_class_usage", "ragraf_index_status", "ragraf_freshness",
    "ragraf_entity_card", "ragraf_entity_neighbors", "ragraf_doc_relations",
    "ragraf_themes", "ragraf_global_overview", "ragraf_doc_search",
    "ragraf_doc_asof", "ragraf_doc_search_levels", "ragraf_doc_get",
    "ragraf_doc_status", "ragraf_db_schema", "ragraf_db_table",
    "ragraf_db_relations", "ragraf_db_sample", "ragraf_db_drift",
    "ragraf_db_cross", "ragraf_contract_drift", "ragraf_communities",
    "ragraf_duplicates", "ragraf_entrypoints", "ragraf_dead_code",
    "ragraf_diff", "ragraf_excludes", "ragraf_route_question",
    "ragraf_recheck", "ragraf_answer", "ragraf_answer_rubric", "ragraf_answer_validator_regressions", "ragraf_graph_coverage", "ragraf_ranking", "ragraf_neighbors", "ragraf_preflight",
})


#: Операции, которые сами управляют аргументами корпуса: общий выбор
#: `corpus`/`corpora`/`context` для них НЕ применяется (иначе `search_corpora`
#: с двумя корпусами получил бы отказ от той самой проверки, ради обхода
#: которой он и существует).
CORPUS_SELF_MANAGED = frozenset({"ragraf_search_corpora", "ragraf_corpora_map"})


def _inject_corpus_args() -> list[str]:
    """Добавить выбор корпуса в схемы операций чтения — одной точной.

    Схема — контракт: аргумент, который сервер принимает, но не объявляет,
    клиент не пришлёт. Правка сорока схем руками разошлась бы с набором
    `CORPUS_AWARE_TOOLS` молча, поэтому список один, а вставка — цикл.
    """
    touched: list[str] = []
    for tool in TOOLS:
        tool_name = str(tool.get("name"))
        if tool_name not in CORPUS_AWARE_TOOLS:
            continue
        schema = tool.setdefault("inputSchema", {})
        properties = schema.setdefault("properties", {})
        for key, value in CORPUS_ARG_SCHEMA.items():
            properties[key] = dict(value)
        touched.append(tool_name)
    return touched


INJECTED_CORPUS_ARGS = _inject_corpus_args()


if __name__ == "__main__":
    raise SystemExit(main())
