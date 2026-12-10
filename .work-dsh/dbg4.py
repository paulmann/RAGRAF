import re, sys
sys.path.insert(0, ".work-dsh")
import importlib.util
spec = importlib.util.spec_from_file_location("b", ".work-dsh/build_pi_agents.py")
# перехватываем: собираем текст тем же кодом, но без записи
src = r".zwork/attachments/7b4d940b-e90a-409f-8ab2-e6fa2d372497/pasted_text_20261103T072206252Z_9029321d.txt"
from pathlib import Path
raw = Path(src).read_text(encoding="utf-8")
text = raw.replace("\r\n", "\n").strip("\n")
if text.startswith("```markdown"):
    text = text[len("```markdown"):].lstrip("\n")
if text.endswith("```"):
    text = text[:-3].rstrip("\n")
while text.endswith("---"):
    text = text[:-3].rstrip("\n")
text += "\n"
print("## count после обёртки:", len(re.findall(r"(?m)^## ", text)))
print("есть check-version-consist.sh:", "check-version-consist.sh" in text)
print("есть check-version-consistency.sh:", "check-version-consistency.sh" in text)
print("Password-строки:", [l[:40] for l in text.splitlines() if "Password" in l][:5])
