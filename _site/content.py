"""content/site.php: версия продукта и число статей вики — по замеру.

Версия живёт здесь одним значением (страницы берут её отсюда), поэтому правится
в одном месте. Число статей вики посчитано: content/wiki/ru — 14 файлов.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site\content\site.php")
text = p.read_text(encoding="utf-8")
for old, new in (("'version' => '0.3.0'", "'version' => '0.9.0'"),
                 ("['12 статей', 'RU / EN']", "['14 статей', 'RU / EN']")):
    assert text.count(old) == 1, (old, text.count(old))
    text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("content/site.php: версия 0.9.0, статей 14")

# Проверка факта: число статей вики.
root = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site\content\wiki\ru")
print("статей в content/wiki/ru:", len(list(root.glob("*.md"))))
