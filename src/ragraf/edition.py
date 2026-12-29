"""Издание продукта и набор разрешённых возможностей.

Зачем отдельный модуль. До него `editions/` был КАРТОЙ удержания файлов, а не
механизмом: проверить «это Pro или Community» было нечем, поэтому возможности
платных изданий оставались обещанием. Модуль отвечает на один вопрос: какое
издание собрано и что ему разрешено.

Четыре свойства, которые он обязан держать (и которые проверяются поведением,
а не наличием слов в коде):

1. **Закрытый список изданий.** Набор имён — данные (`edition_baseline.json`),
   но проверка идёт по нему: имя вне списка получает ОТКАЗ с названной
   причиной. Подстановки «неизвестное значит community» нет: она превращает
   ошибку в молчаливое понижение прав.
2. **Возможности — данные.** Состав возможностей и операции, которые каждая
   открывает, лежат в файле, а не в условиях кода. Новая возможность
   объявляется там, и гейт узнаёт о ней без правки `edition.py`.
3. **Понижение не расширяет.** Действующее издание — НАИМЕНЬШЕЕ из заявленных,
   а платное издание без проверенной лицензии не действует вовсе. Иначе
   достаточно было бы написать в настройке `enterprise`.
4. **В ответе нет того, чего нет в сборке.** Возможность попадает в список
   только если ВСЕ её операции существуют в этой сборке. Объявленная, но не
   написанная возможность названа в `missing`, а не выдана за доступную.

Лицензия. Издание берётся из ПОДПИСАННОГО файла (`catalog/edition.license`),
подпись проверяется тем же кодом, что подписывает экспорт аудита и SBOM
(`ragraf.signing`, Ed25519). Подделанный файл — отказ с названной причиной
(«содержимое изменилось после подписи», «подпись не сходится с ключом»),
а не «неизвестное издание».

Границы, названные прямо:

* без PyNaCl подпись проверить нельзя — состояние `unverifiable`, действует
  Community, причина видна; это честная деградация, а не «лицензия верна»;
* отсутствие файла базовой линии делает слой неразрешённым (`unresolved`):
  все операции с гейтом получают отказ с причиной. Молчаливое «всё разрешено»
  здесь было бы хуже отказа, потому что проверка перестала бы осматривать.

Автор: Mikhail Deynekin
Сайт: https://Deynekin.com
Почта: Mikhail@Deynekin.com
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import platform
import socket
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from . import paths, signing, util

#: Схема отпечатка установки. Одна для заявки и для лицензии: две значили бы
#: вторую правду о том, чем установка себя называет.
INSTALL_SCHEMA = 1

REPO = pathlib.Path(__file__).resolve().parents[2]
BASE_DIR = pathlib.Path(__file__).resolve().parent
BASELINE_FILE = BASE_DIR / "edition_baseline.json"
def license_file() -> pathlib.Path:
    """Лицензия: в каталоге СОСТОЯНИЯ, а не рядом с кодом.

    На установке `REPO` — это `<venv>/lib/python3.13`. Лицензия, положенная
    туда, не находится вовсе, а найденная теряется при обновлении venv.
    Замер 01.11.2026 на чистой установке.
    """
    return paths.state_file("edition.license")


def pubkey_file() -> pathlib.Path:
    """Открытый ключ проверки лицензии: там же, где лицензия."""
    return paths.state_file("edition.pub")


LICENSE_FILE = license_file()

BASELINE_ENV = "RAGRAF_EDITION_BASELINE"
LICENSE_ENV = "RAGRAF_EDITION_LICENSE"
DECLARED_ENV = "RAGRAF_EDITION"
# Доверенный открытый ключ лицензии. Нужен потому, что `signing.verify_file`
# проверяет подпись ключом, ВЛОЖЕННЫМ в файл подписи: такая проверка доказывает
# ЦЕЛОСТНОСТЬ (содержимое не менялось после подписи), но НЕ АВТОРСТВО — подписать
# свой текст своим ключом может кто угодно. Замер 24.10.2026: файл, подписанный
# чужим ключом, проходил проверку как valid, и слой выдавал издание pro.
PUBKEY_ENV = "RAGRAF_EDITION_PUBKEY"
PUBKEY_FILE = pubkey_file()

SUPPORTED_SCHEMA = 1

# Важность возможности: закрытый диапазон, в котором владелец оценивает идею
# (1 — мелочь, 10 — потеря доверия к факту). Порог Pro живёт в ДАННЫХ
# (`importance_policy.pro_max`), а не здесь: решение об уровне лицензии —
# коммерческое, и менять его правкой кода нельзя.
IMPORTANCE_MIN = 1
IMPORTANCE_MAX = 10
# Закрытый список статусов возможности. Значение вне списка — отказ проверки
# данных, а не «неизвестный статус, значит объявлена»: иначе опечатка
# `shippd` тихо означала бы что угодно, и объявленное без кода прошло бы
# в ответ как написанное.
FEATURE_STATUSES = ("shipped", "declared")

#: Состояние слоя, когда разрешить его нечем. Значение намеренно не похоже
#: на имя издания: спутать «не разрешено» с «Community» нельзя.
UNRESOLVED = "unresolved"


class EditionRefusal(RuntimeError):
    """Издание или возможность не разрешены, и причина названа.

    Исключение не подавляется: отказ должен быть виден и попасть в журнал.
    """


# ---------------------------------------------------------------------------
# Данные базовой линии
# ---------------------------------------------------------------------------


def baseline_path(explicit: str | pathlib.Path | None = None) -> pathlib.Path:
    if explicit:
        return pathlib.Path(explicit)
    from_env = str(os.environ.get(BASELINE_ENV) or "").strip()
    if from_env:
        return pathlib.Path(from_env)
    return BASELINE_FILE


def license_path(explicit: str | pathlib.Path | None = None) -> pathlib.Path:
    if explicit:
        return pathlib.Path(explicit)
    from_env = str(os.environ.get(LICENSE_ENV) or "").strip()
    if from_env:
        return pathlib.Path(from_env)
    return LICENSE_FILE


def load_baseline(path: str | pathlib.Path | None = None) -> dict[str, Any]:
    """Прочитать и ПРОВЕРИТЬ базовую линию. Негодные данные — отказ с причиной.

    Проверка данных здесь, а не при использовании: файл разбирается один раз,
    и ошибка в нём не должна проявляться как «возможность просто не нашлась».
    """
    target = baseline_path(path)
    if not target.exists():
        raise EditionRefusal(f"нет файла базовой линии изданий: {target}")
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 — причина называется, а не глотается
        raise EditionRefusal(
            f"базовая линия изданий не разбирается ({type(exc).__name__}): {target}"
        ) from exc
    problems = baseline_problems(raw)
    if problems:
        raise EditionRefusal("базовая линия изданий не годна: " + "; ".join(problems))
    raw["_path"] = str(target)
    return raw


def baseline_problems(raw: Any) -> list[str]:
    """Причины, по которым базовая линия негодна. Пустой список — годна."""
    problems: list[str] = []
    if not isinstance(raw, dict):
        return ["ожидался объект JSON"]
    if raw.get("schema") != SUPPORTED_SCHEMA:
        problems.append(
            f"schema={raw.get('schema')!r}, поддерживается {SUPPORTED_SCHEMA}"
        )
    order = raw.get("order")
    if not isinstance(order, list) or not order:
        problems.append("поле order пусто: закрытый список изданий не задан")
        return problems
    if len(set(order)) != len(order):
        problems.append("поле order повторяет имена изданий")
    for name in order:
        if not isinstance(name, str) or not name.strip():
            problems.append(f"в order недопустимое имя издания: {name!r}")
    default = raw.get("default")
    if default not in order:
        problems.append(f"default={default!r} отсутствует в order")
    license_block = raw.get("license")
    if not isinstance(license_block, dict):
        problems.append("раздел license не задан: неизвестно, с какого издания нужна лицензия")
    elif license_block.get("required_from") not in order:
        problems.append(
            f"license.required_from={license_block.get('required_from')!r} отсутствует в order"
        )
    # Правило уровня лицензии: в Pro действуют возможности до порога важности
    # включительно, в Enterprise — все. Порог объявлен данными, и проверка ниже
    # не даёт записать важную возможность в Pro «по привычке»: расхождение
    # данных и правила иначе проявилось бы только в счёте покупателя.
    policy = raw.get("importance_policy")
    pro_max: int | None = None
    if policy is not None:
        if not isinstance(policy, dict):
            problems.append("раздел importance_policy не объектом")
        else:
            value = policy.get("pro_max")
            if (not isinstance(value, int) or isinstance(value, bool)
                    or not IMPORTANCE_MIN <= value <= IMPORTANCE_MAX):
                problems.append(
                    f"importance_policy.pro_max={value!r}: ожидалось целое "
                    f"{IMPORTANCE_MIN}..{IMPORTANCE_MAX}"
                )
            else:
                pro_max = value
            if not str(policy.get("since") or "").strip():
                problems.append(
                    "importance_policy.since не названа: правило без даты нельзя проверить"
                )
    features = raw.get("features")
    if not isinstance(features, list) or not features:
        problems.append("раздел features пуст: возможностей нет вовсе")
        return problems
    seen_names: set[str] = set()
    seen_ops: dict[str, str] = {}
    for item in features:
        if not isinstance(item, dict):
            problems.append(f"возможность не объектом: {item!r}")
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            problems.append("возможность без имени")
            continue
        if name in seen_names:
            problems.append(f"возможность «{name}» объявлена дважды")
        seen_names.add(name)
        edition = item.get("edition")
        if edition not in order:
            problems.append(f"возможность «{name}»: издание {edition!r} отсутствует в order")
        status = item.get("status")
        if status not in FEATURE_STATUSES:
            problems.append(
                f"возможность «{name}»: статус {status!r} вне закрытого списка "
                f"{', '.join(FEATURE_STATUSES)}"
            )
        importance = item.get("importance")
        if importance is not None:
            if (not isinstance(importance, int) or isinstance(importance, bool)
                    or not IMPORTANCE_MIN <= importance <= IMPORTANCE_MAX):
                problems.append(
                    f"возможность «{name}»: importance={importance!r}, ожидалось целое "
                    f"{IMPORTANCE_MIN}..{IMPORTANCE_MAX}"
                )
            elif pro_max is None:
                problems.append(
                    f"возможность «{name}»: важность объявлена, а importance_policy.pro_max — "
                    "нет: порог Pro нечем проверить"
                )
            elif edition == "pro" and int(importance) > pro_max:
                problems.append(
                    f"возможность «{name}»: важность {importance}/10 выше порога Pro "
                    f"({pro_max}/10) — такая возможность объявляется в издании не ниже enterprise"
                )
        planned = str(item.get("planned") or "").strip()
        if status == "declared" and not planned:
            problems.append(
                f"возможность «{name}»: статус declared без поля planned — не названо, "
                "что именно не написано"
            )
        if status == "shipped" and planned:
            problems.append(
                f"возможность «{name}»: статус shipped с полем planned — "
                "данные противоречат сами себе"
            )
        operations = item.get("operations")
        if not isinstance(operations, list) or not operations:
            problems.append(f"возможность «{name}»: не перечислены операции")
            continue
        for op in operations:
            if not isinstance(op, str) or not op.strip():
                problems.append(f"возможность «{name}»: недопустимое имя операции {op!r}")
                continue
            op_name = op.strip()
            if op_name.startswith("op_"):
                problems.append(
                    f"возможность «{name}»: операция названа с префиксом: {op_name}"
                )
                op_name = op_name[3:]
            if op_name in seen_ops and seen_ops[op_name] != name:
                problems.append(
                    f"операция «{op_name}» объявлена в двух возможностях: "
                    f"«{seen_ops[op_name]}» и «{name}»"
                )
            seen_ops.setdefault(op_name, name)
    # Раздел roadmap: снятые из предмета возможности. Проверяется так же, как
    # features, и по той же причине: «сняли» — это статус, а не отсутствие
    # строки. Возможность, названная сразу в features и в roadmap, имела бы
    # два статуса, и читатель не смог бы понять, продаётся она или нет.
    roadmap = raw.get("roadmap")
    if roadmap is not None:
        if not isinstance(roadmap, list):
            problems.append("раздел roadmap не списком: снятые возможности не читаются")
        else:
            seen_roadmap: set[str] = set()
            for item in roadmap:
                if not isinstance(item, dict):
                    problems.append(f"запись roadmap не объектом: {item!r}")
                    continue
                name = str(item.get("name") or "").strip()
                if not name:
                    problems.append("запись roadmap без имени")
                    continue
                if name in seen_roadmap:
                    problems.append(f"возможность «{name}» в roadmap объявлена дважды")
                seen_roadmap.add(name)
                if name in seen_names:
                    problems.append(
                        f"возможность «{name}» одновременно в features и в roadmap: "
                        "у возможности обязан быть ровно один статус"
                    )
                if not str(item.get("why") or "").strip():
                    problems.append(
                        f"возможность «{name}» снята без причины: по roadmap "
                        "нельзя понять, почему её не обещают"
                    )
    return problems


def editions(baseline: dict[str, Any]) -> list[str]:
    return [str(name) for name in baseline.get("order") or []]


def rank(baseline: dict[str, Any], name: str) -> int:
    order = editions(baseline)
    if name not in order:
        raise EditionRefusal(
            f"издание «{name}» не входит в закрытый список: {', '.join(order)}"
        )
    return order.index(name)


def feature_index(baseline: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(item["name"]): item for item in baseline.get("features") or []}


def importance_note(baseline: dict[str, Any], feature: str, edition: str) -> str:
    """Причина отказа по ВАЖНОСТИ для действующего издания, или пустая строка.

    Нужна, чтобы отказ говорил «эта доработка выше порога Pro», а не только
    «нужно издание enterprise»: второе читается как «допишите лицензию», хотя
    дело не в подписи, а в правиле уровня лицензии.
    """
    item = feature_index(baseline).get(str(feature or "")) or {}
    importance = item.get("importance")
    policy = baseline.get("importance_policy") or {}
    pro_max = policy.get("pro_max")
    if not isinstance(importance, int) or isinstance(importance, bool):
        return ""
    if not isinstance(pro_max, int) or isinstance(pro_max, bool):
        return ""
    if str(edition) == "pro" and importance > pro_max:
        return (
            f"важность {importance}/10 выше порога Pro ({pro_max}/10): "
            f"в Pro действуют возможности до {pro_max}/10 включительно"
        )
    return ""


# ---------------------------------------------------------------------------
# Отпечаток установки — СТОРОНА ПОКУПАТЕЛЯ
#
# Почему это живёт в базовом слое, а не в `license_offline.py`. Отпечаток — это
# то, чем покупатель называет себя правообладателю, чтобы получить купленную
# лицензию. Пока он считался только в закрытом модуле, сборка Community не могла
# назвать свой отпечаток: `license_offline.py` в неё не входит, а `license_offline`
# как операция отказывала по изданию. Покупка была невыполнима кодом — измерено
# 22.11.2026: чтобы получить платное издание, требовалось уже иметь его.
#
# Граница: база умеет СКАЗАТЬ отпечаток и ПРОЧИТАТЬ подписанный файл
# (`read_license`), но не подписать его. Выпуск и перенос остаются в закрытом
# модуле: подпись — это и есть платное, а не имя установки.


def canonical(payload: dict[str, Any]) -> bytes:
    """Каноническая запись объекта: от неё считаются `request_id` и подпись."""
    return json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def digest_of(payload: dict[str, Any]) -> str:
    return hashlib.sha256(canonical(payload)).hexdigest()


def product_version() -> str:
    """Версия продукта. Нет версии — не повод падать: отпечаток её назовёт."""
    try:
        from . import __version__ as value

        return str(value)
    except Exception:  # noqa: BLE001 — версия нужна для отчёта, а не для работы
        return "0.0.0"


def root_digest(root: str | pathlib.Path | None = None) -> str:
    """Хэш корневого каталога установки.

    Каталог входит хэшем, а не путём: файл лицензии уезжает на другую машину и не
    должен нести машино-локальный путь. Регистр на Windows понижается: файловая
    система там регистронезависима, и `C:/Apps/RAGRAF` с `c:/apps/ragraf` — одна
    установка.
    """
    path = pathlib.Path(root or REPO).resolve()
    text = path.as_posix()
    if platform.system() == "Windows":
        text = text.lower()
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def install_fingerprint(*, root: str | pathlib.Path | None = None,
                        host: str | None = None,
                        version: str | None = None) -> dict[str, Any]:
    """Отпечаток установки: продукт, версия, хост, вид машины, хэш корня."""
    core = {
        "product": "ragraf",
        "version": str(version or product_version()),
        "host": str(socket.gethostname() if host is None else host),
        "machine": f"{platform.system()}/{platform.machine()}",
        "root_digest": root_digest(root),
    }
    return {"schema": INSTALL_SCHEMA, **core, "digest": digest_of(core)}


def operations_index(baseline: dict[str, Any]) -> dict[str, list[str]]:
    """Операция → возможности, которые её открывают (объявлено в данных)."""
    out: dict[str, list[str]] = {}
    for item in baseline.get("features") or []:
        for op in item.get("operations") or []:
            key = str(op).strip()
            if key.startswith("op_"):
                key = key[3:]
            out.setdefault(key, []).append(str(item["name"]))
    return out


# ---------------------------------------------------------------------------
# Состав операций сборки
# ---------------------------------------------------------------------------


def build_operations(facade_class: Any | None = None) -> frozenset[str]:
    """Какие операции (`op_*`) реально есть в этой сборке.

    Источник — объявления класса фасада, а не список в данных: иначе «нет в
    сборке» определялось бы тем же файлом, который это утверждает.
    """
    if facade_class is None:
        try:
            from .facade import Facade as facade_class  # локальный импорт: тяжёлые зависимости
        except Exception as exc:  # noqa: BLE001 — причина называется
            raise EditionRefusal(
                f"не удалось определить состав операций сборки: {type(exc).__name__}"
            ) from exc
    names = set()
    for attr in vars(facade_class):
        if attr.startswith("op_") and not attr.startswith("op__"):
            names.add(attr[3:])
    return frozenset(names)


# ---------------------------------------------------------------------------
# Лицензия
# ---------------------------------------------------------------------------


#: За сколько дней до истечения лицензии предупреждать. Число выбрано
#: так, чтобы владелец успел продлить, но не получал шум за полгода.
EXPIRY_WARN_DAYS = 30


@dataclass
class LicenseInfo:
    """Что известно о файле лицензии. Причина названа в любом состоянии."""

    state: str = "absent"          # absent | valid | forged | expired | unverifiable | untrusted | broken
    edition: str = ""
    licensee: str = ""
    expires_at: str = ""
    #: Сколько дней осталось до срока (0 — истекает сегодня); -1 — срока нет.
    days_left: int = -1
    #: Предупреждение о близком сроке; пусто, если срок далеко или его нет.
    warning: str = ""
    file: str = ""
    reason: str = ""

    @property
    def valid(self) -> bool:
        return self.state == "valid"

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "edition": self.edition,
            "licensee": self.licensee,
            "expires_at": self.expires_at,
            "days_left": self.days_left,
            "warning": self.warning,
            "file": self.file,
            "reason": self.reason,
        }


def trusted_public_key(explicit: str | pathlib.Path | None = None) -> tuple[str, str]:
    """Доверенный открытый ключ лицензии и откуда он взят.

    Пустой ключ — доверенного ключа нет, и тогда авторство лицензии не
    подтверждается: подпись говорит только о целостности файла.
    """
    if explicit is not None and str(explicit).strip() == "-":
        # Явный отказ от доверия: нужен, чтобы проверка могла показать
        # самоподписанную лицензию и чтобы владелец мог ответить «не доверять
        # ни одному ключу этой машины», не удаляя файлы.
        return "", "доверие отключено вызовом (аргумент «-»)"
    if explicit:
        return str(explicit).strip(), "аргумент вызова"
    from_env = str(os.environ.get(PUBKEY_ENV) or "").strip()
    if from_env:
        return from_env, f"переменная окружения {PUBKEY_ENV}"
    if PUBKEY_FILE.exists():
        text = PUBKEY_FILE.read_text(encoding="utf-8").strip()
        if text:
            return text, f"файл {PUBKEY_FILE.name}"
    # Ключ подписи этой машины даёт тот же открытый ключ: отдельный файл не
    # обязателен там, где подпись ставится этим же каталогом состояния.
    key_file = signing.key_path()
    if key_file.exists():
        try:
            return signing.public_key_b64(key_file), f"ключ подписи {key_file.name}"
        except Exception:  # noqa: BLE001 — нет ключа — значит нет и доверия
            return "", "ключ подписи есть, но открытый ключ не получен"
    return "", "доверенного ключа нет"


def read_license(path: str | pathlib.Path | None = None,
                 baseline: dict[str, Any] | None = None,
                 public_key: str | None = None) -> LicenseInfo:
    """Проверить подпись файла лицензии и прочитать издание ИЗ ПОДПИСАННОГО.

    Порядок не случаен: сначала подпись, потом данные. Обратный порядок
    позволил бы подделать издание правкой текста, оставив прежнюю подпись.
    """
    target = license_path(path)
    info = LicenseInfo(file=str(target))
    if not target.exists():
        info.reason = f"файла лицензии нет: {target}"
        return info
    try:
        signing.verify_file(target)
    except signing.SigningUnavailable as exc:
        info.state = "unverifiable"
        info.reason = f"проверка подписи невозможна: {exc}"
        return info
    except signing.SignatureBroken as exc:
        info.state = "forged"
        info.reason = f"файл лицензии не прошёл проверку подписи: {exc}"
        return info
    except Exception as exc:  # noqa: BLE001 — неожидаемое не выдаётся за норму
        info.state = "broken"
        info.reason = f"проверка подписи завершилась ошибкой {type(exc).__name__}: {exc}"
        return info

    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        info.state = "broken"
        info.reason = f"подписанный файл лицензии не разбирается: {type(exc).__name__}"
        return info
    if not isinstance(payload, dict):
        info.state = "broken"
        info.reason = "подписанный файл лицензии не является объектом JSON"
        return info

    # Целостность подтверждена. Теперь АВТОРСТВО: ключ из файла подписи должен
    # совпасть с доверенным. Без этой сверки подпись доказывала бы только то,
    # что файл не менялся после того, как его подписал кто угодно.
    # Открытый ключ подписи живёт в ФАЙЛЕ ПОДПИСИ, а не в подписанном тексте:
    # именно им проверялась подпись. Читать его из файла лицензии значило бы
    # сравнивать доверенный ключ с полем, которое подписывающий может написать
    # любым — и сверка авторства превратилась бы в формальность.
    # Замер 24.10.2026: в первом варианте читалось неверное поле, и все лицензии
    # отвергались как «другой ключ» (пустая строка вместо ключа).
    sig_file = target.with_name(target.name + ".sig")
    try:
        sig_payload = json.loads(sig_file.read_text(encoding="utf-8"))
        signer = str(sig_payload.get("public_key") or "").strip()
    except Exception as exc:  # noqa: BLE001
        info.state = "broken"
        info.reason = f"файл подписи не разбирается: {type(exc).__name__}"
        return info

    trusted, trusted_source = trusted_public_key(public_key)
    signer = signer or "(пусто)"
    if not trusted:
        info.state = "untrusted"
        info.reason = (
            "целостность файла подтверждена, но доверенного ключа нет "
            f"({trusted_source}): авторство лицензии не подтверждено, платное "
            "издание не действует"
        )
        return info
    if signer != trusted:
        info.state = "forged"
        info.reason = (
            "подпись сделана другим ключом: в файле подписи "
            f"«{signer[:16]}…», доверенный «{trusted[:16]}…» ({trusted_source})"
        )
        return info

    block = (baseline or {}).get("license") if isinstance(baseline, dict) else None
    block = block if isinstance(block, dict) else {}
    edition_field = str(block.get("edition_field") or "edition")
    expiry_field = str(block.get("expiry_field") or "expires_at")
    licensee_field = str(block.get("licensee_field") or "licensee")

    claimed = str(payload.get(edition_field) or "").strip()
    info.licensee = str(payload.get(licensee_field) or "").strip()
    info.expires_at = str(payload.get(expiry_field) or "").strip()

    if baseline is not None:
        order = editions(baseline)
    else:
        order = []
    if not claimed:
        info.state = "broken"
        info.reason = (
            f"в подписанном файле лицензии нет поля «{edition_field}»: издание не названо"
        )
        return info
    if order and claimed not in order:
        info.state = "broken"
        info.reason = (
            f"в файле лицензии названо издание «{claimed}», которого нет в закрытом "
            f"списке ({', '.join(order)})"
        )
        return info
    info.edition = claimed

    if info.expires_at:
        try:
            expires = time.strptime(info.expires_at, "%Y-%m-%d")
        except ValueError:
            info.state = "broken"
            info.reason = (
                f"срок действия лицензии «{info.expires_at}» не разбирается как ГГГГ-ММ-ДД"
            )
            return info
        if expires < time.localtime()[:3]:
            info.state = "expired"
            info.reason = f"срок действия лицензии истёк {info.expires_at}"
            return info
        # Предупреждение ЗАРАНЕЕ: до 23.11.2026 о сроке узнавали в день, когда
        # платные операции уже перестали работать. Лицензия при этом действует —
        # молчаливое понижение за месяц до срока было бы неверным.
        left = (time.mktime(expires) - time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))) / 86400
        days_left = int(round(left))
        if 0 <= days_left <= EXPIRY_WARN_DAYS:
            info.days_left = days_left
            info.warning = (
                f"срок действия лицензии истекает {info.expires_at} — через {days_left} дн."
            )

    info.state = "valid"
    info.reason = "подпись сходится, издание названо в подписанном файле"
    return info


# ---------------------------------------------------------------------------
# Состояние слоя
# ---------------------------------------------------------------------------


@dataclass
class EditionState:
    """Разрешённое издание и его возможности. Все поля — измеренные факты."""

    declared: str = "community"
    effective: str = "community"
    features: list[str] = field(default_factory=list)
    license: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    missing: list[dict[str, Any]] = field(default_factory=list)
    #: Возможности с НЕПОЛНЫМ составом: часть их операций в сборке есть, часть нет.
    #: Возможность при этом действует — отказ по чужому отсутствию отнимал бы
    #: работающие операции (замер 03.12.2026: живой сервер отказывал `search`,
    #: потому что в его сборке не было `grep`, а код на диске был новее).
    partial: list[dict[str, Any]] = field(default_factory=list)
    order: list[str] = field(default_factory=list)
    baseline: str = ""
    resolved: bool = True
    operations: list[str] = field(default_factory=list)
    _baseline: dict[str, Any] = field(default_factory=dict, repr=False)

    # ------------- свойства -------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "declared": self.declared,
            "edition": self.effective,
            "resolved": self.resolved,
            "features": list(self.features),
            "missing": [dict(item) for item in self.missing],
            "partial": [dict(item) for item in self.partial],
            "license": dict(self.license),
            "notes": list(self.notes),
            "order": list(self.order),
            "baseline": self.baseline,
            "operations_declared": len(self.operations),
        }

    def _op_index(self) -> dict[str, list[str]]:
        """Операция → возможности: индекс строится один раз на состояние.

        `decide` вызывается на КАЖДОЙ операции фасада. Пересборка двух словарей
        из базовой линии на каждый вызов была лишней работой и аллокациями на
        горячем пути (профиль 29.12.2026: `operations_index` — 3 мс на 25
        вызовов `symbol`). Базовая линия неизменна на время жизни состояния,
        поэтому индекс кэшируется в экземпляре отдельным атрибутом (не полем
        dataclass, чтобы не менять сравнение и `to_dict`).
        """
        cached = getattr(self, "_op_index_cache", None)
        if cached is None:
            cached = operations_index(self._baseline)
            self._op_index_cache = cached
        return cached

    def _feature_map(self) -> dict[str, dict[str, Any]]:
        """Возможность → её описание; индекс строится один раз на состояние."""
        cached = getattr(self, "_feature_map_cache", None)
        if cached is None:
            cached = feature_index(self._baseline)
            self._feature_map_cache = cached
        return cached

    def _claim_sets(self) -> tuple[set[str], set[str]]:
        """Множества операций сборки и доступных возможностей — без пересборки."""
        cached = getattr(self, "_claim_sets_cache", None)
        if cached is None:
            cached = (set(self.operations), set(self.features))
            self._claim_sets_cache = cached
        return cached

    def feature_edition(self, feature: str) -> str:
        item = self._feature_map().get(feature) or {}
        return str(item.get("edition") or "")

    def decide(self, operation: str, mode: str = "") -> dict[str, Any]:
        """Разрешена ли операция. Возвращает решение с причиной в любом случае.

        Причина нужна и при разрешении: она попадает в отчёт и объясняет,
        ПОЧЕМУ операция доступна (`feature`), а не оставляет читателя
        догадываться.

        `mode` нужен там, где одна операция держит ДВЕ СТОРОНЫ одной сделки.
        Офлайн-лицензия — ровно такой случай: `issue` и `transfer` выпускает
        правообладатель (закрытый контур), а `request` и `accept` выполняет
        ПОКУПАТЕЛЬ на своей установке. Гейт по одному имени операции требовал
        платного издания, чтобы получить платное издание: отпечаток установки
        называет `request`, и на Community покупатель не мог его назвать.
        Замер 22.11.2026: заявка на покупку была невыполнима кодом. Сторона
        покупателя названа в ДАННЫХ (`buyer_modes`), а не выведена здесь по
        имени операции: второй такой операции имя не поможет.
        """
        op = str(operation or "").strip()
        if op.startswith("op_"):
            op = op[3:]
        wanted = str(mode or "").strip().lower()
        if not self.resolved:
            return {
                "allowed": False,
                "operation": op,
                "reason": self.notes[0] if self.notes else "слой изданий не разрешён",
                "feature": None,
                "requires_edition": None,
            }
        claims = self._op_index().get(op) or []
        if not claims:
            return {
                "allowed": False,
                "operation": op,
                "reason": (
                    f"операция «{op}» не объявлена в базовой линии изданий: "
                    "неизвестная операция не разрешается по умолчанию"
                ),
                "feature": None,
                "requires_edition": None,
            }
        build_ops, available = self._claim_sets()
        op_missing = bool(build_ops) and op not in build_ops
        if wanted:
            for name in claims:
                feature = self._feature_map().get(name) or {}
                buyer_modes = [str(x).strip().lower()
                               for x in (feature.get("buyer_modes") or [])]
                if wanted in buyer_modes:
                    return {
                        "allowed": True,
                        "operation": op,
                        "reason": (
                            f"режим «{wanted}» — сторона покупателя возможности "
                            f"«{name}»: он выполняется на любой установке, "
                            "издание открывает сторону правообладателя"
                        ),
                        "feature": None,
                        "requires_edition": None,
                        "buyer_side": True,
                    }
        for name in claims:
            if name in available and not op_missing:
                return {
                    "allowed": True,
                    "operation": op,
                    "reason": f"возможность «{name}» входит в издание {self.effective}",
                    "feature": name,
                    "requires_edition": self.feature_edition(name),
                }
        # Ни одна возможность не действует: выбирается самая близкая причина.
        name = claims[0]
        required = self.feature_edition(name)
        dropped = {str(item.get("name")): item for item in self.missing}
        absent = list((dropped.get(name) or {}).get("absent_operations") or [])
        feature = self._feature_map().get(name) or {}
        status = str(feature.get("status") or "").strip()
        planned = str(feature.get("planned") or "").strip()
        if op_missing and status != "declared":
            # Причина отказа называет СВОЮ операцию, а не соседнюю: 03.12.2026
            # живой сервер отвечал «в сборке нет операции grep» на вызов `search`.
            reason = (
                f"операции «{op}» в этой сборке нет, хотя она объявлена в издании "
                f"{required} (возможность «{name}»): либо процесс работает на коде "
                "старше диска и нужен перезапуск сервера, либо операция объявлена, "
                "но не написана"
            )
        elif status == "declared":
            # Причина отказа обязана называть статус: иначе «нужно издание pro»
            # читается как «допишите лицензию и всё заработает», хотя кода нет.
            reason = (
                f"возможность «{name}» объявлена как запланированная (издание {required}): "
                f"в сборке её операций нет — "
                f"{planned or 'что именно не написано, в данных не сказано'}"
            )
        elif absent:
            reason = (
                f"возможность «{name}» объявлена в издании {required}, но в сборке нет "
                f"её операций: {', '.join(str(x) for x in absent)}"
            )
        else:
            reason = (
                f"операция «{op}» не входит в издание {self.effective}: "
                f"возможность «{name}» появляется в издании {required}"
            )
        note = importance_note(self._baseline, name, self.effective)
        if note:
            reason = f"{reason}; {note}"
        return {
            "allowed": False,
            "operation": op,
            "reason": reason,
            "feature": name,
            "requires_edition": required,
        }

    def require(self, operation: str) -> None:
        """Отказ, если операция вне издания. Единственная точка проверки."""
        decision = self.decide(operation)
        if not decision["allowed"]:
            raise EditionRefusal(str(decision["reason"]))


# ---------------------------------------------------------------------------
# Разрешение
# ---------------------------------------------------------------------------


def declared_edition() -> tuple[str, str]:
    """Что ЗАЯВЛЕНО как издание и откуда. Возвращает (издание, источник).

    Читается ФАЙЛ настроек, а не слияние с умолчаниями: `SettingsStore.load()`
    отдаёт значение по умолчанию для незаписанного ключа, и отличить «владелец
    выбрал community» от «ничего не выбрано» по нему нельзя. Замер
    24.10.2026: из-за этого действующая лицензия pro не давала ничего —
    умолчание читалось как явное заявление и понижало издание.
    """
    from_env = str(os.environ.get(DECLARED_ENV) or "").strip()
    if from_env:
        return from_env, f"переменная окружения {DECLARED_ENV}"
    try:
        from .settings import SettingsStore

        store = SettingsStore()
        raw = util.read_json(store.path, default=None)
        source_map: dict[str, Any] = raw if isinstance(raw, dict) else {}
        nested = source_map.get("settings")
        if isinstance(nested, dict):
            source_map = nested
        value = str(source_map.get("edition") or "").strip()
    except Exception:  # noqa: BLE001 — настройки не имеют права ломать слой
        value = ""
    if value:
        return value, "настройка edition"
    return "", "не задано"


def feature_denial(feature: str) -> str:
    """Причина отказа по ВОЗМОЖНОСТИ или пустая строка.

    Нужна там, где действие запускается не операцией фасада: проход извлечения
    стартует командой `docgraph build` и флагом `index --doc-graph`, и `op_*`,
    который обернула бы общая проверка изданий, у него нет. Проверка та же по
    смыслу («возможность объявлена в данных, действует издание»), поэтому и
    текст причины берётся из тех же данных, а не пишется заново.
    """
    name = str(feature or "").strip()
    if not name:
        return ""
    try:
        state = resolve()
    except Exception as exc:  # noqa: BLE001 — причина называется, а не глотается
        return f"состояние изданий не разрешено ({type(exc).__name__}: {exc})"
    if not state.resolved:
        return ("состояние изданий не разрешено: "
                + "; ".join(state.notes or ["причина не названа"]))
    if name in state.features:
        return ""
    required = ""
    for item in (getattr(state, "_baseline", None) or {}).get("features") or []:
        if str(item.get("name")) == name:
            required = str(item.get("edition") or "")
            break
    note = importance_note(getattr(state, "_baseline", None) or {}, name, state.effective)
    tail = f"; {note}" if note else ""
    return (f"возможность «{name}» появляется в издании {required or 'старшем'}, "
            f"действует {state.effective}: действие не выполняется{tail}")


def resolve(*, declared: str | None = None,
            license_file: str | pathlib.Path | None = None,
            baseline_file: str | pathlib.Path | None = None,
            public_key: str | None = None,
            operations: Iterable[str] | None = None) -> EditionState:
    """Разрешить издание и его возможности. Отказ — только через состояние.

    Никаких исключений на «нет файла» и «данные негодны»: состояние
    `resolved=False` с причиной в `notes`. Это деградация вместо падения, и
    вызывающий обязан показать причину, а не заменить её догадкой.
    """
    try:
        baseline = load_baseline(baseline_file)
    except EditionRefusal as exc:
        state = EditionState(
            declared=str(declared or ""),
            effective=UNRESOLVED,
            resolved=False,
            notes=[str(exc)],
        )
        return state

    order = editions(baseline)
    default = str(baseline.get("default") or order[0])
    ops = frozenset(operations) if operations is not None else None
    if ops is None:
        try:
            ops = build_operations()
        except EditionRefusal as exc:
            return EditionState(
                declared=default,
                effective=UNRESOLVED,
                resolved=False,
                notes=[str(exc)],
                baseline=str(baseline.get("_path") or ""),
                order=order,
                _baseline=baseline,
            )

    notes: list[str] = []
    if declared is None:
        claimed_raw, source = declared_edition()
        explicit = bool(claimed_raw)
        claimed = claimed_raw or default
        if not explicit:
            source = "значение по умолчанию"
    else:
        claimed, source, explicit = str(declared), "аргумент вызова", True
    try:
        rank(baseline, claimed)
    except EditionRefusal as exc:
        return EditionState(
            declared=claimed,
            effective=UNRESOLVED,
            resolved=False,
            notes=[f"заявленное издание недопустимо ({source}): {exc}"],
            baseline=str(baseline.get("_path") or ""),
            order=order,
            _baseline=baseline,
        )

    license_info = read_license(license_file, baseline, public_key)
    if license_info.state != "absent" and not license_info.valid:
        notes.append(
            f"лицензия не действует ({license_info.state}): {license_info.reason}"
        )
    elif getattr(license_info, "warning", ""):
        notes.append(f"лицензия действует, но {license_info.warning}")

    required_from = str((baseline.get("license") or {}).get("required_from") or default)
    paid = rank(baseline, required_from)

    # Правило: ЛИЦЕНЗИЯ ДАЁТ, ЗАЯВЛЕНИЕ ТОЛЬКО ПОНИЖАЕТ.
    if license_info.valid:
        granted = rank(baseline, license_info.edition)
        if explicit:
            wanted = rank(baseline, claimed)
            if wanted < granted:
                notes.append(
                    f"лицензия допускает издание {license_info.edition}, но заявлено "
                    f"{claimed} ({source}) — действует {claimed}"
                )
            effective_name = order[min(wanted, granted)]
        else:
            effective_name = license_info.edition
    else:
        # Платное издание без действующей лицензии не действует: иначе
        # достаточно было бы написать нужное имя в настройке.
        if rank(baseline, claimed) >= paid:
            notes.append(
                f"заявлено издание {claimed} ({source}), но действующей лицензии нет — "
                f"возможности ограничены изданием {default}"
            )
            effective_name = default
        else:
            effective_name = claimed

    features_available: list[str] = []
    missing: list[dict[str, Any]] = []
    partial: list[dict[str, Any]] = []
    limit = rank(baseline, effective_name)
    for item in baseline.get("features") or []:
        name = str(item["name"])
        edition = str(item.get("edition"))
        # Статус едет в ответ вместе с причиной. Без него `missing` смешивал два
        # разных состояния: «написано, но действует другое издание» и «объявлено,
        # кода нет». Читатель видел одно и то же «появляется в издании pro» и не
        # мог отличить обещание от готовой работы.
        status = str(item.get("status") or "").strip()
        planned = str(item.get("planned") or "").strip()
        if rank(baseline, edition) > limit:
            if status == "declared":
                reason = (
                    "возможность объявлена как запланированная: в сборке её операций "
                    f"нет — {planned or 'что именно не написано, в данных не сказано'}"
                )
            else:
                reason = f"возможность появляется в издании {edition}"
            missing.append({
                "name": name,
                "edition": edition,
                "status": status,
                "reason": reason,
                "absent_operations": [],
            })
            continue
        declared_ops: list[str] = []
        for raw_op in item.get("operations") or []:
            op_name = str(raw_op).strip()
            if op_name.startswith("op_"):
                op_name = op_name[3:]
            declared_ops.append(op_name)
        absent = [op for op in declared_ops if op not in ops]
        if absent and len(absent) < len(declared_ops):
            # Часть операций сборки нет. Возможность остаётся действующей для
            # тех, что есть, а отсутствие называется поимённо в разделе partial.
            # Правило обратного («нет одной — нет всей возможности») отнимало
            # работающее: 03.12.2026 процесс MCP отказывал `search`, потому что в
            # его сборке не было `grep`, и причина отказа называла не ту операцию.
            partial.append({
                "name": name,
                "edition": edition,
                "status": status,
                "absent_operations": absent,
                "reason": (
                    "часть операций возможности объявлена, но в сборке их нет: "
                    + ", ".join(str(x) for x in absent)
                ),
            })
        elif absent:
            if status == "declared":
                reason = (
                    "возможность объявлена как запланированная: в сборке нет её "
                    f"операций — {planned or 'что именно не написано, в данных не сказано'}"
                )
            else:
                reason = "в сборке нет операций, которые открывает возможность"
            missing.append({
                "name": name,
                "edition": edition,
                "status": status,
                "reason": reason,
                "absent_operations": absent,
            })
            continue
        features_available.append(name)

    if missing:
        notes.append(
            f"объявлено, но недоступно возможностей: {len(missing)} — причина у каждой "
            "названа в разделе missing"
        )
    if partial:
        notes.append(
            f"возможностей с неполным составом сборки: {len(partial)} — отсутствующие "
            "операции названы в разделе partial"
        )

    return EditionState(
        declared=claimed,
        effective=effective_name,
        features=features_available,
        license=license_info.to_dict(),
        notes=notes,
        missing=missing,
        partial=partial,
        order=order,
        baseline=str(baseline.get("_path") or ""),
        operations=sorted(ops),
        _baseline=baseline,
    )


def describe(state: EditionState) -> str:
    """Короткая строка для журнала и отчёта: издание, возможностей, лицензия."""
    return (
        f"edition={state.effective} features={len(state.features)} "
        f"license={state.license.get('state') or 'absent'}"
    )
