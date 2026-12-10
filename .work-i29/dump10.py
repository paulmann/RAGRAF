from pathlib import Path
lines = Path("tools/release/manifest.toml").read_text(encoding="utf-8").splitlines()
for i in range(168,240): print(f"{i+1}\t{lines[i]}")
