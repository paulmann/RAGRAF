import subprocess, sys, time, pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
items = [
    "tests/test_quality_loop.py",
    "tests/test_offline_attest.py",
    "tests/test_mcp.py",
    "tests/test_provenance.py",
    "tools/check_skill_variants.py",
    "tools/check_bom_crlf.py",
    "tools/surface_gen.py",
]
for rel in items:
    t = time.time()
    args = [sys.executable, rel]
    if rel.endswith("surface_gen.py"):
        args.append("--check")
    done = subprocess.run(args, cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    print(f"=== {rel} exit={done.returncode} sec={time.time() - t:.1f}")
    lines = [x for x in (done.stdout or "").strip().splitlines() if x.strip()]
    for line in lines[-3:]:
        print("   ", line[:180])
    if done.returncode != 0:
        print("   STDERR", (done.stderr or "").strip().splitlines()[-5:])
