from pathlib import Path
for name in ["tools/Invoke-ProjectDoctrine.ps1","tools/check_bom_crlf.py","docs/03_implementation/RELEASE-SOURCES.md","AGENTS.md","docs/AGENTS-context.md","README.md","community/README.ru.md"]:
    b = Path(name).read_bytes()
    bom = b[:3] == b"\xef\xbb\xbf"
    crlf = b.count(b"\r\n")
    print(f"{name}: BOM={bom} CRLF={crlf} LF={b.count(chr(10).encode())}")
