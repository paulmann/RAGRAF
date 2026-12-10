"""Брокер секретов (издание Pro): выдача по запросу и плановая смена.

Зачем модуль
    Хранилище (`src/ragraf/vault.py`) отвечает на вопрос «кому разрешена
    запись» и хранит значение под шифром. Этого мало для работы команды:
    право «навсегда» и право «на пять минут ради этой задачи» — разные права, а
    журнал хранилища говорит «кто взял», но не отвечает на вопрос «на сколько и
    по чьему разрешению». Здесь появляются три вещи, которых в хранилище нет:
    аренда (срок), распорядитель (кто выдал) и план смены (когда значение
    обязано измениться).

    Отсюда две операции:

      * ``broker_issue`` — выдача по запросу: аренда со сроком, распорядителем и
        причиной; владелец записи может выдать её другому агенту, а агент может
        получить её себе, если право у него уже есть. Погашение аренды
        одноразовое: значение отдаётся один раз, повтор получает отказ.
      * ``broker_rotate`` — плановая смена: ``status`` показывает, что просрочено
        и что запланировано; ``plan`` задаёт срок; ``run`` меняет значение,
        поднимает версию и отзывает все аренды этой записи.

Почему это Pro, а не Community
    Хранилище с правами, аудитом и шифрованием остаётся в Community — базовая
    безопасность не платная. Платное здесь — служба: срок, распорядитель,
    одноразовая выдача, план смены. Поэтому файл объявлен закрытым
    (`pro_only` в `tools/release/manifest-enterprise.toml`, исключение в
    `tools/release/manifest.toml`), а операции фасада в сборке без модуля
    отвечают отказом с причиной, а не пустым ответом.

Восемь свойств, которые держит модуль (и которые проверяются поведением)
    1. **Аренда всегда со сроком.** Срок задаётся при выдаче и ограничен
       сверху настройкой `broker_max_ttl_minutes`: бессрочной выдачи нет.
    2. **Распорядитель назван.** Выдать запись ДРУГОМУ агенту может только
       автор записи (или администратор). Чужой агент, попросивший за третье
       лицо, получает отказ `not_owner` с названным владельцем.
    3. **Причина обязательна.** Настройка `broker_require_reason` (по умолчанию
       включена) не даёт выдать значение без причины: причина попадает в аудит
       той же цепочкой хэшей, что и остальные записи.
    4. **Погашение одноразовое.** Аренда отдаёт значение один раз; повторный
       запрос получает `lease_used`, а не второе значение.
    5. **Аренда помнит версию.** Если значение сменилось после выдачи аренды,
       аренда отказывает `lease_stale` вместо того, чтобы выдать НОВОЕ значение
       по СТАРОМУ разрешению.
    6. **Просроченная и отозванная аренда не действует.** Срок проверяется при
       каждом погашении; смена значения отзывает все аренды записи.
    7. **Хранилище хранилищем.** Схема `catalog/secrets.sqlite` не меняется:
       аренды и планы лежат отдельным файлом `catalog/broker.json`, который
       пишется атомарно и под замком. Битый файл состояния — отказ
       `store_broken`, а не «начать с чистого листа»: молчаливая потеря аренд
       означала бы молчаливую выдачу прав заново.
    8. **Ничего не отдаётся сверх запрошенного.** Ответ аренды не содержит
       значения; значение приходит единственным полем `value` у погашения, и в
       журнал статистики оно не попадает (это делает вызывающая сторона тем же
       правилом, что у `secret_reveal`).

Что этим модулем НЕ делается
    * запись значения в обход хранилища: смена значения идёт через
      `vault.set()` с сохранением всех полей записи;
    * вторая проверка прав: право на запись решает `vault._may_read()`, здесь
      только надстройка срока и распорядителя;
    * управление парком установок и коннекторы к внешним системам — их в этой
      сборке нет (см. раздел `roadmap` базовой линии изданий).

Опора на «внутренние» методы хранилища названа честно
    Модуль берёт `_connect`, `_audit`, `_row_or_none`, `_may_read`, `_decrypt`
    и `master()` у `Vault`. Это осознанно: журнал доступа обязан быть ОДИН и с
    одной цепочкой хэшей, а второе место, где решается «кому можно», неизбежно
    разошлось бы с первым. Публичного API для «записать в аудит» и «расшифровать
    без проверки права» в хранилище нет и не должно быть: вызывать их вправе
    только то, что само проверяет право, — этот модуль и `vault_ops`.

Автор: Mikhail Deynekin
Сайт: https://Deynekin.com
Почта: Mikhail@Deynekin.com
"""

from __future__ import annotations

import contextlib
import json
import os
import secrets as _secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from . import vault as vault_mod

#: Файл состояния брокера. Лежит рядом с хранилищем, но отдельно от него:
#: схема `secrets.sqlite` не меняется.
LEASE_FILE = "broker.json"

#: Схема файла состояния. Незнакомая схема — отказ, а не догадка о полях.
SCHEMA = 1

#: Значения по умолчанию. Дублируют настройки затем, чтобы модуль работал и без
#: файла настроек (проверки и урезанная установка), но источник истины — настройка.
DEFAULT_TTL_MINUTES = 60
DEFAULT_MAX_TTL_MINUTES = 1440
DEFAULT_ROTATE_DAYS = 90
DEFAULT_VALUE_BYTES = 24

#: Замок состояния. Ожидание ограничено: «висеть вечно» на занятом замке хуже
#: отказа с причиной. Замок старше LOCK_STALE_SECONDS считается брошенным —
#: иначе упавший процесс заблокировал бы брокер навсегда.
LOCK_STALE_SECONDS = 30.0
LOCK_TIMEOUT_SECONDS = 5.0

#: Состояния аренды. Список закрытый: состояние вне списка читается как отказ.
LEASE_ACTIVE = "active"
LEASE_USED = "used"
LEASE_REVOKED = "revoked"

#: Режимы `broker_rotate`.
ROTATE_MODES = ("status", "plan", "run")


class BrokerError(Exception):
    """Отказ брокера с машинным кодом причины.

    Код нужен клиенту так же, как у хранилища: по тексту «нельзя» агент не
    отличает «нет такого секрета» от «срок вышел» и «эту запись выдал другой
    распорядитель», а по коду — отличает, не раскрывая лишнего.
    """

    def __init__(self, code: str, message: str = "", detail: dict | None = None):
        self.code = code
        self.message = message or code
        self.detail = detail or {}
        super().__init__(f"{code}: {self.message}")


# ---------------------------------------------------------------------------
# Время, файл состояния, замок
# ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _parse(text: str) -> datetime | None:
    return vault_mod._parse_ts(str(text or ""))


def store_path() -> Path:
    """Путь файла состояния брокера (рядом с хранилищем секретов)."""
    return vault_mod.catalog_dir() / LEASE_FILE


def _empty_state() -> dict[str, Any]:
    return {"schema": SCHEMA, "leases": [], "rotations": {}}


def _load(path: Path) -> dict[str, Any]:
    """Прочитать состояние. Битый или чужой файл — отказ, а не «начать заново».

    Почему отказ. Пустой список аренд не выглядит поломкой: брокер просто выдаст
    новые аренды по правам хранилища. То есть молчаливая перезапись битого файла
    стирает выданные ограничения и выдаёт права заново — это расширение доступа,
    а не восстановление.
    """
    if not path.is_file():
        return _empty_state()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BrokerError(
            "store_broken",
            f"файл состояния брокера {path.name} не прочитан ({type(exc).__name__}): "
            "аренды не восстановлены, выдача остановлена",
            {"path": str(path)},
        ) from exc
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise BrokerError(
            "store_broken",
            f"файл состояния брокера {path.name}: схема {raw.get('schema') if isinstance(raw, dict) else '?'} "
            f"вместо {SCHEMA}",
            {"path": str(path)},
        )
    leases = raw.get("leases")
    rotations = raw.get("rotations")
    if not isinstance(leases, list) or not isinstance(rotations, dict):
        raise BrokerError(
            "store_broken",
            f"файл состояния брокера {path.name}: разделы leases и rotations "
            "не той формы — выдача остановлена",
            {"path": str(path)},
        )
    return {"schema": SCHEMA, "leases": leases, "rotations": rotations}


def _save(path: Path, state: dict[str, Any]) -> None:
    """Атомарная замена файла состояния: временный файл и `os.replace`.

    Иначе обрыв записи оставил бы половину файла, а следующее чтение объявило бы
    состояние битым — то есть потеряло бы аренды из-за сбоя питания.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with open(temp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(payload + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        # Права не сузились — не повод терять операцию: файл всё равно лежит в
        # каталоге состояния, доступ к которому уже ограничен.
        pass


@contextlib.contextmanager
def _locked(path: Path, *, timeout: float = LOCK_TIMEOUT_SECONDS) -> Iterator[None]:
    """Замок на время «прочитать — изменить — записать».

    Замок файловый и честно ограничен по времени. Брошенный замок (процесс упал)
    снимается по возрасту: иначе один сбой записи остановил бы выдачу навсегда.
    """
    lock = path.with_suffix(path.suffix + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + max(0.1, float(timeout))
    while True:
        try:
            handle = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(handle, f"{os.getpid()} {_iso(_now())}".encode("ascii", "replace"))
            finally:
                os.close(handle)
            break
        except FileExistsError:
            try:
                age = time.time() - lock.stat().st_mtime
            except FileNotFoundError:
                continue
            if age > LOCK_STALE_SECONDS:
                with contextlib.suppress(FileNotFoundError):
                    lock.unlink()
                continue
            if time.monotonic() > deadline:
                raise BrokerError(
                    "store_busy",
                    f"состояние брокера занято другим вызовом дольше {int(timeout)} с "
                    f"({lock.name}, возраст {int(age)} с): повтор не выполнен",
                    {"lock": str(lock)},
                )
            time.sleep(0.05)
    try:
        yield
    finally:
        with contextlib.suppress(FileNotFoundError):
            lock.unlink()


# ---------------------------------------------------------------------------
# Журнал: тот же, что у хранилища
# ---------------------------------------------------------------------------


def _audit(v: vault_mod.Vault, *, op: str, name: str, actor: vault_mod.Actor,
           result: str, reason: str = "") -> None:
    """Запись в журнал доступа хранилища — ОДНОЙ цепочкой хэшей.

    Свой журнал у брокера разошёлся бы с журналом хранилища на первой правке, и
    «кто взял значение» отвечалось бы двумя файлами с разными правилами.
    """
    conn = v._connect()  # noqa: SLF001 — обосновано в шапке модуля
    try:
        v._audit(conn, op=op, name=name, actor=actor, result=result,  # noqa: SLF001
                 reason=reason)
    finally:
        conn.close()


def _enabled(v: vault_mod.Vault) -> bool:
    return bool(v.setting("broker_enabled"))


def _require_enabled(v: vault_mod.Vault) -> None:
    if not _enabled(v):
        raise BrokerError(
            "broker_disabled",
            "брокер секретов выключен настройкой «broker_enabled»: выдача и смена "
            "не выполняются (хранилище при этом работает как прежде)",
        )
    if not bool(v.setting("secrets_enabled")):
        raise BrokerError(
            "vault_disabled",
            "хранилище секретов выключено настройкой «secrets_enabled»: брокеру "
            "нечего выдавать",
        )


# ---------------------------------------------------------------------------
# Аренды
# ---------------------------------------------------------------------------


def _public_lease(lease: dict[str, Any]) -> dict[str, Any]:
    """Аренда без значения. Поле `value` появляется только при погашении."""
    out = {
        "id": str(lease.get("id") or ""),
        "secret": str(lease.get("secret") or ""),
        "agent": str(lease.get("agent") or ""),
        "issued_by": str(lease.get("issued_by") or ""),
        "issued_at": str(lease.get("issued_at") or ""),
        "expires_at": str(lease.get("expires_at") or ""),
        "reason": str(lease.get("reason") or ""),
        "state": str(lease.get("state") or LEASE_REVOKED),
        "reveals_left": int(lease.get("reveals_left") or 0),
        "secret_version": int(lease.get("secret_version") or 0),
        "used_at": str(lease.get("used_at") or ""),
        "used_by": str(lease.get("used_by") or ""),
        "revoked_at": str(lease.get("revoked_at") or ""),
        "revoked_by": str(lease.get("revoked_by") or ""),
    }
    moment = _parse(out["expires_at"])
    out["expired"] = bool(moment is not None and moment <= _now())
    minutes = 0
    if moment is not None and not out["expired"]:
        minutes = int((moment - _now()).total_seconds() // 60)
    out["minutes_left"] = max(0, minutes)
    return out


def _find_active(state: dict[str, Any], secret: str, agent: str) -> dict[str, Any] | None:
    """Действующая аренда для пары «секрет — агент». Просроченная не действует."""
    wanted_secret = secret.strip().lower()
    wanted_agent = agent.strip().lower()
    best: dict[str, Any] | None = None
    best_moment: datetime | None = None
    now = _now()
    for lease in state.get("leases") or []:
        if not isinstance(lease, dict):
            continue
        if str(lease.get("secret") or "").strip().lower() != wanted_secret:
            continue
        if str(lease.get("agent") or "").strip().lower() != wanted_agent:
            continue
        if str(lease.get("state") or "") != LEASE_ACTIVE:
            continue
        if int(lease.get("reveals_left") or 0) <= 0:
            continue
        moment = _parse(str(lease.get("expires_at") or ""))
        if moment is None or moment <= now:
            continue
        # Берётся самая поздняя по сроку аренда: продление не должно упираться в
        # ранее выданную короткую.
        if best_moment is None or moment > best_moment:
            best = lease
            best_moment = moment
    return best


def _owner(row: Any) -> str:
    return str(row["created_by"] or "")


def _is_owner(actor: vault_mod.Actor, row: Any) -> bool:
    owner = _owner(row)
    return bool(actor.admin or (owner and actor.label.lower() == owner.lower()))


def _hand_out(v: vault_mod.Vault, state: dict[str, Any], path: Path,
              lease: dict[str, Any], *, actor: vault_mod.Actor,
              reason: str) -> dict[str, Any]:
    """Погасить аренду: отдать значение ОДИН раз.

    Порядок проверок неслучаен: срок, состояние, остаток, версия, наличие
    записи. Версия стоит до расшифровки, потому что «выдать новое значение по
    старому разрешению» — это выдача прав, которую никто не запрашивал.
    """
    name = str(lease.get("secret") or "")
    moment = _parse(str(lease.get("expires_at") or ""))
    if str(lease.get("state") or "") != LEASE_ACTIVE:
        _audit(v, op="broker_redeem", name=name, actor=actor, result="denied",
               reason=f"lease_{lease.get('state')}")
        raise BrokerError(
            "lease_" + str(lease.get("state") or "revoked"),
            f"аренда {lease.get('id')} больше не действует: состояние "
            f"«{lease.get('state')}»",
        )
    if moment is None or moment <= _now():
        lease["state"] = LEASE_REVOKED
        lease["revoked_at"] = _iso(_now())
        lease["revoked_by"] = "срок"
        _save(path, state)
        _audit(v, op="broker_redeem", name=name, actor=actor, result="denied",
               reason="lease_expired")
        raise BrokerError(
            "lease_expired",
            f"срок аренды истёк ({lease.get('expires_at')}): запросите новую",
        )
    if int(lease.get("reveals_left") or 0) <= 0:
        _audit(v, op="broker_redeem", name=name, actor=actor, result="denied",
               reason="lease_used")
        raise BrokerError("lease_used", "аренда уже погашена: выдача одноразовая")
    row = v._row_or_none(name)  # noqa: SLF001
    if row is None:
        _audit(v, op="broker_redeem", name=name, actor=actor, result="not_found",
               reason="no_such_name")
        raise BrokerError("unknown_secret", "секрет не найден")
    issued_version = int(lease.get("secret_version") or 0)
    current_version = int(row["ver"] or 1)
    if issued_version and issued_version != current_version:
        lease["state"] = LEASE_REVOKED
        lease["revoked_at"] = _iso(_now())
        lease["revoked_by"] = "смена значения"
        _save(path, state)
        _audit(v, op="broker_redeem", name=name, actor=actor, result="denied",
               reason="lease_stale")
        raise BrokerError(
            "lease_stale",
            f"значение сменилось после выдачи аренды (версия {issued_version} → "
            f"{current_version}): аренда отозвана, запросите новую",
        )
    value = vault_mod._decrypt(v.master(), str(row["id"]), str(row["name"]),  # noqa: SLF001
                               current_version, str(row["nonce"]),
                               str(row["ciphertext"]))
    conn = v._connect()  # noqa: SLF001
    try:
        conn.execute(
            "UPDATE secret SET reveal_count = reveal_count + 1,"
            " last_revealed_at = ?, last_revealed_by = ? WHERE id = ?",
            (_iso(_now()), f"broker:{actor.label}"[:120], row["id"]),
        )
        conn.commit()
    finally:
        conn.close()
    lease["state"] = LEASE_USED
    lease["reveals_left"] = 0
    lease["used_at"] = _iso(_now())
    lease["used_by"] = actor.label
    _save(path, state)
    _audit(v, op="broker_redeem", name=name, actor=actor, result="ok",
           reason=f"lease={lease.get('id')}; {reason}".strip("; "))
    payload = {"lease": _public_lease(lease), "secret": _public_meta(row),
               "value": value, "redeemed": True, "revealed_at": _iso(_now()),
               "reason": reason}
    return payload


def _public_meta(row: Any) -> dict[str, Any]:
    """Метаданные записи без значения: те же поля, что у `secret_show`."""
    return {
        "name": row["name"],
        "kind": row["kind"],
        "service": row["service"],
        "label": row["label"],
        "owner": row["owner"],
        "project": row["project"],
        "visibility": str(row["visibility"] or "all"),
        "masked": "****",
        "version": int(row["ver"] or 1),
        "expires_at": row["expires_at"],
        "created_by": row["created_by"],
    }


def issue(vault: vault_mod.Vault | None = None, store: Path | None = None, *,
          actor: vault_mod.Actor, secret: str = "", agent: str = "",
          ttl_minutes: int = 0, reason: str = "",
          reveal: bool = True) -> dict[str, Any]:
    """Выдать секрет по запросу: аренда со сроком, распорядителем и причиной.

    Два случая, и оба заканчиваются арендой — они различаются только тем, кому
    она выдана:

      * **себе** — нужен действующий доступ в хранилище (право решает
        `vault._may_read`); значение отдаётся сразу, если `reveal` истинно;
      * **другому агенту** — нужен статус распорядителя: автор записи или
        администратор. Значение при этом НЕ возвращается: его получит названный
        агент при своём вызове.

    Повторный вызов тем же агентом по уже выданной аренде погашает её, а не
    создаёт вторую: иначе «одноразовость» держалась бы на честном слове клиента.
    """
    v = vault or vault_mod.Vault()
    path = Path(store) if store is not None else store_path()
    name = str(secret or "").strip()
    if not name:
        raise BrokerError("bad_secret", "не назван секрет: поле secret")
    if any(ch in name for ch in "\r\n\t"):
        raise BrokerError("bad_secret", "имя секрета не должно содержать переводов строк")
    _require_enabled(v)
    text_reason = str(reason or "").strip()
    if bool(v.setting("broker_require_reason")) and not text_reason:
        _audit(v, op="broker_issue", name=name, actor=actor, result="denied",
               reason="reason_required")
        raise BrokerError(
            "reason_required",
            "укажите причину выдачи (поле reason): без неё журнал отвечает «кто "
            "взял», но не «зачем»",
        )
    row = v._row_or_none(name)  # noqa: SLF001
    if row is None:
        _audit(v, op="broker_issue", name=name, actor=actor, result="not_found",
               reason="no_such_name")
        raise BrokerError("unknown_secret", "секрет не найден")
    expiry = _parse(str(row["expires_at"] or ""))
    if expiry is not None and expiry <= _now():
        _audit(v, op="broker_issue", name=name, actor=actor, result="denied",
               reason="secret_expired")
        raise BrokerError(
            "secret_expired",
            f"срок самой записи истёк ({row['expires_at']}): выдать её нельзя, "
            "пока значение не заменено",
        )
    target = str(agent or "").strip() or actor.label
    if not target:
        raise BrokerError("bad_agent", "не назван агент, которому выдаётся аренда")
    ttl = int(ttl_minutes or v.setting("broker_default_ttl_minutes")
              or DEFAULT_TTL_MINUTES)
    max_ttl = int(v.setting("broker_max_ttl_minutes") or DEFAULT_MAX_TTL_MINUTES)
    if ttl <= 0 or ttl > max_ttl:
        _audit(v, op="broker_issue", name=name, actor=actor, result="denied",
               reason="bad_ttl")
        raise BrokerError(
            "bad_ttl",
            f"срок аренды {ttl} мин вне допустимого: от 1 до {max_ttl} мин "
            "(настройка «broker_max_ttl_minutes»)",
        )

    with _locked(path):
        state = _load(path)
        lease = _find_active(state, name, target)
        if lease is not None:
            if not reveal:
                _audit(v, op="broker_issue", name=name, actor=actor, result="ok",
                       reason=f"lease-active {lease.get('id')}")
                return {"lease": _public_lease(lease), "redeemed": False,
                        "state": "lease-active",
                        "note": "аренда уже выдана и ещё действует"}
            return _hand_out(v, state, path, lease, actor=actor, reason=text_reason)

        allowed, why = v._may_read(row, actor)  # noqa: SLF001
        if target.lower() != actor.label.lower() and not _is_owner(actor, row):
            _audit(v, op="broker_issue", name=name, actor=actor, result="denied",
                   reason="not_owner")
            owner = _owner(row) or "не указан"
            raise BrokerError(
                "not_owner",
                f"выдать запись другому агенту может её автор ({owner}) или "
                "администратор: право на запись не даёт права распоряжаться",
            )
        if target.lower() == actor.label.lower() and not allowed:
            _audit(v, op="broker_issue", name=name, actor=actor, result="denied",
                   reason=why)
            raise BrokerError(
                "no_access",
                "запись существует и вам не разрешена: попросите аренду у её автора",
            )
        moment = _now()
        lease = {
            "id": _secrets.token_hex(8),
            "secret": str(row["name"]),
            "agent": target,
            "issued_by": actor.label,
            "issued_at": _iso(moment),
            "expires_at": _iso(moment + timedelta(minutes=ttl)),
            "reason": text_reason,
            "state": LEASE_ACTIVE,
            "reveals_left": 1,
            "secret_version": int(row["ver"] or 1),
        }
        state["leases"].append(lease)
        _save(path, state)
        _audit(v, op="broker_issue", name=name, actor=actor, result="ok",
               reason=f"{target}:{ttl}m; {text_reason}".strip("; "))
        if reveal and target.lower() == actor.label.lower():
            return _hand_out(v, state, path, lease, actor=actor, reason=text_reason)
        return {"lease": _public_lease(lease), "redeemed": False,
                "state": "lease-active",
                "note": "аренда выдана другому агенту: значение получит он, а не вы"}


# ---------------------------------------------------------------------------
# Плановая смена
# ---------------------------------------------------------------------------


def _schedule_for(state: dict[str, Any], name: str) -> dict[str, Any]:
    entry = (state.get("rotations") or {}).get(name) or {}
    return dict(entry) if isinstance(entry, dict) else {}


def _rotate_status(v: vault_mod.Vault, path: Path, *,
                   actor: vault_mod.Actor) -> dict[str, Any]:
    """Что запланировано, что просрочено. Ничего не пишет.

    Считается по тем записям, которые видны вызывающему: имя секрета — уже
    сведение, и отдавать список чужих записей «на всякий случай» незачем.
    Полный список видит администратор хранилища своим путём.
    """
    state = _load(path)
    now = _now()
    listed = v.list(actor=actor, limit=100000)  # noqa: SLF001 — публичный вызов
    leases = [item for item in state.get("leases") or [] if isinstance(item, dict)]
    items: list[dict[str, Any]] = []
    overdue: list[str] = []
    planned = 0
    for item in listed.get("items") or []:
        name = str(item.get("name") or "")
        plan = _schedule_for(state, name)
        every = int(plan.get("every_days") or 0)
        next_at = str(plan.get("next_at") or "")
        moment = _parse(next_at)
        is_overdue = bool(moment is not None and moment <= now)
        if every:
            planned += 1
        if is_overdue:
            overdue.append(name)
        active = sum(1 for lease in leases
                     if str(lease.get("secret") or "") == name
                     and str(lease.get("state") or "") == LEASE_ACTIVE)
        items.append({
            "secret": name,
            "planned": bool(every),
            "every_days": every,
            "last_at": str(plan.get("last_at") or ""),
            "next_at": next_at,
            "days_left": (int((moment - now).total_seconds() // 86400)
                          if moment is not None else None),
            "overdue": is_overdue,
            "leases_active": active,
            "version": int(item.get("version") or 0),
            "expires_at": str(item.get("expires_at") or ""),
            "expired": bool(item.get("expired")),
        })
    items.sort(key=lambda row: (not row["overdue"], row["next_at"] or "9999", row["secret"]))
    return {
        "mode": "status",
        "checked_at": _iso(now),
        "planned": planned,
        "unplanned": len(items) - planned,
        "overdue": overdue,
        "leases_active": sum(1 for lease in leases
                             if str(lease.get("state") or "") == LEASE_ACTIVE),
        "secrets": items,
    }


def rotate(vault: vault_mod.Vault | None = None, store: Path | None = None, *,
           actor: vault_mod.Actor, secret: str = "", mode: str = "status",
           every_days: int = 0, value: str = "", reason: str = "") -> dict[str, Any]:
    """Плановая смена значения: ``status`` | ``plan`` | ``run``.

    Порядок в `run` назван явно: сначала меняется значение в хранилище, потом
    отзываются аренды. Обратный порядок оставил бы окно, в котором аренда уже
    отозвана, а значение ещё старое; при этом обрыв между шагами безопасен —
    аренда помнит версию и откажет `lease_stale` (свойство 5).
    """
    v = vault or vault_mod.Vault()
    path = Path(store) if store is not None else store_path()
    what = str(mode or "status").strip().lower() or "status"
    if what not in ROTATE_MODES:
        raise BrokerError(
            "bad_mode",
            f"режим «{mode}» неизвестен: допустимы {', '.join(ROTATE_MODES)}",
        )
    _require_enabled(v)
    if what == "status":
        return _rotate_status(v, path, actor=actor)

    name = str(secret or "").strip()
    if not name:
        raise BrokerError("bad_secret", f"режим «{what}» требует имени секрета")
    row = v._row_or_none(name)  # noqa: SLF001
    if row is None:
        _audit(v, op=f"broker_{what}", name=name, actor=actor, result="not_found",
               reason="no_such_name")
        raise BrokerError("unknown_secret", "секрет не найден")
    if not _is_owner(actor, row):
        _audit(v, op=f"broker_{what}", name=name, actor=actor, result="denied",
               reason="not_owner")
        raise BrokerError(
            "not_owner",
            f"планом и сменой распоряжается автор записи ({_owner(row) or 'не указан'}) "
            "или администратор",
        )

    if what == "plan":
        days = int(every_days or v.setting("broker_rotate_default_days")
                   or DEFAULT_ROTATE_DAYS)
        if days <= 0 or days > 3650:
            _audit(v, op="broker_plan", name=name, actor=actor, result="denied",
                   reason="bad_days")
            raise BrokerError("bad_days",
                              f"срок смены {days} сут вне допустимого: от 1 до 3650")
        with _locked(path):
            state = _load(path)
            plan = _schedule_for(state, name)
            moment = _now()
            base = _parse(str(plan.get("last_at") or "")) or moment
            plan.update({
                "every_days": days,
                "last_at": str(plan.get("last_at") or ""),
                "next_at": _iso(base + timedelta(days=days)),
                "set_by": actor.label,
                "set_at": _iso(moment),
            })
            state.setdefault("rotations", {})[name] = plan
            _save(path, state)
        _audit(v, op="broker_plan", name=name, actor=actor, result="ok",
               reason=f"{days}d; {str(reason or '').strip()}".strip("; "))
        return {"mode": "plan", "secret": name, "schedule": dict(plan)}

    # run
    generated = False
    new_value = str(value or "")
    if not new_value.strip():
        size = int(v.setting("broker_rotate_value_bytes") or DEFAULT_VALUE_BYTES)
        size = max(8, min(256, size))
        new_value = _secrets.token_urlsafe(size)
        generated = True
    meta = {key: row[key] for key in
            ("kind", "service", "label", "owner", "note", "tags", "project",
             "visibility", "agents", "expires_at")}
    try:
        fresh = v.set(
            name,
            new_value,
            actor=actor,
            kind=str(meta["kind"] or "password"),
            service=str(meta["service"] or ""),
            label=str(meta["label"] or ""),
            owner=str(meta["owner"] or ""),
            note=str(meta["note"] or ""),
            tags=vault_mod._uncsv(str(meta["tags"] or "")),  # noqa: SLF001
            project=str(meta["project"] or ""),
            visibility=str(meta["visibility"] or "all"),
            agents=vault_mod._uncsv(str(meta["agents"] or "")),  # noqa: SLF001
            expires_at=str(meta["expires_at"] or ""),
        )
    except vault_mod.VaultError as exc:
        _audit(v, op="broker_rotate", name=name, actor=actor, result="denied",
               reason=exc.code)
        raise BrokerError(exc.code, exc.message) from exc

    moment = _now()
    with _locked(path):
        state = _load(path)
        revoked = 0
        for lease in state.get("leases") or []:
            if not isinstance(lease, dict):
                continue
            if str(lease.get("secret") or "").strip().lower() != name.lower():
                continue
            if str(lease.get("state") or "") != LEASE_ACTIVE:
                continue
            lease["state"] = LEASE_REVOKED
            lease["revoked_at"] = _iso(moment)
            lease["revoked_by"] = f"смена значения ({actor.label})"
            revoked += 1
        plan = _schedule_for(state, name)
        every = int(plan.get("every_days") or 0)
        plan.update({
            "every_days": every,
            "last_at": _iso(moment),
            "last_by": actor.label,
            "next_at": (_iso(moment + timedelta(days=every)) if every else ""),
        })
        state.setdefault("rotations", {})[name] = plan
        _save(path, state)
    _audit(v, op="broker_rotate", name=name, actor=actor, result="ok",
           reason=f"version={fresh.get('version')}; отозвано аренд {revoked}; "
                  f"{str(reason or '').strip()}".strip("; "))
    return {
        "mode": "run",
        "secret": name,
        "version": int(fresh.get("version") or 0),
        "value_generated": generated,
        "revoked_leases": revoked,
        "next_at": str(plan.get("next_at") or ""),
        "schedule": dict(plan),
        "reason": str(reason or ""),
        "note": "значение в ответ не возвращается: его отдаёт погашение аренды",
    }


# ---------------------------------------------------------------------------
# Аренды наружу (для отчёта и проверок)
# ---------------------------------------------------------------------------


def leases(store: Path | None = None, *, secret: str = "", agent: str = "",
           state_filter: str = "") -> dict[str, Any]:
    """Список аренд без значений: для отчёта, панели и проверок поведения."""
    path = Path(store) if store is not None else store_path()
    state = _load(path)
    wanted_secret = str(secret or "").strip().lower()
    wanted_agent = str(agent or "").strip().lower()
    wanted_state = str(state_filter or "").strip().lower()
    items: list[dict[str, Any]] = []
    for lease in state.get("leases") or []:
        if not isinstance(lease, dict):
            continue
        if wanted_secret and str(lease.get("secret") or "").strip().lower() != wanted_secret:
            continue
        if wanted_agent and str(lease.get("agent") or "").strip().lower() != wanted_agent:
            continue
        if wanted_state and str(lease.get("state") or "").strip().lower() != wanted_state:
            continue
        items.append(_public_lease(lease))
    return {"count": len(items), "items": items}
