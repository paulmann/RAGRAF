import sys
from compression import zstd
data = open(sys.argv[1], "rb").read()
parts, rest, frames = [], data, 0
while rest:
    d = zstd.ZstdDecompressor()
    out = d.decompress(rest)
    parts.append(out)
    frames += 1
    rest = d.unused_data
    if not rest or frames > 200000:
        break
text = b"".join(parts).decode("utf-8", "replace")
print("frames", frames, "chars", len(text), "lines", text.count("\n"))
hits = [l for l in text.split("\n") if "instruction budget" in l or "omitted" in l]
print("budget hits", len(hits))
for h in hits[:4]:
    print(" -", h[:300])
marks = [l for l in text.split("\n") if '"agentPreset"' in l]
print("preset lines", len(marks)); print(marks[0][:200] if marks else "")
