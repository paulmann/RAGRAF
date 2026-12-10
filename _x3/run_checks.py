import subprocess, sys, time, pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
items = [
    ("tests/test_contracts.py", []),
    ("tests/test_contracts_anchors.py", []),
    ("tests/test_editions.py", []),
    ("tests/test_capability_consistency.py", []),
    ("tests/test_documented_numbers.py", []),
    ("tools/check_line_refs.py", []),
    ("tools/check_skill_variants.py", []),
    ("tools/check_bom_crlf.py", []),
    ("tools/check_md_chunks.py", []),
]
for rel, extra in items:
    t = time.time()
    done = subprocess.run([sys.executable, rel, *extra], cwd=str(ROOT),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    tail = [line for line in (done.stdout or "").strip().splitlines() if line.strip()]
    dt = time.time() - t
    print(f"=== {rel} exit={done.returncode} sec={dt:.1f}")
    for line in tail[-4:]:
        print("   ", line[:200])
    if done.returncode != 0 and done.stderr:
        print("   STDERR", done.stderr.strip().splitlines()[-3:])
