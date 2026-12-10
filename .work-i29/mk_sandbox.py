import shutil, json
from pathlib import Path
live = Path(r"C:\AutoClaw\RAGRAF")
base = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i29\sandbox")
if base.exists(): shutil.rmtree(base)
(base/"community").mkdir(parents=True)
(base/"docs"/"03_implementation").mkdir(parents=True)
shutil.copy2(live/"README.md", base/"README.md")
for lang in ("ru","de","es","hi","zh"):
    shutil.copy2(live/f"community/README.{lang}.md", base/"community"/f"README.{lang}.md")
for name in ("addresses.json","translations.json"):
    shutil.copy2(live/"docs/03_implementation"/name, base/"docs/03_implementation"/name)
print("песочница собрана:", sum(1 for _ in base.rglob("*") if _.is_file()), "файлов")
