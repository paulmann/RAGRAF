# -*- coding: utf-8 -*-
"""Правка брокера по итогам первого прогона проверок (этап И18).

Измеренный дефект: агент, у которого нет права на запись, после погашения аренды
получал общий отказ `no_access` вместо «аренда уже погашена». Причина одна на
три разных состояния (погашена, просрочена, отозвана), и по ней нельзя решить,
что делать дальше: просить новую аренду или ждать смены значения. Здесь причина
различается, а порядок прав не меняется: сначала право хранилища, и только если
его нет — история аренд как объяснение отказа.
"""
from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(r"C:\AutoClaw\RAGRAF") / "src" / "ragraf" / "broker.py"

HELPER_ANCHOR = '''def _owner(row: Any) -> str:
'''

HELPER_ADD = '''def _last_lease(state: dict[str, Any], secret: str, agent: str) -> dict[str, Any] | None:
    """Последняя аренда этой пары независимо от состояния.

    Нужна для причины отказа: «аренда уже погашена» и «срока больше нет» — разные
    ответы, и агент по ним делает разное. Право при этом решает хранилище:
    история аренд служит объяснением, а не источником разрешения.
    """
    wanted_secret = secret.strip().lower()
    wanted_agent = agent.strip().lower()
    best: dict[str, Any] | None = None
    best_moment: datetime | None = None
    for lease in state.get("leases") or []:
        if not isinstance(lease, dict):
            continue
        if str(lease.get("secret") or "").strip().lower() != wanted_secret:
            continue
        if str(lease.get("agent") or "").strip().lower() != wanted_agent:
            continue
        moment = _parse(str(lease.get("issued_at") or ""))
        if best is None or (moment is not None and (best_moment is None or moment >= best_moment)):
            best = lease
            best_moment = moment
    return best


def _owner(row: Any) -> str:
'''

NO_ACCESS_OLD = '''        if target.lower() == actor.label.lower() and not allowed:
            _audit(v, op="broker_issue", name=name, actor=actor, result="denied",
                   reason=why)
            raise BrokerError(
                "no_access",
                "запись существует и вам не разрешена: попросите аренду у её автора",
            )
'''

NO_ACCESS_NEW = '''        if target.lower() == actor.label.lower() and not allowed:
            # Права нет. Прежде чем отвечать «не разрешена», проверяется история
            # аренд этой пары: у трёх состояний («погашена», «просрочена»,
            # «отозвана») разные следующие шаги, и общий отказ их скрывал.
            previous = _last_lease(state, name, target)
            if previous is not None:
                history = str(previous.get("state") or "")
                expires = _parse(str(previous.get("expires_at") or ""))
                expired = expires is not None and expires <= _now()
                revoked_by = str(previous.get("revoked_by") or "")
                if history == LEASE_USED:
                    _audit(v, op="broker_issue", name=name, actor=actor,
                           result="denied", reason="lease_used")
                    raise BrokerError(
                        "lease_used",
                        f"аренда {previous.get('id')} уже погашена: выдача "
                        "одноразовая — попросите у автора записи новую",
                    )
                if history == LEASE_REVOKED or expired:
                    code = ("lease_expired"
                            if expired or revoked_by == "срок" else "lease_revoked")
                    _audit(v, op="broker_issue", name=name, actor=actor,
                           result="denied", reason=code)
                    why_text = (f"срок аренды истёк ({previous.get('expires_at')})"
                                if code == "lease_expired"
                                else f"аренда отозвана: {revoked_by or 'без причины'}")
                    raise BrokerError(code, f"{why_text}; прежняя аренда не действует")
            _audit(v, op="broker_issue", name=name, actor=actor, result="denied",
                   reason=why)
            raise BrokerError(
                "no_access",
                "запись существует и вам не разрешена: попросите аренду у её автора",
            )
'''


def main() -> int:
    text = TARGET.read_text(encoding="utf-8", newline="")
    if "_last_lease" in text:
        print("правка уже есть")
        return 0
    for old, new, label in ((HELPER_ANCHOR, HELPER_ADD, "helper _last_lease"),
                            (NO_ACCESS_OLD, NO_ACCESS_NEW, "причина отказа вместо no_access")):
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"ОШИБКА: {label}: фрагмент встречается {count} раз")
        text = text.replace(old, new, 1)
        print(f"правка: {label}")
    TARGET.write_text(text, encoding="utf-8", newline="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
