import sys
from pathlib import Path
pi = Path(sys.argv[1]).with_name("AGENTS.md.sandbox-new")
dsh = Path(sys.argv[2]).with_name("AGENTS.md.sandbox-new")
for name, path, markers in [
    ("мой", pi, ["### Operation map", "### Masking vs blocking", "### Slash commands"]),
    ("DSH", dsh, ["**Gate (mode", "**Keep this file under 64 KiB", "**Hooks silent"]),
]:
    lines = path.read_text(encoding="utf-8").splitlines()
    fence_open = False
    for i, line in enumerate(lines):
        if line.strip().startswith("```"):
            fence_open = not fence_open
        for marker in markers:
            if marker in line:
                print(f"[{name}] стр.{i+1} {'ВНУТРИ кода!' if fence_open else 'вне кода'} :: {line[:70]}")
print("\nпроверки:")
for name, path in (("мой", pi), ("DSH", dsh)):
    text = path.read_text(encoding="utf-8")
    print(f"  {name}: секрет={('NewStrongPassword' in text)}, "
          f"хранилище={text.count('MySQL root @127.0.0.1:3306')}, "
          f"размер={len(text.encode('utf-8'))}")
