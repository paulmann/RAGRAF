import importlib.util, re
from pathlib import Path
spec = importlib.util.spec_from_file_location("b", ".work-dsh/build_pi_agents.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module.__self__ if False else None
# модуль при импорте требует argv — подставим
import sys
sys.argv = ["x", "src", "dst"]
spec.loader.exec_module(m)
raw = Path(m.SOURCE).read_text(encoding="utf-8")
text = m.strip_wrapper(raw)
for pat, rep, title in [
    (r"\*\*Credentials:\*\*\n```\n[^`]*?```", m.CREDENTIALS_NEW, "cred"),
    (r"^\$env:MYSQL_PWD = '[^']*'$", m.USAGE_NEW, "pwd"),
    (r"^- \*\*Password[:=].*$", "- **Password:** RAGRAF vault record `MySQL root @127.0.0.1:3306`, into `MYSQL_PWD` only", "qr"),
    (r"scripts/check-version-consist\.sh", "scripts/check-version-consistency.sh", "shellcheck-name"),
    (r"^\*\*Missing:\*\* `pwsh`, `shellcheck`$", "**Missing:** pwsh fixed", "missing"),
    (r"^\*\*Firewall:\*\* Ports 21/22/7777 accept only.*$", "**Firewall:** fixed", "fw"),
    (r"^### \.gitignore \(Mandatory\)$", m.DSH_BLOCK + "### .gitignore (Mandatory)", "dsh"),
]:
    hits = len(re.findall(pat, text, re.M | re.S))
    text = re.sub(pat, lambda _x, r=rep: r, text, flags=re.M | re.S)
    print(f"{title}: hits={hits}")
print("## =", len(re.findall(r"(?m)^## ", text)))
print("vault name =", text.count("MySQL root @127.0.0.1:3306"))
print("consist. в тексте (до .sh) =", text.count("check-version-consist"))
print("consistency.sh =", text.count("check-version-consistency.sh"))
print("размер =", len(text.encode("utf-8")))
