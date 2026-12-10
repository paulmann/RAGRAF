from pathlib import Path
for name, lo, hi in [("AGENTS.md",665,690),("docs/AGENTS-context.md",820,835)]:
    lines = Path(name).read_text(encoding="utf-8").splitlines()
    print("===", name)
    for i in range(lo-1, hi): print(f"{i+1}\t{lines[i]}")
