from pathlib import Path
def lines(name): return Path(name).read_text(encoding="utf-8").splitlines()
d = lines("tools/Invoke-ProjectDoctrine.ps1")
for i,l in enumerate(d,1):
    if l.startswith("function Test-TranslationAddresses") or "CheckFunctions = @(" in l or "'Test-TranslationAddresses'" in l: print(f"Invoke-ProjectDoctrine.ps1:{i}: {l.strip()[:70]}")
b = lines("tools/check_bom_crlf.py")
for i,l in enumerate(b,1):
    if "addresses.json" in l or "check_document_addresses" in l: print(f"check_bom_crlf.py:{i}: {l.strip()}")
r = lines("docs/03_implementation/RELEASE-SOURCES.md")
for i,l in enumerate(r,1):
    if "этап И29" in l: print(f"RELEASE-SOURCES.md:{i}: {l.strip()[:80]}")
a = lines("tools/check_document_addresses.py")
for i,l in enumerate(a,1):
    if l.startswith("def ") or l.startswith("ADDRESSES ="): print(f"check_document_addresses.py:{i}: {l[:60]}")
