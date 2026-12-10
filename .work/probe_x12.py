# -*- coding: utf-8 -*-
"""Проба X12: шаги выпуска подставлены, живое дерево не трогаем."""
import json
import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools" / "release"))
sys.path.insert(0, str(REPO / "src"))

import build_release as builder  # noqa: E402
import gate_release as gate  # noqa: E402
import release as rel  # noqa: E402

live = pathlib.Path(r"C:\AutoClaw\RAGRAF")
sandbox = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x12-"))
out = sandbox / "out"
out.mkdir()

calls = []


def fake_build(out_dir, source, manifest):
    calls.append("build")
    return 0, "собрано"


def fake_gate(source, previous, allowed, reason, manifest):
    calls.append("gate")
    return 0, "OK: сводка: ломающих 0, совместимых 0, всего изменённых 0 — совместимо"


def fake_approve(source, *, by, note):
    calls.append("approve")
    return 0, f"подтверждено объектов: 76; пометка {note}"


# Документ поставки — на копии, чтобы отчёт было что читать.
document = builder.pins_document(live)
(out / builder.PINS_ARTIFACT).write_text(
    json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

print("без имени:", rel.run_release(out=out, source=live, approved_by=" ",
                                    build=fake_build, gate=fake_gate, approve=fake_approve))
print("разрешение без причины:", rel.run_release(
    out=out, source=live, approved_by="Михаил", allowed=("alpha",),
    build=fake_build, gate=fake_gate, approve=fake_approve))
calls.clear()
code, text = rel.run_release(out=out, source=live, approved_by="Михаил", note="проверка",
                             build=fake_build, gate=fake_gate, approve=fake_approve)
print("код:", code, "| порядок:", calls)
print(text)


def failing_gate(source, previous, allowed, reason, manifest):
    calls.append("gate")
    return 1, "FAIL: README.md:409: документ называет 56 корпусов"


calls.clear()
print("ворота отказали:", rel.run_release(out=out, source=live, approved_by="Михаил",
                                          build=fake_build, gate=failing_gate,
                                          approve=fake_approve)[0], "| порядок:", calls)
print("возраст пина живой:", gate.age_text(rel.builder_age(live)))
