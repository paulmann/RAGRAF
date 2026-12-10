"""Гейт правок: заявка на область и режимы warn/ask/deny."""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests" / "fixtures"))

from probe_corpus import counter, finish  # noqa: E402


def main() -> int:
    state, check = counter()
    from ragraf import gate

    print("=== 1. Классификация правок ===")
    for name in ("Write", "write_file", "Edit", "MultiEdit", "apply_patch"):
        call = gate.classify_call(name, {"file_path": "src/a.py"})
        check(call["kind"] == "edit", f"{name} — правка", str(call))
    check(gate.classify_call("read", {"file_path": "src/a.py"})["kind"] == "read",
          "read остаётся чтением")

    print("\n=== 2. Решения по заявкам ===")
    allow = gate.decide({"kind": "edit", "claim_conflicts": [], "claim_mode": "warn"})
    check(allow.verdict == "allow" and allow.rule == "claim_ok",
          "без конфликта — allow", f"{allow.verdict}/{allow.rule}")

    hint = gate.decide({
        "kind": "edit",
        "claim_conflicts": [{"claim_id": "x", "agent": "AutoClaw"}],
        "claim_mode": "warn",
    })
    check(hint.verdict == "allow" and hint.rule == "claim_conflict_hint",
          "warn — allow с подсказкой", f"{hint.verdict}/{hint.rule}")

    ask = gate.decide({
        "kind": "edit",
        "claim_conflicts": [{"claim_id": "x", "agent": "AutoClaw"}],
        "claim_mode": "ask",
    })
    check(ask.verdict == "ask" and ask.rule == "claim_conflict",
          "ask — подтверждение", f"{ask.verdict}/{ask.rule}")

    deny = gate.decide({
        "kind": "edit",
        "claim_conflicts": [{"claim_id": "x", "agent": "AutoClaw"}],
        "claim_mode": "deny",
    })
    check(deny.verdict == "deny" and deny.rule == "claim_conflict",
          "deny — отказ", f"{deny.verdict}/{deny.rule}")

    other = gate.decide({"kind": "other", "mode": "deny"})
    check(other.verdict == "allow", "прочие вызовы не блокируются")
    return finish(state)


if __name__ == "__main__":
    raise SystemExit(main())
