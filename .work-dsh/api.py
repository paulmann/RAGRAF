import sys
from compression import zstd
print([n for n in dir(zstd.ZstdDecompressor) if not n.startswith("_")])
d = zstd.ZstdDecompressor()
print(d.__doc__)
