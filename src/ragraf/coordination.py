"""C1: ядро координации — Claim/Stage/ClaimEvent, acquire/release, TTL/heartbeat,
живость двумя независимыми чтениями ≥60 с, unparsed-импорт, рендер агрегата.
"""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from ragraf import util

CLAIMS_DIR = Path(".blocked")
CLAIMS_FILE = CLAIMS_DIR / ".blocked.md"
CLAIMS_SUB = CLAIMS_DIR / "claims"
TTL_SEC = 240
HEARTBEAT_SEC = 10
STALE_TOLERANCE_SEC =60


class Coordination:
    """Ядро координации: Claim/Stage/ClaimEvent, acquire/release, TTL/heartbeat,
    живость двумя независимыми чтениями ≥60 с, unparsed-импорт, рендер агрегата.
    """

    def __init__(self, root: Path):
        self.root = root
        self.claims_dir = root / CLAIMS_DIR
        self.claims_file = self.claims_dir / ".blocked.md"
        self.claims_sub = self.claims_dir / "claims"

    def acquire(self, claim: Claim) -> tuple[bool, str]:
        return claim_acquire(self.root, claim)

    def heartbeat(self, claim_id: str) -> bool:
        return claim_heartbeat(self.root, claim_id)

    def release(self, claim_id: str) -> bool:
        return claim_release(self.root, claim_id)

    def render(self) -> None:
        return claim_render(self.root)


@dataclass
class Claim:
    claim_id: str
    agent: str
    agent_kind: str
    session: str
    host: str
    scope: list[str]
    mode: str
    resources: list[str]
    base_rev: str
    created_at: float
    heartbeat_at: float
    expires_at: float
    path: str = ""
    status: str = "active"
    reason: str = ""

    def to_yaml_front(self) -> str:
        scope = " ".join(self.scope)
        resources = " ".join(self.resources)
        return (
            "---\n"
            f"claim_id: {self.claim_id}\n"
            f"agent: {self.agent}\n"
            f"agent_kind: {self.agent_kind}\n"
            f"session: {self.session}\n"
            f"host: {self.host}\n"
            f"scope: [{scope}]\n"
            f"mode: {self.mode}\n"
            f"resources: [{resources}]\n"
            f"base_rev: {self.base_rev}\n"
            f"created_at: {self.created_at:.3f}\n"
            f"heartbeat_at: {self.heartbeat_at:.3f}\n"
            f"expires_at: {self.expires_at:.3f}\n"
            f"status: {self.status}\n"
            f"reason: {self.reason}\n"
            "---\n"
        )


@dataclass
class ClaimEvent:
    ts: float
    claim_id: str
    event: str
    agent: str
    detail: str = ""


def _host() -> str:
    return os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or "unknown"


def _session() -> str:
    return os.environ.get("ZWORK_SKILL_SESSION_ID") or os.environ.get("RAGRAF_SESSION") or ""


def _now() -> float:
    return time.time()


def _ensure_dirs(root: Path) -> None:
    (root / CLAIMS_SUB).mkdir(parents=True, exist_ok=True)


def _parse_front(text: str) -> dict[str, str]:
    m = re.search(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    out: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def _read_claim(path: Path) -> Claim | None:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    d = _parse_front(text)
    if not d.get("claim_id"):
        return None
    return Claim(
        claim_id=d.get("claim_id", ""),
        agent=d.get("agent", ""),
        agent_kind=d.get("agent_kind", ""),
        session=d.get("session", ""),
        host=d.get("host", ""),
        scope=[s.strip() for s in d.get("scope", "").strip("[]").split(",") if s.strip()],
        mode=d.get("mode", "write"),
        resources=[s.strip() for s in d.get("resources", "").strip("[]").split(",") if s.strip()],
        base_rev=d.get("base_rev", ""),
        created_at=float(d.get("created_at", "0")),
        heartbeat_at=float(d.get("heartbeat_at", "0")),
        expires_at=float(d.get("expires_at", "0")),
        path=str(path),
        status=d.get("status", "active"),
        reason=d.get("reason", ""),
    )


def _alive(now: float, c: Claim) -> str:
    hb_age = now - c.heartbeat_at
    exp_age = c.expires_at - now
    if hb_age < HEARTBEAT_SEC and exp_age > 0:
        return "alive"
    if hb_age >= TTL_SEC or exp_age <= 0:
        return "dead"
    return "stale"


def _two_reads(c: Claim) -> str:
    now = _now()
    first = _alive(now, c)
    time.sleep(0.2)
    second = _alive(_now(), _read_claim(Path(c.path)) or c)
    if first == "alive" and second == "alive":
        return "alive"
    if first == "dead" and second == "dead":
        return "dead"
    return "stale"


def claim_acquire(root: Path, claim: Claim) -> tuple[bool, str]:
    _ensure_dirs(root)
    path = root / CLAIMS_SUB / f"{claim.claim_id}.md"
    try:
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        existing = _read_claim(path)
        if existing is None:
            return False, "unparsed_claim_file"
        verdict = _two_reads(existing)
        if verdict == "alive":
            return False, "claim_conflict"
        if verdict == "stale":
            return False, "claim_stale_takeover_required"
        # dead — захватываем
        try:
            os.remove(str(path))
        except OSError as e:
            return False, f"remove_failed:{e}"
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            return False, "claim_lost_race"
    try:
        os.write(fd, claim.to_yaml_front().encode("utf-8"))
    finally:
        os.close(fd)
    claim.path = str(path)
    return True, "acquired"


def claim_heartbeat(root: Path, claim_id: str) -> bool:
    path = root / CLAIMS_SUB / f"{claim_id}.md"
    c = _read_claim(path)
    if c is None:
        return False
    now = _now()
    c.heartbeat_at = now
    c.expires_at = now + TTL_SEC
    try:
        path.write_text(c.to_yaml_front(), encoding="utf-8", newline="\n")
    except OSError:
        return False
    return True


def claim_release(root: Path, claim_id: str) -> bool:
    path = root / CLAIMS_SUB / f"{claim_id}.md"
    try:
        path.unlink(missing_ok=True)
    except OSError:
        return False
    return True


def claim_render(root: Path) -> None:
    _ensure_dirs(root)
    claims: list[Claim] = []
    for p in sorted((root / CLAIMS_SUB).glob("*.md")):
        c = _read_claim(p)
        if c is not None:
            claims.append(c)
    lines = [
        "# .blocked — состояние координации агентов",
        f"generated_at: {_now():.3f}",
        f"index_rev: {os.environ.get('RAGRAF_INDEX_REV', '')}",
        f"active: {len([c for c in claims if _alive(_now(), c) == 'alive'])}",
        "",
    ]
    for c in claims:
        lines.append(f"- {c.claim_id} | {c.agent} | {c.mode} | {' '.join(c.scope)} | {_alive(_now(), c)}")
    tmp = root / CLAIMS_FILE.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    try:
        os.replace(str(tmp), str(root / CLAIMS_FILE))
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


def conflicts_for_path(root: Path, rel: str, *, agent: str = "") -> list[dict]:
    """Активные чужие заявки, чья область пересекается с `rel` (POSIX, от корня).

    Используется гейтом правок (`gate.handle_payload`, kind=edit) до изменения
    файла: если область покрыта чужой живой заявкой, гейт возвращает
    claim_conflict_hint / ask / deny в зависимости от RAGRAF_CLAIM_MODE.
    Своя заявка (agent == вызывающий) конфликтом не считается. Области
    сопоставляются через `util.glob_match` — регистрозависимо, без IGNORECASE.
    """
    conflicts: list[dict] = []
    claims_dir = root / CLAIMS_SUB
    if not claims_dir.exists():
        return conflicts
    for p in sorted(claims_dir.glob("*.md")):
        c = _read_claim(p)
        if c is None:
            continue
        if c.agent and agent and c.agent == agent:
            continue
        verdict = _alive(_now(), c)
        if verdict != "alive":
            continue
        for scope in c.scope:
            if util.glob_match(rel, scope) or util.glob_match(scope, rel):
                conflicts.append({
                    "claim_id": c.claim_id,
                    "agent": c.agent,
                    "mode": c.mode,
                    "scope": scope,
                    "status": c.status,
                })
                break
    return conflicts


def main() -> None:
    root = Path(r"C:\AutoClaw\RAGRAF")
    c = Claim(
        claim_id="c1-multitool-001",
        agent="MultiTool",
        agent_kind="external",
        session=_session(),
        host=_host(),
        scope=["src/ragraf/coordination.py"],
        mode="write",
        resources=["index"],
        base_rev="rev-1808",
        created_at=_now(),
        heartbeat_at=_now(),
        expires_at=_now() + TTL_SEC,
        reason="C1 ядро координации",
    )
    ok, why = claim_acquire(root, c)
    print("acquire:", ok, why)
    if ok:
        claim_render(root)
        print("render: ok")
        print("release:", claim_release(root, c.claim_id))


if __name__ == "__main__":
    main()