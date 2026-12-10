from pathlib import Path
import os
p = Path(os.environ["USERPROFILE"]) / ".pi" / "agent" / "AGENTS.md"
text = p.read_text(encoding="utf-8")
dup = "  in a hidden and in a normal directory — were written through `apply_patch` with no refusal.\n"
if text.count(dup) != 2:
    print("ожидалось 2 копии строки, найдено", text.count(dup)); raise SystemExit(1)
text = text.replace(dup + dup, dup, 1)
p.write_text(text, encoding="utf-8", newline="\n")
lines = text.splitlines()
fences = sum(1 for l in lines if l.strip().startswith("```"))
print("размер", len(text.encode("utf-8")), "Б; строк", len(lines), "; ограды", fences, "(чётно)" if fences % 2 == 0 else "(НЕЧЁТНО)")
print("разделы ##:", sum(1 for l in lines if l.startswith("## ")))
print("секрет:", "NewStrongPassword" in text, "; литерал password=:", "password=" in text)
