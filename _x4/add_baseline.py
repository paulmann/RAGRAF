import json
import pathlib
import re

p = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\_x4\src\ragraf\edition_baseline.json")
text = p.read_text(encoding="utf-8")
data = json.loads(text)
feature = next(f for f in data["features"] if f["name"] == "quality-loop")
assert "quality_pair" not in feature["operations"]

pattern = re.compile(
    r'("name": "quality-loop",(?:.|\n)*?"operations": \[\n(?:        "[a-z_]+",?\n)*      \])')
match = pattern.search(text)
assert match, "блок quality-loop не найден"
block = match.group(1)
new_block = block.replace(
    '        "quality_prune"\n',
    '        "quality_prune",\n        "quality_pair"\n')
assert new_block != block
text = text[:match.start(1)] + new_block + text[match.end(1):]
p.write_text(text, encoding="utf-8", newline="\n")
data2 = json.loads(p.read_text(encoding="utf-8"))
ops = next(f for f in data2["features"] if f["name"] == "quality-loop")["operations"]
print("operations:", ops)
