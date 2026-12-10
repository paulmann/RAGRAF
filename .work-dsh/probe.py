import json, struct, sys
from pathlib import Path
p = Path(sys.argv[1])
with p.open('rb') as fh:
    head = fh.read(16)
    pickle_size = struct.unpack('<I', head[4:8])[0]
    json_len = struct.unpack('<I', head[12:16])[0]
    raw = fh.read(json_len)
print('pickle_size', pickle_size, 'json_len', json_len, 'base', 8 + pickle_size)
h = json.loads(raw.decode('utf-8'))
first = list(h['files'])[:3]
print('root keys', first)
