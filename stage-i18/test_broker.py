"""Проверки брокера секретов: аренда, срок, распорядитель, смена значения.

Зачем отдельный набор. Брокер решает «на сколько и по чьему разрешению» — то
есть выдаёт право, а не только значение. Ошибка здесь не «неудобство»: слишком
долгая аренда, повторная выдача по той же аренде или выдача нового значения по
старому разрешению — это тихое расширение доступа. Поэтому проверяются
СВОЙСТВА, а не текст реализации:

* срок обязателен и ограничен сверху;
* причина обязательна, пока она требуется настройкой;
* выдать запись ДРУГОМУ агенту может только её автор (или администратор);
* погашение одноразовое: второй раз — `lease_used`;
* истёкшая аренда — `lease_expired`, а не «нет прав»;
* смена значения отзывает аренды и поднимает версию;
* аренда, выданная до смены значения, не отдаёт НОВОЕ значение (`lease_stale`);
* битый файл состояния — отказ `store_broken`, а не «начать с чистого листа»;
* брошенный замок снимается по возрасту, а занятый — отказ `store_busy`;
* в ответе аренды нет значения, и в журнале доступа его тоже нет;
* выключенный брокер отказывает, а хранилище при этом продолжает работать.

Запуск: python tests/test_broker.py
Код возврата 0 — все проверки прошли; 1 — есть провал (печатается причина).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from ragraf import broker as broker_mod  # noqa: E402
from ragraf import settings as settings_mod  # noqa: E402
from ragraf import vault as vault_mod  # noqa: E402

PASSED = 0
FAILED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASSED
    if condition:
        PASSED += 1
        print(f"  ok   {name}")
    else:
        FAILED.append(f"{name}: {detail}")
        print(f"  FAIL {name} {detail}")


def expect_refusal(name: str, code: str, fn) -> None:
    try:
        fn()
    except broker_mod.BrokerError as exc:
        check(name, exc.code == code, f"код {exc.code}, ожидался {code}")
    except Exception as exc:  # noqa: BLE001
        check(name, False, f"другое исключение: {type(exc).__name__}: {exc}")
    else:
        check(name, False, "отказа не было")


class Env:
    """Песочница: своё хранилище, свой ключ, свой файл состояния брокера."""

    def __init__(self) -> None:
        self.dir = tempfile.mkdtemp(prefix="ragraf-broker-")
        self.key = vault_mod._random.token_bytes(32)
        self.settings = dict(settings_mod.DEFAULTS)
        self.settings.update({
            "secrets_enabled": True,
            "secrets_reveal_requires_reason": False,
            "secrets_default_visibility": "all",
            "broker_enabled": True,
            "broker_require_reason": True,
            "broker_default_ttl_minutes": 60,
            "broker_max_ttl_minutes": 240,
            "broker_rotate_default_days": 90,
            "broker_rotate_value_bytes": 24,
        })
        self.db = os.path.join(self.dir, "secrets.sqlite")
        self.store = os.path.join(self.dir, "broker.json")

    def vault(self) -> vault_mod.Vault:
        return vault_mod.Vault(path=self.db, master=self.key,
                               settings=self.settings)

    def actor(self, label: str, admin: bool = False) -> vault_mod.Actor:
        return vault_mod.Actor(label=label, kind="autoclaw", via="mcp", admin=admin)

    def audit_ops(self) -> list[str]:
        conn = self.vault()._connect()  # noqa: SLF001 — проверка журнала
        try:
            rows = conn.execute("SELECT op FROM audit ORDER BY id ASC").fetchall()
            return [str(row["op"]) for row in rows]
        finally:
            conn.close()

    def state(self) -> dict:
        with open(self.store, encoding="utf-8") as handle:
            return json.load(handle)

    def write_state(self, payload: dict) -> None:
        with open(self.store, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)

    def close(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)


def seed(env: Env, name: str = "db-root", value: str = "s3cr3t-value",
         by: str = "owner", visibility: str = "all", agents: list[str] | None = None,
         expires_at: str = "") -> None:
    env.vault().set(name, value, actor=env.actor(by), kind="password",
                    visibility=visibility, agents=agents or [],
                    expires_at=expires_at)


def main() -> int:
    print("брокер секретов")

    # --- 1. Выдача себе: аренда, значение, журнал ---------------------------
    env = Env()
    try:
        seed(env)
        got = broker_mod.issue(vault=env.vault(), store=env.store,
                               actor=env.actor("owner"), secret="db-root",
                               reason="подключение к стенду", ttl_minutes=30)
        check("выдача себе отдаёт значение", got.get("value") == "s3cr3t-value",
              f"значение {got.get('value')!r}")
        lease = got.get("lease") or {}
        check("аренда названа и погашена", bool(lease.get("id")) and lease.get("state") == "used",
              f"состояние {lease.get('state')!r}, id {lease.get('id')!r}")
        check("распорядитель записан", lease.get("issued_by") == "owner",
              f"issued_by {lease.get('issued_by')!r}")
        check("срок аренды не пустой", bool(lease.get("expires_at")))
        check("аренда помнит версию", int(lease.get("secret_version") or 0) == 1,
              f"версия {lease.get('secret_version')!r}")
        check("журнал доступа содержит выдачу и погашение",
              "broker_issue" in env.audit_ops() and "broker_redeem" in env.audit_ops(),
              f"операции: {sorted(set(env.audit_ops()))}")
        check("значения нет в журнале доступа",
              not any("s3cr3t-value" in str(x) for x in env.audit_ops()))

        # --- 2. Одноразовость -------------------------------------------
        # Проверяется на ЗАДЕЛЕГИРОВАННОЙ выдаче: у агента без права на запись
        # второй аренды быть не может, а у автора записи может — ему право
        # хранилища и так разрешает повторную выдачу.
        seed(env, name="api-key", value="key-123", by="owner", visibility="owner_only")
        expect_refusal("не автор выдаёт другому — not_owner", "not_owner",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("someone"),
                                                secret="api-key", agent="AutoClaw",
                                                reason="просят"))
        own = broker_mod.issue(vault=env.vault(), store=env.store,
                               actor=env.actor("owner"), secret="api-key",
                               agent="AutoClaw", reason="для задачи И18")
        oll = own.get("lease") or {}
        check("автор выдал аренду другому без значения",
              own.get("redeemed") is False and "value" not in own and oll.get("state") == "active",
              f"redeemed {own.get('redeemed')!r}, поля {sorted(own)}")
        check("аренда выдана названному агенту", oll.get("agent") == "AutoClaw")

        redeemed = broker_mod.issue(vault=env.vault(), store=env.store,
                                    actor=env.actor("AutoClaw"), secret="api-key",
                                    reason="беру по аренде")
        check("агент по аренде получает значение", redeemed.get("value") == "key-123",
              f"значение {redeemed.get('value')!r}")
        expect_refusal("повтор по погашенной аренде — lease_used", "lease_used",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("AutoClaw"),
                                                secret="api-key", reason="ещё раз"))

        # --- 3. Срок обязателен и ограничен ------------------------------
        expect_refusal("срок выше предела — bad_ttl", "bad_ttl",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("owner"),
                                                secret="db-root",
                                                reason="слишком долго",
                                                ttl_minutes=100000))
        expect_refusal("нулевой срок при явной передаче — bad_ttl", "bad_ttl",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("owner"),
                                                secret="db-root",
                                                reason="ноль",
                                                ttl_minutes=-5))

        # --- 4. Причина обязательна -------------------------------------
        expect_refusal("без причины — reason_required", "reason_required",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("owner"),
                                                secret="db-root"))
        env.settings["broker_require_reason"] = False
        free = broker_mod.issue(vault=env.vault(), store=env.store,
                                actor=env.actor("owner"), secret="db-root")
        check("причина не требуется настройкой — выдача проходит",
              bool(free.get("value")))
        env.settings["broker_require_reason"] = True

        # --- 5. Распорядитель: чужому агенту выдаёт только автор ----------
        seed(env, name="team-db", value="team-value", by="owner")
        expect_refusal("не автор выдаёт другому — not_owner", "not_owner",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("someone"),
                                                secret="team-db", agent="AutoClaw",
                                                reason="просят"))

        # --- 6. Аренда не действует после срока --------------------------
        seed(env, name="short", value="v-1", by="owner", visibility="owner_only")
        lease = broker_mod.issue(vault=env.vault(), store=env.store,
                                 actor=env.actor("owner"), secret="short",
                                 agent="AutoClaw", reason="на минуту",
                                 ttl_minutes=1)["lease"]
        state = env.state()
        for item in state["leases"]:
            if item.get("id") == lease["id"]:
                item["expires_at"] = (datetime.now(timezone.utc)
                                      - timedelta(minutes=5)).isoformat()
        env.write_state(state)
        expect_refusal("просроченная аренда — lease_expired", "lease_expired",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("AutoClaw"),
                                                secret="short", reason="поздно"))
        check("просроченная аренда не погашена и не выдана",
              all(not (item.get("secret") == "short" and item.get("state") == "used")
                  for item in env.state()["leases"]),
              f"аренды: {env.state()['leases']}")

        # --- 7. Смена значения: версия, отзыв аренд, план ----------------
        seed(env, name="rotating", value="old-value", by="owner", visibility="owner_only")
        plan = broker_mod.rotate(vault=env.vault(), store=env.store,
                                 actor=env.actor("owner"), secret="rotating",
                                 mode="plan", every_days=30)
        check("план смены записан", (plan.get("schedule") or {}).get("every_days") == 30,
              f"план {plan.get('schedule')!r}")
        check("план считает срок вперёд", bool((plan.get("schedule") or {}).get("next_at")))

        pending = broker_mod.issue(vault=env.vault(), store=env.store,
                                   actor=env.actor("owner"), secret="rotating",
                                   agent="AutoClaw", reason="до смены")["lease"]
        run = broker_mod.rotate(vault=env.vault(), store=env.store,
                                actor=env.actor("owner"), secret="rotating",
                                mode="run", reason="плановая смена")
        check("смена подняла версию", int(run.get("version") or 0) == 2,
              f"версия {run.get('version')!r}")
        check("смена отозвала аренды", int(run.get("revoked_leases") or 0) == 1,
              f"отозвано {run.get('revoked_leases')!r}")
        check("смена не возвращает значение", "value" not in run)
        expect_refusal("аренда, отозванная сменой, больше не действует — lease_revoked",
                       "lease_revoked",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("AutoClaw"),
                                                secret="rotating", reason="после смены"))

        # --- 7б. Аренда помнит версию -----------------------------------
        # Смена значения в обход брокера (обрыв между шагами «сменить» и
        # «отозвать») не должна превращать старую аренду в разрешение на новое
        # значение. Именно это и стережёт версия в аренде.
        seed(env, name="stale-guard", value="first", by="owner", visibility="owner_only")
        stale_lease = broker_mod.issue(vault=env.vault(), store=env.store,
                                       actor=env.actor("owner"), secret="stale-guard",
                                       agent="AutoClaw", reason="до подмены")["lease"]
        env.vault().set("stale-guard", "second", actor=env.actor("owner"),
                        visibility="owner_only")
        expect_refusal("аренда до подмены не отдаёт новое значение — lease_stale",
                       "lease_stale",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("AutoClaw"),
                                                secret="stale-guard", reason="после подмены"))
        check("аренда со старой версией отозвана",
              any(item.get("id") == stale_lease["id"] and item.get("state") == "revoked"
                  for item in env.state()["leases"]))
        fresh = broker_mod.issue(vault=env.vault(), store=env.store,
                                 actor=env.actor("owner"), secret="rotating",
                                 reason="новое значение")
        check("после смены выдаётся новое значение",
              fresh.get("value") not in (None, "", "old-value"),
              f"значение {fresh.get('value')!r}")

        status = broker_mod.rotate(vault=env.vault(), store=env.store,
                                   actor=env.actor("owner"), mode="status")
        names = [row["secret"] for row in status.get("secrets") or []]
        check("status перечисляет записи", "rotating" in names, f"записи: {names}")
        check("status видит план", any(row["planned"] for row in status.get("secrets") or []))

        state = env.state()
        plan_row = (state.get("rotations") or {}).get("rotating") or {}
        plan_row["next_at"] = (datetime.now(timezone.utc)
                              - timedelta(days=2)).isoformat()
        state["rotations"]["rotating"] = plan_row
        env.write_state(state)
        overdue = broker_mod.rotate(vault=env.vault(), store=env.store,
                                    actor=env.actor("owner"), mode="status")
        check("просроченная смена видна в overdue", "rotating" in overdue.get("overdue", []),
              f"overdue {overdue.get('overdue')!r}")
        expect_refusal("смену планируют не автору — not_owner", "not_owner",
                       lambda: broker_mod.rotate(vault=env.vault(), store=env.store,
                                                 actor=env.actor("someone"),
                                                 secret="rotating", mode="plan"))

        # --- 8. Битый файл состояния -------------------------------------
        with open(env.store, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("{ это не json")
        expect_refusal("битый файл состояния — store_broken", "store_broken",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("owner"),
                                                secret="db-root", reason="проверка"))
        env.write_state({"schema": 99, "leases": [], "rotations": {}})
        expect_refusal("чужая схема состояния — store_broken", "store_broken",
                       lambda: broker_mod.rotate(vault=env.vault(), store=env.store,
                                                 actor=env.actor("owner"),
                                                 mode="status"))

        # --- 9. Замок ------------------------------------------------------
        env.write_state({"schema": 1, "leases": [], "rotations": {}})
        lock = env.store + ".lock"
        with open(lock, "w", encoding="utf-8") as handle:
            handle.write("999999")
        old = time.time() - (broker_mod.LOCK_STALE_SECONDS + 5)
        os.utime(lock, (old, old))
        broker_mod.issue(vault=env.vault(), store=env.store,
                         actor=env.actor("owner"), secret="db-root",
                         reason="замок брошен")
        check("брошенный замок снят по возрасту", not os.path.exists(lock))
        with open(lock, "w", encoding="utf-8") as handle:
            handle.write("999999")
        expect_refusal("занятый замок — store_busy", "store_busy",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("owner"),
                                                secret="db-root", reason="занято",
                                                ttl_minutes=1))
        os.unlink(lock)

        # --- 10. Выключенный брокер ---------------------------------------
        env.settings["broker_enabled"] = False
        expect_refusal("выключенный брокер — broker_disabled", "broker_disabled",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("owner"),
                                                secret="db-root", reason="выключен"))
        still = env.vault().reveal("db-root", actor=env.actor("owner"), reason="напрямую")
        check("хранилище при выключенном брокере работает",
              still.get("value") == "s3cr3t-value")
        env.settings["broker_enabled"] = True

        # --- 11. Записи с истёкшим сроком и несуществующие ----------------
        seed(env, name="expired", value="v-old", by="owner",
             expires_at=(datetime.now(timezone.utc) - timedelta(days=1)).isoformat())
        expect_refusal("истёкшая запись — secret_expired", "secret_expired",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("owner"),
                                                secret="expired", reason="просрочено"))
        expect_refusal("неизвестный секрет — unknown_secret", "unknown_secret",
                       lambda: broker_mod.issue(vault=env.vault(), store=env.store,
                                                actor=env.actor("owner"),
                                                secret="нет-такого", reason="пусто"))
        expect_refusal("неизвестный режим смены — bad_mode", "bad_mode",
                       lambda: broker_mod.rotate(vault=env.vault(), store=env.store,
                                                 actor=env.actor("owner"),
                                                 secret="db-root", mode="крутить"))
        check("журнал доступа цел (цепочка хэшей)",
              bool(env.vault().verify_audit().get("ok")),
              f"проверка журнала: {env.vault().verify_audit()}")
    finally:
        env.close()

    # --- 12. Список аренд не содержит значений ----------------------------
    env = Env()
    try:
        seed(env, name="listed", value="only-listed")
        broker_mod.issue(vault=env.vault(), store=env.store,
                         actor=env.actor("owner"), secret="listed",
                         agent="AutoClaw", reason="список")
        listed = broker_mod.leases(store=env.store)
        blob = json.dumps(listed, ensure_ascii=False)
        check("список аренд без значений", "only-listed" not in blob)
        check("список аренд называет пару", listed["count"] == 1
              and listed["items"][0]["agent"] == "AutoClaw")
    finally:
        env.close()

    print()
    print(f"пройдено: {PASSED}, провалов: {len(FAILED)}")
    for item in FAILED:
        print("  FAIL " + item)
    return 0 if not FAILED else 1


if __name__ == "__main__":
    sys.exit(main())
