"""Адреса в отчёте X6 — по замеру, а не по памяти.

Каждая ссылка сверяется: по указанной строке обязан лежать названный объект.
Расхождение печатается и правится здесь же.
"""

import pathlib
import re

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
REPORT = ROOT / "docs" / "plans" / "X6-REPORT-2026-11-09.md"

# (файл, что должно быть в строке) → номер берётся замером
WANTED = [
    ("src/ragraf/pin.py", "def canonical", "canonical"),
    ("src/ragraf/pin.py", "def description", "description"),
    ("src/ragraf/pin.py", "def hashes", "hashes"),
    ("src/ragraf/pin.py", "def hash_of", "hash_of"),
    ("src/ragraf/pin.py", "def approve", "approve"),
    ("src/ragraf/pin.py", "def observe", "observe"),
    ("src/ragraf/pin.py", "def note_break", "note_break"),
    ("src/ragraf/pin.py", "def status", "status"),
    ("src/ragraf/pin.py", "EVENT_KINDS", "EVENT_KINDS"),
    ("src/ragraf/pin.py", "BREAK_REASONS", "BREAK_REASONS"),
    ("src/ragraf/pin.py", "PIN_DDL", "PIN_DDL"),
    ("src/ragraf/telemetry.py", "ALTER TABLE usage_call ADD COLUMN observed_hash", "migration"),
    ("src/ragraf/facade.py", "def _observed_hash", "_observed_hash"),
    ("src/ragraf/facade.py", "observed_hash=observed", "record"),
    ("src/ragraf/facade.py", "def op_contract_pin_status", "status"),
    ("src/ragraf/facade.py", "def op_contract_pin_approve", "approve"),
    ("src/ragraf/cli.py", '    "contract_pin_status", "contract_pin_approve",', "list"),
    ("src/ragraf/cli.py", 'if op == "contract_pin_status"', "dispatch"),
    ("src/ragraf/cli.py", 'pq.add_argument("--op-name"', "flags"),
    ("src/ragraf/cli.py", "_note_pin_break(cfg, op)", "break-call"),
    ("src/ragraf/cli.py", "def _note_pin_break", "break-fn"),
    ("src/ragraf/mcp_server.py", '"name": "ragraf_contract_pin_status"', "mcp-status"),
    ("src/ragraf/mcp_server.py", '"name": "ragraf_contract_pin_approve"', "mcp-approve"),
    ("src/ragraf/edition_baseline.json", '"name": "contract-pin"', "capability"),
    ("enterprise/inventory.toml", 'feature = "contract-pin"', "inventory"),
    ("tools/check_all.py", '"test_contract_pin.py"', "core"),
]

measured: dict[tuple[str, str], int] = {}
for rel, needle, _label in WANTED:
    lines = (ROOT / rel).read_text(encoding="utf-8").splitlines()
    hits = [index + 1 for index, text in enumerate(lines) if needle in text]
    measured[(rel, needle)] = hits[0] if len(hits) == 1 else (hits[0] if hits else 0)
    if len(hits) != 1:
        print(f"  {rel} «{needle}»: совпадений {len(hits)} → {hits[:4]}")

text = REPORT.read_text(encoding="utf-8")
replacements = [
    ("`pin.py:88`", f"`pin.py:{measured[('src/ragraf/pin.py', 'def canonical')]}`"),
    ("`pin.py:104`", f"`pin.py:{measured[('src/ragraf/pin.py', 'def description')]}`"),
    ("`pin.py:149`", f"`pin.py:{measured[('src/ragraf/pin.py', 'def hashes')]}`"),
    ("`pin.py:175`", f"`pin.py:{measured[('src/ragraf/pin.py', 'def hash_of')]}`"),
    ("`pin.py:220`", f"`pin.py:{measured[('src/ragraf/pin.py', 'def approve')]}`"),
    ("`pin.py:262`", f"`pin.py:{measured[('src/ragraf/pin.py', 'def observe')]}`"),
    ("`pin.py:305`", f"`pin.py:{measured[('src/ragraf/pin.py', 'def note_break')]}`"),
    ("`pin.py:352`", f"`pin.py:{measured[('src/ragraf/pin.py', 'def status')]}`"),
    ("`pin.py:57`", f"`pin.py:{measured[('src/ragraf/pin.py', 'EVENT_KINDS')]}`"),
    ("`pin.py:60`", f"`pin.py:{measured[('src/ragraf/pin.py', 'BREAK_REASONS')]}`"),
    ("`pin.py:63`", f"`pin.py:{measured[('src/ragraf/pin.py', 'PIN_DDL')]}`"),
    ("`src/ragraf/telemetry.py:344`",
     f"`src/ragraf/telemetry.py:{measured[('src/ragraf/telemetry.py', 'ALTER TABLE usage_call ADD COLUMN observed_hash')]}`"),
    ("`src/ragraf/facade.py:1317`",
     f"`src/ragraf/facade.py:{measured[('src/ragraf/facade.py', 'def _observed_hash')]}`"),
    ("`src/ragraf/facade.py:1331`",
     f"`src/ragraf/facade.py:{measured[('src/ragraf/facade.py', 'observed_hash=observed')]}`"),
    ("`src/ragraf/facade.py:1500`",
     f"`src/ragraf/facade.py:{measured[('src/ragraf/facade.py', 'def op_contract_pin_status')]}`"),
    ("`src/ragraf/facade.py:1543`",
     f"`src/ragraf/facade.py:{measured[('src/ragraf/facade.py', 'def op_contract_pin_approve')]}`"),
    ("`src/ragraf/cli.py:76`",
     f"`src/ragraf/cli.py:{measured[('src/ragraf/cli.py', '    \"contract_pin_status\", \"contract_pin_approve\",')]}`"),
    ("`src/ragraf/cli.py:967`",
     f"`src/ragraf/cli.py:{measured[('src/ragraf/cli.py', 'if op == \"contract_pin_status\"')]}`"),
    ("`src/ragraf/cli.py:2557`",
     f"`src/ragraf/cli.py:{measured[('src/ragraf/cli.py', 'pq.add_argument(\"--op-name\"')]}`"),
    ("`src/ragraf/cli.py:563`",
     f"`src/ragraf/cli.py:{measured[('src/ragraf/cli.py', '_note_pin_break(cfg, op)')]}`"),
    ("`src/ragraf/cli.py:597`",
     f"`src/ragraf/cli.py:{measured[('src/ragraf/cli.py', 'def _note_pin_break')]}`"),
    ("`src/ragraf/mcp_server.py:592`",
     f"`src/ragraf/mcp_server.py:{measured[('src/ragraf/mcp_server.py', '\"name\": \"ragraf_contract_pin_status\"')]}`"),
    ("`src/ragraf/mcp_server.py:612`",
     f"`src/ragraf/mcp_server.py:{measured[('src/ragraf/mcp_server.py', '\"name\": \"ragraf_contract_pin_approve\"')]}`"),
    ("`src/ragraf/edition_baseline.json:170`",
     f"`src/ragraf/edition_baseline.json:{measured[('src/ragraf/edition_baseline.json', '\"name\": \"contract-pin\"')]}`"),
    ("`enterprise/inventory.toml:174`",
     f"`enterprise/inventory.toml:{measured[('enterprise/inventory.toml', 'feature = \"contract-pin\"')]}`"),
    ("`tools/check_all.py:93`",
     f"`tools/check_all.py:{measured[('tools/check_all.py', '\"test_contract_pin.py\"')]}`"),
]
for old, new in replacements:
    if old not in text:
        print(f"!! в отчёте нет {old}")
        continue
    text = text.replace(old, new)
REPORT.write_text(text, encoding="utf-8", newline="\n")
print("отчёт: адреса обновлены по замеру")
