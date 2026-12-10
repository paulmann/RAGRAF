import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tools\package_plugin.py")
text = p.read_text(encoding="utf-8")

old = 'DEFAULT_OUT = REPO / "dist"'
new = (
    "#: Каталог сборки по умолчанию — ВНЕ дерева проекта. Пакет внутри дерева\n"
    "#: проверяльщик поставки видит как «файл без места»: он не публикуется и не\n"
    "#: объявлен удержанным, и при перестройке дерева пропал бы молча.\n"
    'DEFAULT_OUT = Path(os.environ.get("TEMP") or "/tmp") / "ragraf-plugin-dist"'
)
assert text.count(old) == 1, text.count(old)
text = text.replace(old, new, 1)

if "\nimport os\n" not in text:
    text = text.replace("import hashlib\nimport json", "import hashlib\nimport json\nimport os", 1)

p.write_text(text, encoding="utf-8")
print("DEFAULT_OUT вынесен из дерева")
