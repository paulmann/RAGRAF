# -*- coding: utf-8 -*-
"""Разложить этап 1 (фундамент LLM-слоя) по живому дереву C:/AutoClaw/RAGRAF.

Скрипт делает ровно то, что перечислено, и ничего сверх:
  * копирует два новых модуля;
  * вставляет блоки в settings.py, store.py, cli.py, drift.py, check_all.py;
  * складывает копии изменяемых файлов в .work/docgraph-backup-<метка>/.

Каждая вставка проверяется по числу вхождений: ровно одно. Ноль или два —
отказ целиком, потому что «примерно там» — это и есть способ разложить правку
не туда.
"""

from __future__ import annotations

import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

#: Куда раскладывать. По умолчанию — живое дерево; переменная нужна, чтобы тот же
#: скрипт отработал в песочнице дважды: сначала проверкой якорей, потом на копии.
LIVE = Path(os.environ.get("RAGRAF_PATCH_ROOT") or r"C:\AutoClaw\RAGRAF")
STAGE = Path(__file__).resolve().parent
CHECK_ONLY = "--check" in sys.argv

TOUCHED: list[Path] = []


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def backup(path: Path, root: Path) -> None:
    target = root / path.relative_to(LIVE)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target)


def patch(path: Path, anchor: str, addition: str, *, after: bool = True,
          root: Path) -> None:
    text = read(path)
    count = text.count(anchor)
    if count != 1:
        raise SystemExit(f"{path}: якорь встречается {count} раз(а), а должен один:\n"
                         f"{anchor[:120]}")
    if CHECK_ONLY:
        print(f"якорь найден один раз: {path.name} ({anchor.strip().splitlines()[0][:70]})")
        return
    backup(path, root)
    if after:
        text = text.replace(anchor, anchor + addition, 1)
    else:
        text = text.replace(anchor, addition + anchor, 1)
    write(path, text)
    TOUCHED.append(path)


def replace_once(path: Path, old: str, new: str, *, root: Path) -> None:
    """Заменить ровно одно вхождение и сохранить резервную копию.

    Замена по точному тексту, а не по номеру строки: номер уезжает от любой
    правки выше, и «примерно там» — это и есть способ разложить правку не туда.
    """
    text = read(path)
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{path}: заменяемый текст встречается {count} раз(а), "
                         f"а должен один:\n{old[:120]}")
    if CHECK_ONLY:
        print(f"якорь найден один раз: {path.name} ({old.strip().splitlines()[0][:70]})")
        return
    backup(path, root)
    write(path, text.replace(old, new, 1))
    TOUCHED.append(path)


def append(path: Path, addition: str, *, root: Path) -> None:
    if CHECK_ONLY:
        print(f"дописывание в конец: {path.name} (файл {path.stat().st_size} б)")
        return
    backup(path, root)
    text = read(path).rstrip("\n") + "\n" + addition
    write(path, text)
    TOUCHED.append(path)


SETTINGS_BLOCK = '''

# ---------------------------------------------------------------------------
# Документный граф и его LLM-слой (этап 1 плана «Агентские интеграции»)
# ---------------------------------------------------------------------------
# Блок дописан ПОСЛЕ того места, где вычислялся `STORE_KEYS`, поэтому в конце
# блока он пересчитывается. Пропустить это значило бы объявить настройку,
# которую `SettingsStore.load()` не читает: ключ «есть», но ни на что не влияет,
# и администратор ищет причину в другом месте.
#
# Ключа со ЗНАЧЕНИЕМ ключа провайдера здесь нет и быть не может: в настройке
# лежит только ИМЯ записи хранилища секретов (`llm_secret_name`), а значение
# выдаёт хранилище с записью в аудит. Проверяется свойством
# `tests/test_docgraph_foundation.py`, а не обещанием.
_DOCGRAPH_DEFAULTS = {
    # Включатель отдельный от модели. LLM появился не для индексации кода, и
    # «включить модель» не должно быть следствием правки модели.
    "llm_enabled": False,
    # Провайдер: внешний OpenAI-совместимый либо локальный. Список закрытый.
    "llm_provider": "openai",
    # Имя модели у провайдера. Пусто — провайдер не выбран.
    "llm_model": "",
    # Адрес API. Пусто — адрес по умолчанию для выбранного провайдера.
    "llm_base_url": "",
    # ИМЯ записи в хранилище секретов, а не значение. Локальному провайдеру
    # ключ не нужен.
    "llm_secret_name": "ragraf-llm-api-key",
    # Версия промпта. Входит в отпечаток слоя и в ключ кэша: правка промпта —
    # это новый вход, а не «та же работа».
    "llm_prompt_version": "docgraph-v1",
    # Жёсткий предел ожидания ответа. Зависший провайдер не должен держать
    # прогон: таймаут ставится на сокет.
    "llm_timeout_seconds": 60,
    # Сколько раз пробовать при временном отказе (сеть, 5xx, 429). Отказы
    # ключа и формата не повторяются: повтор стоит денег и даёт тот же ответ.
    "llm_max_attempts": 2,
    # Кэш ответов по ключу sha256(промпт + вход + модель + версия промпта).
    # Выключение заставляет платить за каждый чанк заново.
    "llm_cache_enabled": True,
    # Сколько знаков текста чанка уходит в один запрос извлечения.
    "docgraph_max_chars": 6000,
    # Предел числа сущностей из одного чанка: защита от «модель перечислила
    # всё, что знает».
    "docgraph_max_entities": 30,
    # Минимальная длина цитаты упоминания. Короче — совпадение недоказуемо:
    # два-три символа встречаются в любом тексте, и факт стал бы догадкой.
    "docgraph_min_quote_chars": 8,
}

DEFAULTS.update(_DOCGRAPH_DEFAULTS)

BOUNDS.update({
    "llm_timeout_seconds": (5, 600),
    "llm_max_attempts": (1, 5),
    "docgraph_max_chars": (500, 40000),
    "docgraph_max_entities": (1, 200),
    "docgraph_min_quote_chars": (1, 200),
})

# Строковые ключи: тип и длина, а не числовой диапазон. Без этой записи
# `llm_model` попал бы в числовую проверку и получал бы «принимает только целое
# число» — то есть настройка была бы нерабочей.
STRING_KEYS = STRING_KEYS + (
    "llm_model",
    "llm_base_url",
    "llm_secret_name",
    "llm_prompt_version",
)

EDITABLE = EDITABLE + tuple(_DOCGRAPH_DEFAULTS)

GLOBAL_ONLY = GLOBAL_ONLY + tuple(_DOCGRAPH_DEFAULTS)

BOOLEAN_KEYS = BOOLEAN_KEYS + (
    "llm_enabled",
    "llm_cache_enabled",
)

ENUM_KEYS.update({
    "llm_provider": ("openai", "local"),
})

DESCRIPTIONS.update({
    "llm_enabled":
        "Включён LLM-проход по документам (извлечение сущностей и отношений, "
        "сводки тем). Отдельный включатель нужен потому, что это первые "
        "платные обращения: включение не должно быть следствием правки модели "
        "или адреса. Пока выключено, `docgraph status` называет причину, а "
        "`docgraph build` отказывает — пустой слой за «сущностей нет» не "
        "выдаётся.",
    "llm_provider":
        "Провайдер LLM: openai — внешний OpenAI-совместимый API, local — "
        "локальная модель по тому же протоколу (по умолчанию Ollama на "
        "127.0.0.1:11434). Список закрытый: опечатка получает отказ с "
        "причиной, а не становится новым провайдером, которого никто не "
        "проверяет.",
    "llm_model":
        "Имя модели у провайдера. Пустое значение означает «провайдер не "
        "выбран», и это названо причиной в `docgraph status`. Модель входит в "
        "отпечаток слоя: её смена требует пересбора, а не тихой замены частью "
        "новых фактов.",
    "llm_base_url":
        "Адрес API. Пусто — адрес по умолчанию для выбранного провайдера: "
        "https://api.openai.com/v1 либо http://127.0.0.1:11434/v1. Нужен для "
        "шлюзов и закрытых контуров, где адрес провайдера другой.",
    "llm_secret_name":
        "ИМЯ записи в хранилище секретов RAGRAF, в которой лежит ключ "
        "провайдера. Значение ключа в настройках не хранится и в файл не "
        "попадает: выдаётся с записью в аудит при первом обращении к модели. "
        "Локальному провайдеру ключ не требуется — поле можно оставить пустым.",
    "llm_prompt_version":
        "Версия промпта извлечения. Входит в отпечаток слоя и в ключ кэша: "
        "правка инструкции модели — это новый вход, поэтому старые ответы не "
        "переиспользуются, а слой не выглядит собранным по новому промпту.",
    "llm_timeout_seconds":
        "Жёсткий предел ожидания ответа провайдера. Таймаут ставится на сокет, "
        "поэтому зависшее соединение не держит прогон. По истечении отказ "
        "называется кодом timeout и попадает в счётчик попыток.",
    "llm_max_attempts":
        "Сколько раз обращаться к провайдеру при ВРЕМЕННОМ отказе: сеть, "
        "5xx, 429. Отказы ключа и формата ответа не повторяются — повтор "
        "стоит денег и даёт тот же результат.",
    "llm_cache_enabled":
        "Кэшировать ответы по ключу sha256(нормализованный промпт + вход + "
        "модель + версия промпта). Кэш адресуется содержимым, а не ревизией: "
        "тот же чанк в следующей ревизии не оплачивается второй раз. "
        "Выключение заставляет платить за каждый чанк заново.",
    "docgraph_max_chars":
        "Сколько знаков текста чанка уходит в один запрос извлечения. Входит в "
        "отпечаток слоя: изменение предела меняет вход, поэтому слой "
        "пересобирается, а не дополняется молча.",
    "docgraph_max_entities":
        "Предел числа сущностей, извлечённых из одного чанка. Защита от "
        "«модель перечислила всё, что знает»: длинный список размывает слой и "
        "портит поиск по темам. Входит в отпечаток слоя.",
    "docgraph_min_quote_chars":
        "Минимальная длина цитаты упоминания. Короче — совпадение недоказуемо: "
        "два-три символа встречаются в любом тексте, и факт стал бы догадкой. "
        "Входит в отпечаток слоя.",
})

# Пересчёт после дописывания: `STORE_KEYS` вычислялся выше по файлу.
STORE_KEYS = EDITABLE + GLOBAL_ONLY
'''

STORE_BLOCK = '''
    # Документный граф (этап 1 плана «Агентские интеграции»): таблицы слоя
    # фактов и кэш ответов LLM. Тот же файл и те же правила, что у документного
    # слоя: второй SQLite-файл означал бы вторую точку состояния, которую надо
    # не забыть перенести и резервировать.
    #
    # Таблицы слоя несут `rev_id`, поэтому попадают под политику хранения
    # автоматически (`storage.tables_with_rev` считает список по схеме, а не по
    # рукописному перечню). У `llm_cache` `rev_id` нет намеренно: кэш
    # адресуется содержимым и переживает ротацию ревизий — иначе повторный
    # прогон того же корпуса платил бы заново.
    from .docgraph import DOCGRAPH_DDL
    from .llm import LLM_CACHE_DDL

    conn.executescript(DOCGRAPH_DDL)
    conn.executescript(LLM_CACHE_DDL)
'''

CLI_FUNC = '''def cmd_docgraph(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Документный граф: состояние слоя и план прогона.

    Две подкоманды, и обе без сети. `status` отвечает, что настроено и что
    собрано; `build --dry-run` считает вход будущего прогона — именно тогда он и
    нужен, когда LLM ещё не настроен.

    Извлечения на этом этапе нет, поэтому `build` без `--dry-run` отказывает
    кодом 2 с названной причиной. Молча ничего не сделать значило бы выдать
    несобранный слой за собранный — тот самый класс дефекта, ради которого
    заведено правило «нет данных и не собрано различаются полем и причиной».
    """
    from . import docgraph as docgraph_mod

    action = str(getattr(args, "docgraph_action", "") or "status")
    if action == "build" and not getattr(args, "dry_run", False):
        print("docgraph build: извлечение сущностей и отношений появится этапом 2 "
              "плана «Агентские интеграции и документный граф». Сейчас доступен "
              "только сухой прогон:\\n"
              "  python tools/ragraf.py -p <config> docgraph build --dry-run",
              file=sys.stderr)
        return EXIT_USAGE
    try:
        if action == "status":
            data = docgraph_mod.build_status(cfg)
        else:
            data = docgraph_mod.build_plan(cfg, limit=getattr(args, "limit", None))
    except Exception as exc:  # noqa: BLE001 — отказ обязан быть текстом, а не трассировкой
        print(f"docgraph: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ERROR
    if args.json:
        _print(data, True)
        return EXIT_OK
    _print_docgraph(data)
    return EXIT_OK


def _print_docgraph(data: dict) -> None:
    """Текстовый ответ `docgraph`: состояние, отпечаток, слой, план.

    Печатается то же, что отдаётся в JSON, и теми же словами: два формата одного
    ответа расходятся ровно так, как когда-то разошлись два списка операций.
    """
    op = data.get("op")
    llm = data.get("llm") or {}
    print(f"[{op}] ревизия {data.get('index_rev') or '—'} "
          f"состояние {data.get('capability')}")
    print(f"  LLM: {llm.get('state')} "
          f"({'настроен' if llm.get('configured') else 'НЕ настроен'}), "
          f"провайдер {llm.get('provider')}, модель {llm.get('model') or '—'}, "
          f"адрес {llm.get('base_url')}")
    if llm.get("reason"):
        print(f"    причина: {llm['reason']}")
    fp = data.get("fingerprint") or {}
    if isinstance(fp, dict):
        parts = fp.get("parts") or {}
        print(f"  отпечаток: {str(fp.get('current') or '')[:16]}… "
              f"записан: {'да' if fp.get('recorded') else 'нет'} "
              f"совпадает: {'да' if fp.get('matches') else 'нет'}")
        if parts:
            print(f"    вход: модель {parts.get('model') or '—'}, "
                  f"промпт {parts.get('prompt_version') or '—'}, "
                  f"температура {parts.get('temperature')}, "
                  f"извлечение {parts.get('extraction')}")
    layer = data.get("layer") or {}
    if layer:
        print(f"  слой: документов {layer.get('documents', 0)}, "
              f"чанков {layer.get('chunks', 0)}, "
              f"сущностей {layer.get('entities', 0)}, "
              f"упоминаний {layer.get('mentions', 0)}, "
              f"отношений {layer.get('relations', 0)}, "
              f"тем {layer.get('themes', 0)}, "
              f"сводок {layer.get('summaries', 0)}")
    plan = data.get("plan") or {}
    if plan:
        print(f"  план: чанков {plan.get('chunks')} "
              f"(в прогон {plan.get('chunks_selected')}), "
              f"вызовов {plan.get('calls_estimated')}, "
              f"знаков {plan.get('chars')} (~{plan.get('tokens_estimated')} токенов), "
              f"в кэше уже {plan.get('cached_rows')}")
    integrity = data.get("integrity") or {}
    if integrity:
        verdict = "норма" if integrity.get("ok") else "НАРУШЕНИЯ"
        print(f"  целостность слоя: {verdict}, "
              f"проблем {len(integrity.get('problems') or [])}")
        if integrity.get("reason"):
            print(f"    {integrity['reason']}")
    for note in data.get("notes") or []:
        print(f"  · {note}")


'''

CLI_PARSER = '''
    pdg = sub.add_parser("docgraph",
                         help="документный граф: состояние слоя и план прогона")
    dsub = pdg.add_subparsers(dest="docgraph_action", required=True)
    dstatus = dsub.add_parser("status", help="что настроено и что собрано")
    dstatus.set_defaults(func=cmd_docgraph, needs_config=True)
    dbuild = dsub.add_parser("build", help="прогон извлечения (этап 2)")
    dbuild.add_argument("--dry-run", dest="dry_run", action="store_true",
                        help="только план: сколько чанков и вызовов, без сети")
    dbuild.add_argument("--limit", type=int, default=None,
                        help="ограничить число чанков в прогоне")
    dbuild.set_defaults(func=cmd_docgraph, needs_config=True)
'''

DRIFT_KINDS_OLD = '''    for kind in ("add", "modify", "delete", "rename", "schema_change", "slice_boundary"):'''
DRIFT_KINDS_NEW = '''    # `docgraph_fingerprint` — смена входа документного графа (модель, версия
    # промпта, температура, набор настроек извлечения). Это такой же факт о
    # знаниях, как изменение схемы БД: слой, собранный по другому входу, нельзя
    # сравнивать со старым молча — поэтому вид назван в отчёте отдельной строкой.
    for kind in ("add", "modify", "delete", "rename", "schema_change",
                 "slice_boundary", "docgraph_fingerprint"):'''

LEDGER_OLD = '''`schema_change` (изменение схемы БД) · `slice_boundary` (изменены границы срезов —'''
LEDGER_NEW = '''`schema_change` (изменение схемы БД) · `docgraph_fingerprint` (изменился вход
документного графа: модель, версия промпта, температура или настройки извлечения) · `slice_boundary` (изменены границы срезов —'''

CHECK_ALL_OLD = '''    "test_db_layer_visibility.py",
]'''
CHECK_ALL_NEW = '''    "test_db_layer_visibility.py",
    # Этап 1 плана «Агентские интеграции» (01.11.2026): фундамент LLM-слоя.
    # Набор герметичен (песочный корпус и свой каталог состояния в %TEMP%,
    # поддельный транспорт вместо сети) и закрепляет пять утверждений, которые
    # нельзя проверить чтением: отказ вместо пустого ответа, устойчивый
    # отпечаток, отсутствие второго платного вызова, факт без упоминания
    # отвергается, ключ не попадает ни в ответ, ни в файл настроек.
    "test_docgraph_foundation.py",
]'''


def main() -> int:
    if not LIVE.is_dir():
        raise SystemExit(f"нет живого дерева {LIVE}")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    root = LIVE / ".work" / f"docgraph-backup-{stamp}"
    if not CHECK_ONLY:
        root.mkdir(parents=True, exist_ok=True)

    # 1. Новые модули.
    for name in ("llm.py", "docgraph.py"):
        target = LIVE / "src" / "ragraf" / name
        if CHECK_ONLY:
            print(f"новый модуль: {target} "
                  f"({'уже есть' if target.exists() else 'будет создан'})")
            continue
        if target.exists():
            backup(target, root)
        shutil.copyfile(STAGE / name, target)
        print(f"новый модуль: {target}")

    # 2. Настройки — дописыванием в конец файла.
    append(LIVE / "src" / "ragraf" / "settings.py", SETTINGS_BLOCK, root=root)

    # 3. Хранилище: DDL слоя и кэша в init_lexvec.
    patch(LIVE / "src" / "ragraf" / "store.py",
          "    conn.executescript(DOCUMENT_DDL)\n", STORE_BLOCK, root=root)

    # 4. CLI: функция и разбор аргументов.
    patch(LIVE / "src" / "ragraf" / "cli.py",
          "def cmd_usage(args: argparse.Namespace, cfg: ProjectConfig) -> int:",
          CLI_FUNC, after=False, root=root)
    patch(LIVE / "src" / "ragraf" / "cli.py",
          "    pdb.set_defaults(func=cmd_db, needs_config=True)",
          CLI_PARSER, root=root)

    # 5. Журнал расхождений: новый вид записи в отчёте и в заголовке.
    replace_once(LIVE / "src" / "ragraf" / "drift.py", DRIFT_KINDS_OLD,
                 DRIFT_KINDS_NEW, root=root)
    replace_once(LIVE / "src" / "ragraf" / "drift.py", LEDGER_OLD, LEDGER_NEW,
                 root=root)

    # 6. Раннер проверок: набор в группе core.
    replace_once(LIVE / "tools" / "check_all.py", CHECK_ALL_OLD, CHECK_ALL_NEW,
                 root=root)

    print(f"\nрезервные копии: {root}")
    for path in TOUCHED:
        print(f"  изменён: {path.relative_to(LIVE)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
