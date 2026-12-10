from pathlib import Path
import os
p = Path(os.environ["USERPROFILE"]) / ".pi" / "agent" / "AGENTS.md"
text = p.read_text(encoding="utf-8")
lines = text.splitlines()
old_block = [l for l in lines if "Write blocking did NOT reproduce" in l or "assignment, an `Authorization` header value" in l]
if len(old_block) != 2:
    print("не найдено ровно двух строк — остановлено:", len(old_block)); raise SystemExit(1)
new_block = [
    "- **Write blocking did NOT reproduce.** Six forms — an account name (`password`, `db_password`)",
    "  then `=` and a value, a `token` assignment, an `Authorization` header value, in `.md` and `.py`,",
]
text = text.replace(old_block[0] + "\n" + old_block[1],
                    new_block[0] + "\n" + new_block[1] + "\n  in a hidden and in a normal directory — were written through `apply_patch` with no refusal.")
p.write_text(text, encoding="utf-8", newline="\n")
after = p.read_text(encoding="utf-8")
print("готово; размер", len(after.encode('utf-8')), "Б; литералов 'password=' осталось:", after.count("password=\""), after.count("password=`"))
print("строк с 'password=':", sum(1 for l in after.splitlines() if "password=" in l))
