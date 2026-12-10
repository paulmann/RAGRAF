from pathlib import Path
p = Path(r".zwork/attachments/7b4d940b-e90a-409f-8ab2-e6fa2d372497/pasted_text_20261103T072206252Z_9029321d.txt")
lines = p.read_bytes().decode("utf-8").splitlines()
for idx in (150, 279, 516):
    line = lines[idx]
    seg = line[:40]
    print(idx + 1, [f"{ch}(U+{ord(ch):04X})" for ch in seg if ord(ch) > 127 or ch in "=:-"])
