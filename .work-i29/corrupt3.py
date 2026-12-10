import subprocess, sys, shutil
from pathlib import Path
sand = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i29\sandbox")
tool = Path(r"C:\AutoClaw\RAGRAF\tools\check_document_addresses.py")
live = Path(r"C:\AutoClaw\RAGRAF")
def restore():
    shutil.copy2(live/"README.md", sand/"README.md")
    for lang in ("ru","de","es","hi","zh"):
        shutil.copy2(live/f"community/README.{lang}.md", sand/"community"/f"README.{lang}.md")
def run(label, root=None):
    p = subprocess.run([sys.executable, str(tool), "--root", str(root or sand)], capture_output=True, text=True, encoding="utf-8")
    fails = [l for l in p.stdout.splitlines() if l.startswith("FAIL:")]
    print(f"--- {label}: код {p.returncode}, находок {len(fails)}")
    for f in fails[:8]: print("   ", f[:230])
    return p.returncode, len(fails)
# (г) якорь разрешается, но ведёт в чужой раздел
p = sand/"community/README.hi.md"
t = p.read_text(encoding="utf-8")
lines = t.splitlines()
k = next(i for i,l in enumerate(lines) if l.strip().startswith("-") and "#स्थापना" in l)
print("строка оглавления:", lines[k][:120])
lines[k] = lines[k].replace("#स्थापना", "#विकास")
p.write_text("\n".join(lines)+"\n", encoding="utf-8", newline="\n")
run("порча Г — якорь ведёт в чужой раздел")
restore(); run("откат Г")
# (д) пустой вход: README без адресов
empty = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i29\sandbox-empty")
if empty.exists(): shutil.rmtree(empty)
(empty/"docs"/"03_implementation").mkdir(parents=True)
(empty/"README.md").write_text("# RAGRAF\n\nПросто текст без единого адреса.\n", encoding="utf-8", newline="\n")
shutil.copy2(live/"docs/03_implementation/addresses.json", empty/"docs/03_implementation/addresses.json")
shutil.copy2(live/"docs/03_implementation/translations.json", empty/"docs/03_implementation/translations.json")
run("пустой вход — README без адресов", empty)
