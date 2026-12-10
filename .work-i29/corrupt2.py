import subprocess, sys, shutil, re
from pathlib import Path
sand = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i29\sandbox")
tool = Path(r"C:\AutoClaw\RAGRAF\tools\check_document_addresses.py")
live = Path(r"C:\AutoClaw\RAGRAF")

def restore():
    shutil.copy2(live/"README.md", sand/"README.md")
    for lang in ("ru","de","es","hi","zh"):
        shutil.copy2(live/f"community/README.{lang}.md", sand/"community"/f"README.{lang}.md")

def run(label):
    p = subprocess.run([sys.executable, str(tool), "--root", str(sand)], capture_output=True, text=True, encoding="utf-8")
    fails = [l for l in p.stdout.splitlines() if l.startswith("FAIL:")]
    print(f"--- {label}: код {p.returncode}, находок {len(fails)}")
    for f in fails: print("   ", f[:250])
    return p.returncode, len(fails)

def patch(name, old, new):
    p = sand/name
    t = p.read_text(encoding="utf-8")
    assert old in t, (name, old[:60])
    p.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\n")

run("базовый")
patch("community/README.de.md", "https://github.com/paulmann/RAGRAF/wiki/11-Benchmarks-and-Limits", "https://example.org/benchmarks")
run("порча А — внешний адрес заменён на другой")
restore(); run("откат А")

# порча Б: убрать изображение (обложка — строка со своим src)
es = (sand/"community/README.es.md").read_text(encoding="utf-8").splitlines()
k = next(i for i,l in enumerate(es) if "assets/social-preview.png" in l)
del es[k]
(sand/"community/README.es.md").write_text("\n".join(es)+"\n", encoding="utf-8", newline="\n")
run("порча Б — убрано одно изображение (обложка)")
restore(); run("откат Б")

patch("community/README.hi.md", "#स्थापना", "#несуществующий-заголовок")
run("порча В — якорь сломан")
restore(); run("откат В")
