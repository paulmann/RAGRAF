import sys, io
try:
    from compression import zstd
except Exception as exc:
    print("NO_ZSTD", exc); raise SystemExit(1)
data = open(sys.argv[1], "rb").read()
d = zstd.ZstdDecompressor()
try:
    text = d.decompress(data, allow_extra_data=True).decode("utf-8", "replace")
except TypeError:
    text = d.decompress(data).decode("utf-8", "replace")
print("chars", len(text), "lines", text.count("\n"))
hits = [l for l in text.split("\n") if "instruction budget" in l or "omitted" in l]
print("budget hits", len(hits))
for h in hits[:5]:
    print(" -", h[:400])
