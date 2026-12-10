import sys
from pathlib import Path
live = Path(sys.argv[1])
text = live.read_text(encoding="utf-8")
lines = text.split("\n")
fences = [i for i, l in enumerate(lines) if l.strip().startswith("```")]
print("строк с ``` :", len(fences))
if len(fences) % 2 == 1:
    last = fences[-1]
    print("непарная ограда в строке", last + 1, "->", repr(lines[last])[:60], "— удаляю")
    del lines[last]
    # убираем возможные пустые строки в хвосте
    while lines and not lines[-1].strip():
        lines.pop()
    live.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("записано")
else:
    print("ограды парные — правка не нужна")
