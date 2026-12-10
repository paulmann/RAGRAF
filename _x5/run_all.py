import subprocess, sys, time, pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
items = [
    "tests/test_preflight.py",
    "tests/test_quality_cases.py",
    "tests/test_quality_loop.py",
    "tests/test_documented_numbers.py",
    "tests/test_editions.py",
    "tests/test_offline_attest.py",
    "tests/test_provenance.py",
    "tests/test_contracts.py",
    "tests/test_contracts_anchors.py",
    "tests/test_mcp.py",
    "tests/test_capability_consistency.py",
    "tools/check_skill_variants.py",
    "tools/check_translations.py",
    "tools/check_doc_commands.py",
    "tools/check_tools_classes.py",
]
for rel in items:
    started = time.time()
    done = subprocess.run([sys.executable, rel], cwd=str(ROOT), capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    lines = [x for x in (done.stdout or "").strip().splitlines() if x.strip()]
    print(f"=== {rel} exit={done.returncode} sec={time.time() - started:.1f}")
    for line in lines[-2:]:
        print("   ", line[:170])
    if done.returncode != 0 and done.stderr:
        print("   STDERR", (done.stderr or "").strip().splitlines()[-3:])
