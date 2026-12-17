"""Build the publishable Claude Code plugin packages and directory submission forms.

Two Community plugins share one marketplace in this repository:

  * ``ragraf``     — MCP server; plugin directory ``plugin/``
  * ``ragraf-cli`` — CLI-only channel; plugin directory ``plugin-cli/``

The Anthropic plugin directory reads a folder from a public GitHub repository.
This tool builds the zip package for each plugin, validates the folder with the
Claude Code validator (``claude plugin validate`` and the ``--profile directory``
profile), and writes a submission JSON with the fields the portal asks for.

What it does NOT do: it does not push to GitHub and does not submit or publish
anything on the portal. Those are owner actions (GitHub push permission and a
claude.ai login). The portal is ``https://claude.ai/directory/manage``; the
submission instructions are ``https://claude.com/docs/plugins/submit``.

Usage::

    python tools/package_plugin.py                  # both plugins, validate, write forms
    python tools/package_plugin.py --all            # same
    python tools/package_plugin.py --plugin mcp     # MCP plugin only
    python tools/package_plugin.py --plugin cli     # CLI plugin only
    python tools/package_plugin.py --json           # machine-readable report
    python tools/package_plugin.py --out <dir>      # output directory
    python tools/package_plugin.py --no-validate    # skip calls to claude
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
MARKETPLACE = REPO / ".claude-plugin" / "marketplace.json"

#: Output goes OUTSIDE the live tree by default: a package inside the tree would
#: be reported by the editions check as a file without a place (it is neither
#: published nor declared retained).
DEFAULT_OUT = Path(os.environ.get("TEMP") or "/tmp") / "ragraf-plugin-dist"

PLUGINS: tuple[dict[str, Any], ...] = (
    {
        "key": "mcp",
        "name": "ragraf",
        "directory": REPO / "plugin",
        "plugin_path": "plugin",
        "package_prefix": "ragraf-community",
        "channel": "mcp",
    },
    {
        "key": "cli",
        "name": "ragraf-cli",
        "directory": REPO / "plugin-cli",
        "plugin_path": "plugin-cli",
        "package_prefix": "ragraf-cli-community",
        "channel": "cli",
    },
)

REQUIRED_IN_PLUGIN = ("README.md", "LICENSE", "NOTICE", "EULA.md")
PORTAL = "https://claude.ai/directory/manage"
SUBMISSION_DOC = "https://claude.com/docs/plugins/submit"


def spec_for(key: str) -> dict[str, Any]:
    for spec in PLUGINS:
        if spec["key"] == key:
            return spec
    raise SystemExit(f"unknown plugin key: {key}")


def code_version() -> str:
    """Version from the source of truth — without importing the package."""
    init = REPO / "src" / "ragraf" / "__init__.py"
    text = init.read_text(encoding="utf-8") if init.is_file() else ""
    for line in text.splitlines():
        if line.startswith("__version__"):
            return line.split('"')[1]
    return ""


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def problems(spec: dict[str, Any]) -> list[str]:
    """Preflight checks for one plugin folder before it is submitted."""
    found: list[str] = []
    plugin_dir: Path = spec["directory"]
    manifest_path = plugin_dir / ".claude-plugin" / "plugin.json"
    if not manifest_path.is_file():
        return [f"missing manifest: {manifest_path}"]
    manifest = load(manifest_path)
    market = load(MARKETPLACE)
    version = code_version()
    if manifest.get("name") != spec["name"]:
        found.append(f"plugin name is {manifest.get('name')!r}, expected {spec['name']!r}")
    if version and manifest.get("version") != version:
        found.append(
            f"plugin version {manifest.get('version')} does not equal code version {version}"
        )
    entry = next(
        (p for p in market.get("plugins") or [] if p.get("name") == spec["name"]), None
    )
    if not entry:
        found.append(f"marketplace does not declare plugin {spec['name']}")
    else:
        if entry.get("source") != f"./{spec['plugin_path']}":
            found.append(
                f"marketplace source is {entry.get('source')!r}, expected './{spec['plugin_path']}'"
            )
        if entry.get("version") != version:
            found.append(
                f"marketplace version {entry.get('version')} does not equal code version {version}"
            )
    description = str(manifest.get("description") or "")
    if len(description) < 40:
        found.append("description is shorter than 40 characters: the directory has nothing to show")
    if not manifest.get("license"):
        found.append("manifest has no license field")
    for name in REQUIRED_IN_PLUGIN:
        if not (plugin_dir / name).is_file():
            found.append(f"plugin folder is missing {name} (the directory reads the license inside it)")
    icon = plugin_dir / ".claude-plugin" / "icon.png"
    if not icon.is_file():
        found.append("missing icon .claude-plugin/icon.png (the directory answers ICON_MISSING)")
    else:
        try:
            from PIL import Image

            with Image.open(icon) as image:
                width, height = image.size
            if width != height or not (512 <= width <= 2048):
                found.append(f"icon is {width}x{height}: expected a square 512-2048 px")
        except Exception as exc:  # noqa: BLE001 — missing Pillow is called out, not hidden
            found.append(f"icon was not checked ({type(exc).__name__}); expected square 512-2048")
    readme_path = plugin_dir / "README.md"
    readme = readme_path.read_text(encoding="utf-8") if readme_path.is_file() else ""
    if len(readme) < 1000:
        found.append("README is shorter than 1000 characters: the directory expects description, install and boundaries")
    for section in ("Install", "Privacy", "Boundaries"):
        if section.lower() not in readme.lower():
            found.append(f"README does not mention {section!r}")
    # The channel must match the package: MCP ships .mcp.json, CLI must NOT
    # register an MCP server (no tool-schema cost in every session).
    mcp_file = plugin_dir / ".mcp.json"
    if spec["channel"] == "mcp":
        if not mcp_file.is_file() or not manifest.get("mcpServers"):
            found.append("MCP plugin must ship .mcp.json and declare mcpServers")
    else:
        if mcp_file.is_file() or "mcpServers" in manifest:
            found.append("CLI plugin must not ship .mcp.json or declare mcpServers")
    return found


def build(out_dir: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """Build the zip archive for one plugin and return its report."""
    version = code_version()
    name = f"{spec['package_prefix']}-{version}"
    plugin_dir: Path = spec["directory"]
    target = out_dir / name
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(plugin_dir, target)
    archive = out_dir / f"{name}.zip"
    if archive.exists():
        archive.unlink()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(target.rglob("*")):
            if path.is_file():
                zf.write(path, Path(name) / path.relative_to(target))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    files = sorted(str(p.relative_to(target)) for p in target.rglob("*") if p.is_file())
    return {
        "key": spec["key"],
        "channel": spec["channel"],
        "plugin_path": spec["plugin_path"],
        "name": name,
        "version": version,
        "directory": str(target),
        "archive": str(archive),
        "sha256": digest,
        "bytes": archive.stat().st_size,
        "files": files,
    }


def submission_form(report: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    """Portal fields for one plugin, collected from the manifest (not retyped)."""
    manifest = load(spec["directory"] / ".claude-plugin" / "plugin.json")
    entry = next(
        (p for p in load(MARKETPLACE).get("plugins") or [] if p.get("name") == spec["name"]), {}
    )
    version = report["version"]
    return {
        "repository": "paulmann/RAGRAF",
        "plugin_path": spec["plugin_path"],
        "tracked_branch": "main",
        "name": manifest.get("name"),
        "display_name": manifest.get("displayName") or entry.get("displayName"),
        "version": version,
        "description": manifest.get("description"),
        "category": entry.get("category") or "development",
        "keywords": manifest.get("keywords") or [],
        "homepage": manifest.get("homepage"),
        "license": manifest.get("license"),
        "author": manifest.get("author"),
        "channel": spec["channel"],
        "package_file": Path(report["archive"]).name,
        "package_sha256": report["sha256"],
        "package_bytes": report["bytes"],
        "files_count": len(report["files"]),
        "edition": "community",
        "portal": PORTAL,
        "instructions": SUBMISSION_DOC,
    }


def validate(target: Path, *, deep: bool) -> list[dict[str, Any]]:
    """Run the Claude Code validator: the plain check and the directory profile."""
    cli = shutil.which("claude")
    if not cli:
        return [{
            "check": "claude plugin validate",
            "ok": False,
            "detail": "claude CLI not found — validation was not run (named, not hidden)",
        }]
    runs = [("claude plugin validate", [cli, "plugin", "validate", str(target)])]
    if deep:
        runs.append((
            "claude plugin validate --profile directory",
            [cli, "plugin", "validate", str(target), "--profile", "directory"],
        ))
    results: list[dict[str, Any]] = []
    for title, command in runs:
        try:
            res = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=600,
                encoding="utf-8",
                errors="replace",
            )
        except Exception as exc:  # noqa: BLE001 — a failed call is a finding
            results.append({"check": title, "ok": False, "detail": f"{type(exc).__name__}: {exc}"})
            continue
        text = ((res.stdout or "") + (res.stderr or "")).strip()
        results.append({"check": title, "ok": res.returncode == 0, "detail": text[-400:]})
    return results


def package_one(
    spec: dict[str, Any], out_dir: Path, *, deep_validate: bool
) -> dict[str, Any]:
    found = problems(spec)
    report = build(out_dir, spec)
    report["problems"] = found
    report["submission"] = submission_form(report, spec)
    checks = [] if not deep_validate else validate(Path(report["directory"]), deep=True)
    # --no-validate means "no validator call"; treat that as not failing the run.
    report["checks"] = checks
    form_path = out_dir / f"{report['name']}.submission.json"
    form_path.write_text(
        json.dumps(report["submission"], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report["submission_file"] = str(form_path)
    report["ok"] = not found and all(check["ok"] for check in checks)
    return report


def print_report(report: dict[str, Any]) -> None:
    print(f"[plugin] {report['channel']} plugin: {report['submission']['name']} "
          f"({report['submission']['plugin_path']}/)")
    print(f"  package:  {report['archive']}")
    print(f"  files:    {len(report['files'])}, {report['bytes']} bytes, sha256 {report['sha256']}")
    print(f"  form:     {report['submission_file']}")
    if report["problems"]:
        print("[plugin] fix before submitting:")
        for item in report["problems"]:
            print("  - " + item)
    for check in report["checks"]:
        print(f"  {'OK  ' if check['ok'] else 'FAIL'} {check['check']}")
    print(f"  portal:   {PORTAL}")
    print(f"  fields:   repository {report['submission']['repository']}, "
          f"path {report['submission']['plugin_path']}, "
          f"branch {report['submission']['tracked_branch']}, "
          f"version {report['submission']['version']}")
    print("  order:    connect GitHub to claude.ai -> Validate -> Submit for review -> Publish")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="package_plugin",
        description="Build publishable packages and submission forms for RAGRAF plugins",
    )
    parser.add_argument(
        "--out", default=str(DEFAULT_OUT), help="output directory (outside the live tree)"
    )
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    parser.add_argument(
        "--no-validate", action="store_true", help="do not call the claude CLI validator"
    )
    parser.add_argument(
        "--plugin",
        choices=("all", "mcp", "cli"),
        default="all",
        help="which plugin to package: all (default), mcp, cli",
    )
    parser.add_argument("--all", action="store_true", help="alias for --plugin all")
    args = parser.parse_args(argv)

    if args.all:
        args.plugin = "all"
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    keys = ("mcp", "cli") if args.plugin == "all" else (args.plugin,)
    reports = [
        package_one(spec_for(key), out_dir, deep_validate=not args.no_validate)
        for key in keys
    ]
    ok = all(report["ok"] for report in reports)

    if args.json:
        payload: Any = {"plugins": reports, "ok": ok} if len(reports) > 1 else reports[0]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if ok else 1

    for report in reports:
        print_report(report)
        print()
    if args.no_validate:
        print("Validation skipped (--no-validate).")
    else:
        print("Validation passed for all packages." if ok else "Some packages need attention before publishing.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
