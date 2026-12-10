from pathlib import Path
p = Path(r".zwork/attachments/7b4d940b-e90a-409f-8ab2-e6fa2d372497/pasted_text_20261103T072206252Z_9029321d.txt")
raw = p.read_bytes()
lines = raw.decode("utf-8").splitlines()
line = lines[516]
print(repr(line))
print("первые байты:", raw.split(b"\n")[516][:24])
print("вхождений 'Password=':", sum(1 for l in lines if "Password=" in l))
