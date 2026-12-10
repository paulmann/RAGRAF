#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Почему лицензия pro даёт community: печатает состояние и причины."""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
sys.path.insert(0, str(ROOT / "src"))

from ragraf import edition, signing  # noqa: E402

TMP = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-probe-"))
os.environ[edition.LICENSE_ENV] = str(TMP / "absent.license")
os.environ.pop(edition.BASELINE_ENV, None)
os.environ.pop(edition.DECLARED_ENV, None)

base_path = pathlib.Path(edition.baseline_path())
data = json.loads(base_path.read_text(encoding="utf-8"))
for item in data["features"]:
    if item["name"] == "search":
        item["edition"] = "pro"
target = TMP / "pro-baseline.json"
target.write_bytes(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))

key = TMP / "key-a.txt"
signing.ensure_key(key)
pub = signing.public_key_b64(key)
payload = TMP / "pro.license"
payload.write_bytes(json.dumps({"schema": 1, "edition": "pro", "licensee": "владелец",
                                "issued_at": "2026-10-24", "expires_at": "2027-10-24"},
                               ensure_ascii=False, indent=2).encode("utf-8"))
signing.sign_file(payload, key)
print("файлы песочницы:", [p.name for p in sorted(TMP.iterdir())])

state = edition.resolve(baseline_file=target, license_file=payload, public_key=pub,
                        operations=edition.build_operations())
print("declared:", state.declared)
print("effective:", state.effective)
print("resolved:", state.resolved)
print("notes:", state.notes)
print("features:", state.features)
