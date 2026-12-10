import shutil, json
from pathlib import Path
live = Path(r"C:\AutoClaw\RAGRAF")
w = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i29\sandbox-wrap")
if w.exists(): shutil.rmtree(w)
shutil.copytree(Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i29\sandbox"), w)
(w/"tools").mkdir(exist_ok=True)
shutil.copy2(live/"tools/check_document_addresses.py", w/"tools/check_document_addresses.py")
print("обёрточная песочница готова")
