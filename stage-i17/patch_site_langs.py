#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Каталоги локалей сайта: значения под «одну поставку, два уровня лицензии».

Правка построчная и по ключу: строка обязана найтись ровно один раз, иначе
скрипт ничего не пишет. Новые ключи вставляются перед закрытием массива.

Запуск: python patch_site_langs.py [--root <корень сайта>] [--check]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

LOCALES = ("ru_RU", "en_US", "de_DE", "zh_CN")

# key -> {locale: value}. Все значения — однострочные, без апострофов.
VALUES: dict[str, dict[str, str]] = {
    "editions.eyebrow": {
        "ru_RU": "Издания и уровни лицензии",
        "en_US": "Editions and licence levels",
        "de_DE": "Editionen und Lizenzstufen",
        "zh_CN": "版本与许可层级",
    },
    "editions.title": {
        "ru_RU": "Одна поставка, два уровня лицензии",
        "en_US": "One delivery, two licence levels",
        "de_DE": "Eine Lieferung, zwei Lizenzstufen",
        "zh_CN": "一个交付，两个许可层级",
    },
    "editions.lead": {
        "ru_RU": "Закрытая поставка одна — RAGRAF Enterprise. Уровень лицензии (Pro или Enterprise) решает, что в ней открыто; отдельной сборки под каждый уровень нет, поэтому переход с Pro на Enterprise — это новый файл лицензии, а не установка. Community — публичный продукт по BUSL 1.1: он не истекает и не урезан искусственно.",
        "en_US": "There is one closed delivery — RAGRAF Enterprise. The licence level (Pro or Enterprise) decides what is open in it; there is no separate build per level, so moving from Pro to Enterprise is a new licence file, not an installation. Community is the public product under BUSL 1.1: it does not expire and is not artificially cut down.",
        "de_DE": "Es gibt eine geschlossene Lieferung — RAGRAF Enterprise. Die Lizenzstufe (Pro oder Enterprise) entscheidet, was darin offen ist; eine eigene Build je Stufe gibt es nicht, daher ist der Wechsel von Pro auf Enterprise eine neue Lizenzdatei und keine Installation. Community ist das öffentliche Produkt unter BUSL 1.1: es läuft nicht ab und ist nicht künstlich beschnitten.",
        "zh_CN": "闭源交付只有一个：RAGRAF Enterprise。由许可层级（Pro 或 Enterprise）决定其中开放哪些能力；没有按层级单独构建，因此从 Pro 升级到 Enterprise 只需新的许可文件，无需安装。Community 是 BUSL 1.1 下的公开产品：不会到期，也没有人为削弱。",
    },
    "editions.caption": {
        "ru_RU": "Возможности по уровням лицензии",
        "en_US": "Capabilities by licence level",
        "de_DE": "Funktionen nach Lizenzstufe",
        "zh_CN": "按许可层级划分的能力",
    },
    "editions.meta.title": {
        "ru_RU": "RAGRAF: одна поставка, два уровня лицензии — Pro и Enterprise",
        "en_US": "RAGRAF: one delivery, two licence levels — Pro and Enterprise",
        "de_DE": "RAGRAF: eine Lieferung, zwei Lizenzstufen — Pro und Enterprise",
        "zh_CN": "RAGRAF：一个交付，两个许可层级 — Pro 与 Enterprise",
    },
    "editions.card.community.positioning": {
        "ru_RU": "Публичный продукт, бесплатный уровень: локальный индекс кода и документов — граф, векторы, схема из миграций и живых баз. Лицензионного файла нет.",
        "en_US": "The public product, free level: a local index of code and documents — graph, vectors, schema from migrations and live databases. No licence file.",
        "de_DE": "Das öffentliche Produkt, kostenlose Stufe: ein lokaler Index über Code und Dokumente — Graph, Vektoren, Schema aus Migrationen und Live-Datenbanken. Keine Lizenzdatei.",
        "zh_CN": "公开产品，免费层级：本地代码与文档索引——图、向量、来自迁移与在线库的表结构。不需要许可文件。",
    },
    "editions.card.pro.positioning": {
        "ru_RU": "Уровень лицензии внутри той же закрытой поставки: то же ядро плюс общий индекс для нескольких машин и контур качества, который измеряет сам индекс. Отдельной сборки нет — уровень открывает подписанный файл лицензии.",
        "en_US": "A licence level inside the same closed delivery: the same core plus a shared index for several machines and a quality loop that measures the index itself. There is no separate build — a signed licence file opens the level.",
        "de_DE": "Eine Lizenzstufe innerhalb derselben geschlossenen Lieferung: derselbe Kern plus gemeinsamer Index für mehrere Rechner und ein Qualitätskreislauf, der den Index selbst vermisst. Eine eigene Build gibt es nicht — eine signierte Lizenzdatei öffnet die Stufe.",
        "zh_CN": "同一闭源交付中的许可层级：同样的内核，加上多机共享索引和度量索引自身的质量闭环。没有单独构建——由签名的许可文件开启该层级。",
    },
    "editions.card.pro.b3": {
        "ru_RU": "Три возможности объявлены заранее и кода не имеют: брокер секретов, коннекторы, управление парком",
        "en_US": "Three capabilities are declared in advance and have no code: secret broker, connectors, fleet management",
        "de_DE": "Drei Funktionen sind vorab erklärt und haben keinen Code: Secret-Broker, Konnektoren, Flottenverwaltung",
        "zh_CN": "三项能力已提前声明但尚无代码：密钥代理、连接器、机群管理",
    },
    "editions.card.pro.licence": {
        "ru_RU": "EULA и подписанный файл лицензии уровня Pro (Ed25519): проверка локальная, сеть не нужна",
        "en_US": "EULA and a signed Pro-level licence file (Ed25519): verified locally, no network needed",
        "de_DE": "EULA und eine signierte Lizenzdatei der Stufe Pro (Ed25519): lokale Prüfung, kein Netz nötig",
        "zh_CN": "EULA 与 Pro 层级的签名许可文件（Ed25519）：本地校验，无需网络",
    },
    "editions.card.enterprise.positioning": {
        "ru_RU": "Уровень лицензии Enterprise в той же поставке: всё из Pro плюс контур организации — вход через ваш OIDC, выгрузка журналов в SIEM, офлайн-лицензия и аттестация поставки. Файлы те же, что у Pro.",
        "en_US": "The Enterprise licence level in the same delivery: everything in Pro plus the organisation side — your OIDC, journal export to SIEM, an offline licence and delivery attestation. The files are the same as in Pro.",
        "de_DE": "Die Lizenzstufe Enterprise in derselben Lieferung: alles aus Pro plus Organisationsseite — Ihr OIDC, Journalexport in ein SIEM, Offline-Lizenz und Attestierung der Lieferung. Die Dateien sind dieselben wie bei Pro.",
        "zh_CN": "同一交付中的 Enterprise 许可层级：Pro 的全部内容，加组织侧——贵方 OIDC、日志导出到 SIEM、离线许可与交付证明。文件与 Pro 完全相同。",
    },
    "editions.card.enterprise.licence": {
        "ru_RU": "Тот же файл лицензии, уровень Enterprise; офлайн-лицензия для контура без сети",
        "en_US": "The same licence file, Enterprise level; offline licence for a network without access",
        "de_DE": "Dieselbe Lizenzdatei, Stufe Enterprise; Offline-Lizenz für ein Netz ohne Zugang",
        "zh_CN": "同一个许可文件，Enterprise 层级；用于隔离网络的离线许可",
    },
    "editions.layer.core": {
        "ru_RU": "Ядро индекса — есть на всех уровнях",
        "en_US": "Index core — present at every level",
        "de_DE": "Indexkern — auf jeder Stufe vorhanden",
        "zh_CN": "索引内核——所有层级都有",
    },
    "editions.layer.team": {
        "ru_RU": "Команда и качество — уровни Pro и Enterprise",
        "en_US": "Team and quality — Pro and Enterprise levels",
        "de_DE": "Team und Qualität — Stufen Pro und Enterprise",
        "zh_CN": "团队与质量——Pro 与 Enterprise 层级",
    },
    "editions.layer.org": {
        "ru_RU": "Организация — только уровень Enterprise",
        "en_US": "Organisation — Enterprise level only",
        "de_DE": "Organisation — nur Stufe Enterprise",
        "zh_CN": "组织侧——仅 Enterprise 层级",
    },
    "editions.terms.delivery.p": {
        "ru_RU": "Та же закрытая поставка; уровень задаёт файл лицензии Pro",
        "en_US": "The same closed delivery; the Pro licence file sets the level",
        "de_DE": "Dieselbe geschlossene Lieferung; die Lizenzdatei Pro bestimmt die Stufe",
        "zh_CN": "同一个闭源交付；由 Pro 许可文件决定层级",
    },
    "editions.terms.delivery.e": {
        "ru_RU": "Та же закрытая поставка; уровень задаёт файл лицензии Enterprise",
        "en_US": "The same closed delivery; the Enterprise licence file sets the level",
        "de_DE": "Dieselbe geschlossene Lieferung; die Lizenzdatei Enterprise bestimmt die Stufe",
        "zh_CN": "同一个闭源交付；由 Enterprise 许可文件决定层级",
    },
    "editions.terms.check.e": {
        "ru_RU": "Файл уровня Enterprise плюс офлайн-лицензия для закрытого контура",
        "en_US": "The Enterprise-level file plus an offline licence for a network without access",
        "de_DE": "Die Datei der Stufe Enterprise plus Offline-Lizenz für ein Netz ohne Zugang",
        "zh_CN": "Enterprise 层级文件，另加隔离网络用的离线许可",
    },
    "editions.terms.caption": {
        "ru_RU": "Условия по уровням лицензии",
        "en_US": "Terms by licence level",
        "de_DE": "Bedingungen nach Lizenzstufe",
        "zh_CN": "按许可层级划分的条件",
    },
    "editions.choose.title": {
        "ru_RU": "Какой уровень брать",
        "en_US": "Which level to take",
        "de_DE": "Welche Stufe nehmen",
        "zh_CN": "该选哪个层级",
    },
    "editions.choose.c2.text": {
        "ru_RU": "Нужен уровень Pro: общий индекс вместо копии у каждого и контур качества, чтобы видеть деградацию выдачи до того, как её заметит человек.",
        "en_US": "You need the Pro level: a shared index instead of a copy per person, and a quality loop to see retrieval degrade before a human notices.",
        "de_DE": "Sie brauchen die Stufe Pro: ein gemeinsamer Index statt einer Kopie pro Person und ein Qualitätskreislauf, der Verschlechterung zeigt, bevor sie ein Mensch bemerkt.",
        "zh_CN": "需要 Pro 层级：共享索引替代每人一份副本，并用质量闭环在人察觉之前看到检索退化。",
    },
    "editions.choose.c3.text": {
        "ru_RU": "Нужен уровень Enterprise: вход через свой OIDC, выгрузка журналов в SIEM, аттестация поставки и работа в контуре без сети.",
        "en_US": "You need the Enterprise level: sign-in through your OIDC, journal export to SIEM, delivery attestation and work in a network without access.",
        "de_DE": "Sie brauchen die Stufe Enterprise: Anmeldung über Ihr OIDC, Journalexport in ein SIEM, Attestierung der Lieferung und Arbeit in einem Netz ohne Zugang.",
        "zh_CN": "需要 Enterprise 层级：通过贵方 OIDC 登录、日志导出到 SIEM、交付证明，以及在无外网环境中工作。",
    },
    "editions.release.title": {
        "ru_RU": "Что нового в 0.3.1",
        "en_US": "What is new in 0.3.1",
        "de_DE": "Neu in 0.3.1",
        "zh_CN": "0.3.1 新内容",
    },
    "editions.release.b1": {
        "ru_RU": "Закрытая поставка одна: Pro и Enterprise — уровни лицензии внутри неё, отдельной сборки под Pro нет",
        "en_US": "One closed delivery: Pro and Enterprise are licence levels inside it, there is no separate build for Pro",
        "de_DE": "Eine geschlossene Lieferung: Pro und Enterprise sind Lizenzstufen darin, eine eigene Build für Pro gibt es nicht",
        "zh_CN": "闭源交付只有一个：Pro 与 Enterprise 是其内部的许可层级，没有针对 Pro 的单独构建",
    },
    "editions.release.b2": {
        "ru_RU": "Переход Pro → Enterprise — новый файл лицензии: установка не выполняется",
        "en_US": "Moving from Pro to Enterprise is a new licence file: no installation",
        "de_DE": "Der Wechsel von Pro auf Enterprise ist eine neue Lizenzdatei: keine Installation",
        "zh_CN": "从 Pro 升级到 Enterprise 只需新的许可文件：无需安装",
    },
    "editions.release.b3": {
        "ru_RU": "Единый инвентарь прав (enterprise/inventory.toml): поле edition называет уровень лицензии, а не пакет",
        "en_US": "One capability inventory (enterprise/inventory.toml): the edition field names the licence level, not a package",
        "de_DE": "Ein einziges Rechteverzeichnis (enterprise/inventory.toml): das Feld edition nennt die Lizenzstufe, kein Paket",
        "zh_CN": "权限清单只有一个（enterprise/inventory.toml）：edition 字段指许可层级，而不是包",
    },
    "editions.mail.subject": {
        "ru_RU": "RAGRAF: обсудить уровень лицензии Pro или Enterprise",
        "en_US": "RAGRAF: discuss a Pro or Enterprise licence level",
        "de_DE": "RAGRAF: über die Lizenzstufe Pro oder Enterprise sprechen",
        "zh_CN": "RAGRAF：商谈 Pro 或 Enterprise 许可层级",
    },
    "editions.cta.request": {
        "ru_RU": "Запросить уровень лицензии",
        "en_US": "Ask about a licence level",
        "de_DE": "Lizenzstufe anfragen",
        "zh_CN": "咨询许可层级",
    },
    "editions.card.cta.request": {
        "ru_RU": "Запросить условия уровня",
        "en_US": "Ask about the terms of this level",
        "de_DE": "Bedingungen dieser Stufe anfragen",
        "zh_CN": "咨询该层级条件",
    },
    "editions.note.boundary": {
        "ru_RU": "Граница между Community и закрытой поставкой — наличие файлов в сборке: чего нет, то отказывает с названной причиной, и правкой конфигурации этого не обойти. Между уровнями Pro и Enterprise файлы не различаются вовсе — различие только в подписанном файле лицензии, поэтому уровень нельзя «докупить установкой».",
        "en_US": "The boundary between Community and the closed delivery is the presence of files in the build: what is missing refuses with a named reason, and configuration cannot get around it. Between the Pro and Enterprise levels the files do not differ at all — only the signed licence file does, which is why a level cannot be bought in by installing something.",
        "de_DE": "Die Grenze zwischen Community und der geschlossenen Lieferung ist das Vorhandensein von Dateien in der Build: was fehlt, verweigert mit genannter Ursache, und per Konfiguration lässt sich das nicht umgehen. Zwischen den Stufen Pro und Enterprise unterscheiden sich die Dateien überhaupt nicht — nur die signierte Lizenzdatei, deshalb lässt sich eine Stufe nicht durch Installation dazukaufen.",
        "zh_CN": "Community 与闭源交付之间的边界是构建中是否存在相应文件：缺失的能力以明确原因拒绝，改配置也无法绕过。Pro 与 Enterprise 之间文件完全没有差别——差别只在签名的许可文件，因此层级无法靠再装一次取得。",
    },
    # --- новые ключи -------------------------------------------------------
    "editions.upgrade.title": {
        "ru_RU": "Переход между уровнями",
        "en_US": "Moving between levels",
        "de_DE": "Wechsel zwischen den Stufen",
        "zh_CN": "层级之间的切换",
    },
    "editions.upgrade.lead": {
        "ru_RU": "Уровень подтверждается подписанным файлом лицензии, а не установкой: поэтому переход не зависит от того, что уже стоит на машине.",
        "en_US": "A level is proven by a signed licence file, not by an installation: that is why the move does not depend on what is already installed.",
        "de_DE": "Eine Stufe wird durch eine signierte Lizenzdatei bestätigt, nicht durch eine Installation: deshalb hängt der Wechsel nicht davon ab, was bereits installiert ist.",
        "zh_CN": "层级由签名的许可文件确认，而不是由安装确认：因此切换不取决于机器上已安装了什么。",
    },
    "editions.upgrade.p1": {
        "ru_RU": "Pro → Enterprise: лицензиар выдаёт файл уровня Enterprise, и открываются OIDC, SIEM, офлайн-лицензия и аттестация. Установка, обновление поставки и перенос данных не выполняются — файлы те же.",
        "en_US": "Pro → Enterprise: the licensor issues an Enterprise-level file and OIDC, SIEM, offline licence and attestation open. No installation, no delivery update and no data migration — the files are the same.",
        "de_DE": "Pro → Enterprise: der Lizenzgeber stellt eine Datei der Stufe Enterprise aus, und OIDC, SIEM, Offline-Lizenz und Attestierung öffnen sich. Keine Installation, kein Update der Lieferung, keine Datenmigration — die Dateien sind dieselben.",
        "zh_CN": "Pro → Enterprise：许可方签发 Enterprise 层级文件，OIDC、SIEM、离线许可与交付证明随之开放。不执行安装、不更新交付、不迁移数据——文件相同。",
    },
    "editions.upgrade.p2": {
        "ru_RU": "Enterprise → Pro при продлении на меньший уровень: выдаётся файл уровня Pro, возможности уровня Enterprise закрываются, индекс, журналы и настройки остаются на месте.",
        "en_US": "Enterprise → Pro when renewing on a smaller level: a Pro-level file is issued, the Enterprise capabilities close, and index, journals and settings stay where they are.",
        "de_DE": "Enterprise → Pro bei Verlängerung auf eine kleinere Stufe: eine Datei der Stufe Pro wird ausgestellt, die Enterprise-Funktionen schließen, Index, Journale und Einstellungen bleiben erhalten.",
        "zh_CN": "Enterprise → Pro（续约时降到较小层级）：签发 Pro 层级文件，Enterprise 能力关闭，索引、日志与设置在原位保留。",
    },
    "editions.upgrade.p3": {
        "ru_RU": "Срок истёк или файла лицензии нет: действует Community — данные и индекс остаются, платные операции отказывают с названной причиной.",
        "en_US": "The term has expired or there is no licence file: Community applies — data and index remain, paid operations refuse with a named reason.",
        "de_DE": "Die Laufzeit ist abgelaufen oder es gibt keine Lizenzdatei: es gilt Community — Daten und Index bleiben, kostenpflichtige Operationen verweigern mit genannter Ursache.",
        "zh_CN": "期限到期或没有许可文件：按 Community 运行——数据与索引保留，付费操作以明确原因拒绝。",
    },
    "license.tiers.title": {
        "ru_RU": "Платные уровни лицензии",
        "en_US": "Paid licence levels",
        "de_DE": "Kostenpflichtige Lizenzstufen",
        "zh_CN": "付费许可层级",
    },
    "license.tiers.text": {
        "ru_RU": "Платных уровней два: Pro и Enterprise. Оба живут в одной закрытой поставке и открываются подписанным файлом лицензии: установка при смене уровня не выполняется. Community — бесплатный уровень по BUSL 1.1.",
        "en_US": "There are two paid levels: Pro and Enterprise. Both live in one closed delivery and are opened by a signed licence file: nothing is installed when the level changes. Community is the free level under BUSL 1.1.",
        "de_DE": "Es gibt zwei kostenpflichtige Stufen: Pro und Enterprise. Beide liegen in einer geschlossenen Lieferung und werden durch eine signierte Lizenzdatei geöffnet: bei einem Stufenwechsel wird nichts installiert. Community ist die kostenlose Stufe unter BUSL 1.1.",
        "zh_CN": "付费层级有两个：Pro 与 Enterprise。两者都在同一个闭源交付中，由签名的许可文件开启：切换层级时不执行安装。Community 是 BUSL 1.1 下的免费层级。",
    },
    "license.tiers.editions": {
        "ru_RU": "Уровни и что открывает каждый",
        "en_US": "Levels and what each opens",
        "de_DE": "Stufen und was jede öffnet",
        "zh_CN": "层级及各层开放的内容",
    },
    "license.tiers.eula": {
        "ru_RU": "Условия платных уровней (EULA)",
        "en_US": "Terms of the paid levels (EULA)",
        "de_DE": "Bedingungen der kostenpflichtigen Stufen (EULA)",
        "zh_CN": "付费层级条款（EULA）",
    },
    "license.q4": {
        "ru_RU": "Можно ли перейти с Pro на Enterprise?",
        "en_US": "Can I move from Pro to Enterprise?",
        "de_DE": "Kann ich von Pro auf Enterprise wechseln?",
        "zh_CN": "可以从 Pro 升级到 Enterprise 吗？",
    },
    "license.a4": {
        "ru_RU": "Да, и установка для этого не нужна: лицензиар выдаёт файл уровня Enterprise, и возможности уровня открываются в той же поставке. Обратный переход при продлении на меньший уровень так же не требует установки.",
        "en_US": "Yes, and no installation is needed: the licensor issues an Enterprise-level file and the capabilities open in the same delivery. Going back to a smaller level at renewal needs no installation either.",
        "de_DE": "Ja, und dafür ist keine Installation nötig: der Lizenzgeber stellt eine Datei der Stufe Enterprise aus, und die Funktionen öffnen sich in derselben Lieferung. Auch der Weg zurück auf eine kleinere Stufe bei der Verlängerung braucht keine Installation.",
        "zh_CN": "可以，而且不需要安装：许可方签发 Enterprise 层级文件，相应能力在同一交付中开放。续约时回到较小层级同样无需安装。",
    },
}


def root() -> Path:
    for i, arg in enumerate(sys.argv):
        if arg == "--root" and i + 1 < len(sys.argv):
            return Path(sys.argv[i + 1])
    return Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site")


def php_quote(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def main() -> int:
    check_only = "--check" in sys.argv
    base = root()
    problems: list[str] = []
    changed = 0
    added = 0

    for locale in LOCALES:
        path = base / f"languages/site-{locale}.php"
        if not path.is_file():
            problems.append(f"нет файла {path}")
            continue
        text = path.read_text(encoding="utf-8")
        lines = text.split("\n")

        for key, by_locale in VALUES.items():
            value = by_locale.get(locale)
            if value is None:
                problems.append(f"{locale}: нет значения для ui.page.{key}")
                continue
            full = f"ui.page.{key}"
            pattern = re.compile(r"^(\s*)'" + re.escape(full) + r"'\s*=>\s*'.*',\s*$")
            hits = [i for i, line in enumerate(lines) if pattern.match(line)]
            new_line = f"    '{full}' => '{php_quote(value)}',"
            if len(hits) == 1:
                if lines[hits[0]] != new_line:
                    changed += 1
                lines[hits[0]] = new_line
            elif len(hits) == 0:
                added += 1
                # вставка перед закрытием массива: последняя строка «];»
                closers = [i for i, line in enumerate(lines) if line.strip() == "];"]
                if not closers:
                    problems.append(f"{locale}: не найдено закрытие массива для вставки {full}")
                    continue
                lines.insert(closers[-1], new_line)
            else:
                problems.append(f"{locale}: ключ {full} встречается {len(hits)} раз")

        if problems:
            continue
        if not check_only:
            path.write_text("\n".join(lines), encoding="utf-8", newline="\n")

    if problems:
        for problem in problems:
            print("FAIL:", problem)
        print(f"провалов: {len(problems)}")
        return 1
    print(f"осмотрено: {len(LOCALES) * len(VALUES)}")
    print(f"обновлено строк: {changed}, добавлено: {added}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
