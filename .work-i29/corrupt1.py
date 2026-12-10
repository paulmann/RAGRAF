import subprocess, sys, re, shutil
from pathlib import Path
sand = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i29\sandbox")
tool = Path(r"C:\AutoClaw\RAGRAF\tools\check_document_addresses.py")

def run(label):
    p = subprocess.run([sys.executable, str(tool), "--root", str(sand)], capture_output=True, text=True, encoding="utf-8")
    fails = [l for l in p.stdout.splitlines() if l.startswith("FAIL:")]
    print(f"--- {label}: код {p.returncode}, находок {len(fails)}")
    for f in fails: print("   ", f[:220])
    return p.returncode, fails

def patch(name, old, new):
    p = sand/name
    t = p.read_text(encoding="utf-8")
    assert old in t, (name, old)
    p.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\n")

def restore():
    live = Path(r"C:\AutoClaw\RAGRAF")
    shutil.copy2(live/"README.md", sand/"README.md")
    for lang in ("ru","de","es","hi","zh"):
        shutil.copy2(live/f"community/README.{lang}.md", sand/"community"/f"README.{lang}.md")

run("базовый")
# (а) внешний адрес заменён на другой в одном переводе
patch("community/README.de.md", "https://github.com/paulmann/RAGRAF/wiki/11-Benchmarks-and-Limits", "https://example.org/benchmarks")
run("порча А — внешний адрес заменён")
restore(); run("откат А")
# (б) убрано одно изображение
patch("community/README.es.md", "![", "")   # ломает все? нет: убирает маркер изображения у первого
run("порча Б — убрано изображение (первый ![ )")
restore(); run("откат Б")
