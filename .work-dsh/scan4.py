import sys
from compression import zstd
data = open(sys.argv[1], "rb").read()
parts, rest, frames = [], data, 0
while rest:
    d = zstd.ZstdDecompressor()
    obj = d.decompressobj()
    out = obj.decompress(rest)
    parts.append(out)
    frames += 1
    rest = obj.unused_data
    if not rest or frames > 100000:
        break
text = b"".join(parts).decode("utf-8", "replace")
print("frames", frames, "chars", len(text), "lines", text.count("\n"))
hits = [l for l in text.split("\n") if "instruction budget" in l or "omitted" in l]
print("budget hits", len(hits))
for h in hits[:5]:
    print(" -", h[:400])
