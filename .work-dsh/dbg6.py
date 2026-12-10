import importlib.util, re, sys, os
from pathlib import Path
spec = importlib.util.spec_from_file_location("b", ".work-dsh/build_pi_agents.py")
m = importlib.util.module_from_spec(spec)
sys.argv = ["x", os.environ["SRC"], "dst"]
spec.loader.exec_module(m)
raw = Path(os.environ["SRC"]).read_text(encoding="utf-8")
text = m.strip_wrapper(raw)
steps = [
    (r"\*\*Credentials:\*\*\n```\n[^`]*?```", m.CREDENTIALS_NEW, "cred"),
    (r"^\$env:MYSQL_PWD = '[^']*'$", m.USAGE_NEW, "pwd"),
    (r"^- \*\*Password[:=].*$", m.USAGE_NEW, "qr-probe"),
    (r"scripts/check-version-consist\.sh", "scripts/check-version-consistency.sh", "shellcheck-name"),
]
for pat, rep, title in steps:
    hits = len(re.findall(pat, text, re.M | re.S))
    if title != "qr-probe":
        text = re.sub(pat, lambda _x, r=rep: r, text, flags=re.M | re.S)
    print(f"{title}: hits={hits}")
print("## =", len(re.findall(r"(?m)^## ", text)))
print("vault name =", text.count("MySQL root @127.0.0.1:3306"))
print("check-version-consistency.sh =", text.count("check-version-consistency.sh"))
