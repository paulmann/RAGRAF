from pathlib import Path
root = Path(r"C:\AutoClaw\RAGRAF")
n = 0
for name in ("README.md","community/README.ru.md","community/README.de.md","community/README.es.md","community/README.hi.md","community/README.zh.md"):
    p = root/name
    t = p.read_text(encoding="utf-8")
    if t.count("rev-0410") != 1:
        raise SystemExit(f"ОСТАНОВ: {name}: rev-0410 встретилось {t.count('rev-0410')} раз")
    p.write_text(t.replace("rev-0410","rev-0411",1), encoding="utf-8", newline="\n")
    n += 1
print(f"номер записи уточнён на активной: {n} файлов")
