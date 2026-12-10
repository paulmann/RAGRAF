from pathlib import Path
lines = Path("tools/Invoke-ProjectDoctrine.ps1").read_text(encoding="utf-8").splitlines()
print("всего строк:", len(lines))
for i,l in enumerate(lines,1):
    if 'ProseProfile' in l or 'Test-Translation' in l or 'checks:' in l or 'Номер' in l:
        print(f"{i}\t{l}")
