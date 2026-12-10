import pathlib

LIVE = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# 1. Мой документ: абсолютный путь автора в поставке запрещён правилом [paths].
doc = LIVE / "docs" / "03_implementation" / "CLAUDE_PLUGIN.md"
text = doc.read_text(encoding="utf-8")
pairs = [
    ("`C:\\AutoClaw\\RAGRAF\\...`: плагин ставится в каталог клиента, и такой манифест",
     "`<RAGRAF>\\...` с путём автора: плагин ставится в каталог клиента, и такой манифест"),
    ("`RAGRAF_HOME` → известные каталоги рабочей копии (`C:\\AutoClaw\\RAGRAF`,\n`~/RAGRAF`, `~/src/RAGRAF`, `/opt/ragraf`, `/usr/local/share/ragraf`) → пакет",
     "`RAGRAF_HOME` → известные каталоги рабочей копии (`<RAGRAF>`,\n`~/RAGRAF`, `~/src/RAGRAF`, `/opt/ragraf`, `/usr/local/share/ragraf`) → пакет"),
]
for old, new in pairs:
    if old in text:
        text = text.replace(old, new)
    else:
        print("CLAUDE_PLUGIN.md: не найдено —", old[:50])
doc.write_text(text, encoding="utf-8")

# 2. Тест моста: пути нужны как примеры формы команды, а не как путь этой машины.
test = LIVE / "tests" / "test_harness_bridge.py"
text = test.read_text(encoding="utf-8")
text = text.replace(r"C:\AutoClaw\RAGRAF", r"C:\work\proj")
text = text.replace(r"C:\AutoClaw\tools\xerj", r"C:\work\tools")
test.write_text(text, encoding="utf-8")

# 3. Документ моста: те же примеры.
bridge = LIVE / "docs" / "03_implementation" / "HARNESS-44.7-BRIDGE.md"
text = bridge.read_text(encoding="utf-8")
text = text.replace(r"C:\AutoClaw\RAGRAF\harness\all-hooks.json", r"<RAGRAF>\harness\all-hooks.json")
text = text.replace(r"C:\AutoClaw\tools\xerj\session-hook.ps1", r"C:\work\tools\session-hook.ps1")
bridge.write_text(text, encoding="utf-8")
print("пути автора заменены в трёх файлах")
