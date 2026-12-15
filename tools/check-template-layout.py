#!/usr/bin/env python3
"""Check template layout and static includes in application templates.

WoltLab canonical layout:
  templates/*.tpl  → templates.tar
  acptemplates/*.tpl → acptemplates.tar
  option.xml, page.xml, … stay in the package root (PIP XMLs)

Root-level *.tpl is a legacy SWPM fallback (still packed by build.sh).
Default: warn and exit 0. With --strict: exit 2.

Usage:
  check-template-layout.py [--strict] [--json] PLUGIN_DIR
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def find_root_tpls(root: Path) -> list[Path]:
    """Return *.tpl directly under root (not under templates/ or acptemplates/)."""
    return sorted(p for p in root.glob("*.tpl") if p.is_file())



IGNORED = re.compile(r"\{\*.*?\*\}|\{literal\}.*?\{/literal\}", re.S)
INCLUDE = re.compile(r"\{include\s+([^{}]+)\}")
ATTRIBUTE = re.compile(r"""(\w+)\s*=\s*("[^"]*"|'[^']*'|[^\s{}'"]+)(?:\s+|$)""")


def implicit_includes(text: str):
    text = IGNORED.sub(lambda m: "\n" * m[0].count("\n"), text)
    for tag in INCLUDE.finditer(text):
        args = tag[1].strip()
        attrs = {}
        while args:
            attr = ATTRIBUTE.match(args)
            if not attr or attr[1] in attrs:
                break
            attrs[attr[1]] = attr[2]
            args = args[attr.end():]
        if args or "application" in attrs:
            continue
        name = attrs.get("file", "").strip("'\"")
        if re.fullmatch(r"[a-zA-Z0-9_-]+", name) and not name.startswith(("shared_", "system_")):
            yield text.count("\n", 0, tag.start()) + 1, name


def check_includes(root: Path, messages: list[str]) -> list[str]:
    """Only diagnose references whose target is known in the same install PIP."""
    package = root / "package.xml"
    if not package.is_file():
        return ["package.xml fehlt"]
    xml = ET.parse(package).getroot()
    default_app = "wcf"
    if xml.findtext("./{*}packageinformation/{*}isapplication", "").strip() == "1":
        default_app = xml.get("name", "").split(".")[-1]
    instructions = xml.findall("./{*}instructions[@type='install']/{*}instruction")
    ref = os.environ.get("WOLTLAB_CORE_REFERENCE") or os.environ.get("WOLTLAB_ROOT")
    skipped = []
    for kind, folder, core_dir in (("template", "templates", "templates"),
                                   ("acpTemplate", "acptemplates", "acp/templates")):
        files = sorted((root / folder).glob("*.tpl"))
        pips = [i for i in instructions if i.get("type") == kind]
        if not files or not pips:
            continue
        if len(pips) != 1 or (pips[0].text or "").strip() not in ("", folder + ".tar"):
            skipped.append(f"{folder}: keine eindeutige Archivzuordnung")
            continue
        app = pips[0].get("application", default_app)
        if app == "wcf":
            continue
        if not re.fullmatch(r"[a-zA-Z0-9_]+", app):
            skipped.append(f"{folder}: keine eindeutige Anwendung")
            continue
        if not ref or not (Path(ref) / core_dir / "header.tpl").is_file():
            skipped.append(f"{folder}: Core-Referenz fehlt oder ist unvollständig")
            continue
        local = {p.stem for p in files}
        core = Path(ref) / core_dir
        for path in files:
            for line, name in implicit_includes(path.read_text(encoding="utf-8")):
                if name not in local or any((core / f"{prefix}{name}.tpl").is_file()
                                            for prefix in ("", "system_")):
                    continue
                messages.append(
                    f"{folder}/{path.name}:{line}: {name}.tpl liegt in {app}, "
                    f"include verwendet wcf. application='{app}' ergänzen."
                )
    return skipped


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check frontend templates live under templates/ (WoltLab layout)"
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit 2 for layout or include warnings",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Machine-readable JSON on stdout",
    )
    parser.add_argument(
        "plugin_dir",
        nargs="?",
        default=".",
        help="Plugin root or temp_edit (default: .)",
    )
    args = parser.parse_args()

    root = Path(args.plugin_dir).resolve()
    if not root.is_dir():
        print(f"Plugin-Verzeichnis nicht gefunden: {root}", file=sys.stderr)
        return 1

    root_tpls = find_root_tpls(root)
    has_templates_dir = (root / "templates").is_dir() and any(
        (root / "templates").glob("*.tpl")
    )

    messages = [
        f"{p.name}: nach templates/ verschieben (WoltLab-Norm)" for p in root_tpls
    ]

    try:
        skipped = check_includes(root, messages)
    except (ET.ParseError, UnicodeError, OSError) as exc:
        print(f"Template-Layout nicht prüfbar: {exc}", file=sys.stderr)
        return 1
    exit_code = 2 if messages and args.strict else 0

    if args.json:
        json.dump(
            {
                "ok": exit_code == 0,
                "tool": {
                    "name": "simple-woltlab-plugin-manager",
                    "component": "check-template-layout.py",
                },
                "source": str(root),
                "canonical": "templates/",
                "has_templates_dir": has_templates_dir,
                "root_tpls": [p.name for p in root_tpls],
                "warnings": messages,
                "include_skipped": skipped,
            },
            sys.stdout,
            indent=2,
            ensure_ascii=False,
        )
        sys.stdout.write("\n")
        return exit_code

    for reason in skipped:
        print(f"INFO: Include-Prüfung übersprungen — {reason}")
    if not messages:
        if has_templates_dir:
            print(f"OK: Frontend-Templates unter templates/ ({root})")
        else:
            print(f"OK: keine Root-*.tpl ({root})")
        return 0

    print(f"=== Template-Layout — {root} ===")
    for msg in messages:
        print(f"  WARN: {msg}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
