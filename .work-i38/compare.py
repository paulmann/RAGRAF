import pathlib
import subprocess

TMP = pathlib.Path(r"C:\Users\MVD~1.AMD\AppData\Local\Temp\ragraf-publish")
OUT = pathlib.Path(r"C:\Users\MVD~1.AMD\AppData\Local\Temp\ragraf-release-056")

repo = set(subprocess.run(["git", "-C", str(TMP), "ls-files"],
                          capture_output=True, text=True).stdout.split())
build = {str(p.relative_to(OUT)).replace("\\", "/") for p in OUT.rglob("*") if p.is_file()}
gone = sorted(repo - build)
new = sorted(build - repo)
print("repo:", len(repo), "build:", len(build), "исчезнет:", len(gone), "появится:", len(new))
print("\n-- исчезнет (первые 30) --")
for item in gone[:30]:
    print("  -", item)
print("\n-- появится (первые 20) --")
for item in new[:20]:
    print("  +", item)
