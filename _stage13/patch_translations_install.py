#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Переводы README: раздел установки приведён к структуре основного документа.

Проверка проекта требует, чтобы перевод совпадал с `README.md` по СТРУКТУРЕ
раздела: абзацы прозы, команды в блоках, пункты списков. После правки
английского раздела «Other platforms» (этап 15) в нём стало 8 абзацев, три
пункта списка и другой набор команд — и переводы разошлись.

Что делает скрипт: в каждом переводе находит блок от `git clone
https://github.com/paulmann/RAGRAF.git` до конца абзаца с предупреждением о
`scripts/install.ps1` и заменяет его переводом той же структуры. Команды
остаются теми же (это код), проза переводится.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

LOCALES = {
    "community/README.de.md": {
        "lead": ("Gemessen am 01.11.2026 auf einem frischen Debian 12 (ohne sudo, "
                 "System-Python 3.11); vollständiges Protokoll mit Zahlen in "
                 "`docs/03_implementation/INSTALL-FROM-SCRATCH.md`."),
        "facts": "Drei Tatsachen, auf denen dieser Weg beruht:",
        "bullets": [
            ("**Der Zustand liegt außerhalb des Interpreters**: `~/.ragraf/` enthält "
             "Registry, Einstellungen, Geheimnisse, Lizenz und Korpus-Konfigurationen "
             "(`RAGRAF_HOME` verlegt das Verzeichnis ganz). Eine Arbeitskopie nutzt "
             "weiterhin ihr eigenes `catalog/` und `config/`; nur ein installiertes "
             "Paket verwendet das Home-Verzeichnis. Ein Update der virtuellen "
             "Umgebung verliert den Index daher nicht."),
            ("**`ensure --no-vectors`** baut einen lexikalischen Index ohne "
             "Modell-Download. Semantische Suche braucht das Modell; der erste Lauf "
             "mit Vektoren lädt ~240 MB und sagt das im Bericht VOR dem Start."),
            ("**Drei Befehle** werden installiert: `ragraf`, `ragraf-mcp` "
             "(stdio-MCP-Server) und `ragraf-admin` (Panel). Die Wrapper "
             "`tools/*.py` funktionieren in einer Arbeitskopie weiter."),
        ],
        "tail": ("Das Produkt läuft auch ohne Installation des Pakets, über einen "
                 "Wrapper, der `src/` selbst in den Pfad legt:"),
        "quote": ("`scripts/install.ps1` ist unter Windows geprüft (PowerShell 7.6, "
                  "Python 3.14.7) und nutzt jetzt dasselbe Home `~/.ragraf`. Der "
                  "`pip`-Weg unter Linux ist seit dem 01.11.2026 geprüft; macOS "
                  "wurde nicht gemessen (kein Mac im Labor)."),
    },
    "community/README.es.md": {
        "lead": ("Medido el 01.11.2026 en un Debian 12 limpio (sin sudo, Python del "
                 "sistema 3.11); el protocolo completo con cifras está en "
                 "`docs/03_implementation/INSTALL-FROM-SCRATCH.md`."),
        "facts": "Tres hechos de los que depende este camino:",
        "bullets": [
            ("**El estado vive fuera del intérprete**: `~/.ragraf/` guarda el "
             "registro, la configuración, los secretos, la licencia y los ficheros "
             "de corpus (`RAGRAF_HOME` reubica el directorio entero). Una copia de "
             "trabajo sigue usando su propio `catalog/` y `config/`; solo un paquete "
             "instalado usa el directorio home. Actualizar el entorno virtual no "
             "pierde el índice."),
            ("**`ensure --no-vectors`** construye un índice léxico sin descargar el "
             "modelo. La búsqueda semántica necesita el modelo; la primera ejecución "
             "con vectores descarga ~240 MB y lo dice en el informe ANTES de empezar."),
            ("**Tres comandos** instalados: `ragraf`, `ragraf-mcp` (servidor MCP "
             "stdio) y `ragraf-admin` (panel). Los envoltorios `tools/*.py` siguen "
             "funcionando en una copia de trabajo."),
        ],
        "tail": ("El producto también funciona sin instalar el paquete, mediante un "
                 "envoltorio que pone `src/` en la ruta:"),
        "quote": ("`scripts/install.ps1` está verificado en Windows (PowerShell 7.6, "
                  "Python 3.14.7) y ahora usa el mismo home `~/.ragraf`. La ruta "
                  "`pip` en Linux está verificada desde el 01.11.2026; macOS no se "
                  "ha medido (no hay Mac en el laboratorio)."),
    },
    "community/README.hi.md": {
        "lead": ("01.11.2026 को ताज़ा Debian 12 पर मापा गया (sudo के बिना, सिस्टम "
                 "Python 3.11); संख्याओं सहित पूरा प्रोटोकॉल "
                 "`docs/03_implementation/INSTALL-FROM-SCRATCH.md` में है।"),
        "facts": "यह रास्ता तीन बातों पर टिका है:",
        "bullets": [
            ("**स्थिति इंटरप्रेटर के बाहर रहती है**: `~/.ragraf/` में रजिस्ट्री, "
             "सेटिंग्स, सीक्रेट, लाइसेंस और कॉर्पस कॉन्फ़िग रहते हैं (`RAGRAF_HOME` "
             "पूरा कैटलॉग बदल देता है)। कार्यशील क्लोन अपने `catalog/` और "
             "`config/` ही इस्तेमाल करता है; होम कैटलॉग केवल इंस्टॉल किया गया "
             "पैकेज उपयोग करता है। इसलिए venv अपडेट करने पर इंडेक्स नहीं जाता।"),
            ("**`ensure --no-vectors`** मॉडल डाउनलोड किए बिना लेक्सिकल इंडेक्स "
             "बनाता है। सिमैंटिक खोज के लिए मॉडल ज़रूरी है; वेक्टर वाला पहला रन "
             "~240 MB डाउनलोड करता है और शुरू होने से पहले रिपोर्ट में बता देता है।"),
            ("**तीन कमांड** इंस्टॉल होती हैं: `ragraf`, `ragraf-mcp` (stdio MCP "
             "सर्वर) और `ragraf-admin` (पैनल)। कार्यशील क्लोन में `tools/*.py` "
             "रैपर पहले की तरह चलते हैं।"),
        ],
        "tail": ("पैकेज इंस्टॉल किए बिना भी उत्पाद चलता है — एक रैपर से, जो `src/` "
                 "को स्वयं पाथ में जोड़ता है:"),
        "quote": ("`scripts/install.ps1` Windows पर जाँचा गया है (PowerShell 7.6, "
                  "Python 3.14.7) और अब वही होम `~/.ragraf` उपयोग करता है। Linux पर "
                  "`pip` मार्ग 01.11.2026 से जाँचा गया है; macOS नहीं मापा गया "
                  "(लैब में Mac नहीं है)।"),
    },
    "community/README.zh.md": {
        "lead": ("2026-11-01 在干净的 Debian 12 上测量（无 sudo，系统 Python 3.11）；"
                 "带数字的完整协议见 "
                 "`docs/03_implementation/INSTALL-FROM-SCRATCH.md`。"),
        "facts": "这条安装路径依赖三件事：",
        "bullets": [
            ("**状态存放在解释器之外**：`~/.ragraf/` 保存注册表、设置、密钥、许可证和"
             "语料配置（`RAGRAF_HOME` 可整体改掉该目录）。工作副本仍使用自己的 "
             "`catalog/` 和 `config/`，只有已安装的包使用主目录。因此升级虚拟环境"
             "不会丢索引。"),
            ("**`ensure --no-vectors`** 构建词法索引，不下载模型。语义搜索需要模型；"
             "首次带向量运行会下载约 240 MB，并在开始前写进报告。"),
            ("**安装三个命令**：`ragraf`、`ragraf-mcp`（stdio MCP 服务器）和 "
             "`ragraf-admin`（面板）。工作副本里的 `tools/*.py` 包装脚本照常可用。"),
        ],
        "tail": "不安装包也能运行——通过一个自己把 `src/` 加进路径的包装脚本：",
        "quote": ("`scripts/install.ps1` 已在 Windows 上验证（PowerShell 7.6、"
                  "Python 3.14.7），现在也使用同一个主目录 `~/.ragraf`。Linux 上的 "
                  "`pip` 路径自 2026-11-01 起已验证；macOS 未测量（实验室里没有 Mac）。"),
    },
}

CMD_BLOCK = """```bash
# 1. Python 3.13 if the system has an older one (no root needed):
curl -sSL -o py.tar.gz https://github.com/astral-sh/python-build-standalone/releases/download/20261026/cpython-3.13.18+20261026-x86_64-unknown-linux-gnu-install_only.tar.gz
mkdir -p python && tar xzf py.tar.gz -C python --strip-components=1

# 2. Install and check:
./python/bin/python3 -m venv .venv
. .venv/bin/activate
pip install ragraf-0.5.6-py3-none-any.whl    # or: pip install -e .   (from a checkout)
ragraf --version

# 3. First corpus without downloading the embedding model:
ragraf init /path/to/project
ragraf ensure --no-vectors /path/to/project
ragraf -p ~/.ragraf/config/<name>.yaml query search "your query"
```
"""


def build(loc: dict) -> str:
    # После закрывающего фенса нужна ПУСТАЯ строка: иначе первый абзац прозы
    # склеивается с блоком команд, и профиль раздела получает лишний абзац
    # (поймано проверкой: в de.md было 9 абзацев против 8).
    parts = [loc["lead"] + "\n\n", CMD_BLOCK + "\n", loc["facts"] + "\n\n"]
    for item in loc["bullets"]:
        parts.append(f"- {item}\n")
    parts.append("\n" + loc["tail"] + "\n\n")
    parts.append("```bash\npython tools/ragraf.py --version\n```\n\n")
    parts.append(f"> {loc['quote']}\n")
    return "".join(parts)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    root = Path(args.root)
    for rel, loc in LOCALES.items():
        path = root / rel
        text = path.read_text(encoding="utf-8")
        # Якорь — СОСТАВНАЯ строка «```bash» + клон: в разделе Windows фенс
        # ```powershell, поэтому совпадение единственное (проверено: первый
        # `git clone` в файле стоит раньше, в блоке Windows, и поиск по одному
        # клону брал не тот раздел).
        marker = "```bash\ngit clone https://github.com/paulmann/RAGRAF.git"
        start = text.find(marker)
        if start < 0:
            raise SystemExit(f"{rel}: блок установки не найден")
        clone = start
        # конец — абзац с предупреждением о scripts/install.ps1 (до пустой строки после него)
        quote_at = text.find("> `scripts/install.ps1", clone)
        if quote_at < 0:
            raise SystemExit(f"{rel}: нет абзаца-предупреждения")
        end = text.find("\n\n", quote_at)
        if end < 0:
            end = len(text)
        text = text[:start] + build(loc) + text[end:].lstrip("\n")
        out = path.with_name(path.name + ".new")
        out.write_text(text, encoding="utf-8", newline="\n")
        os.replace(out, path)
        print(f"  обновлён: {path} {path.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
