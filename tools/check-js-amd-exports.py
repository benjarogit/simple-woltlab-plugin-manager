#!/usr/bin/env python3
"""
WoltLab AMD modules: ACP templates call Module.setup() — compiled JS must export setup.

Detects:
- js/**/*.js with exports.default = { setup } but no exports.setup = setup
- acptemplates/**/*.tpl requiring AMD modules via *.setup() without matching export in JS

Usage:
  check-js-amd-exports.py PLUGIN_DIR
  check-js-amd-exports.py --prefix MyApp PLUGIN_DIR   # optional: only modules under MyApp/
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

DEFAULT_EXPORT_SETUP = re.compile(r"exports\.default\s*=\s*\{\s*setup\s*\}")
NAMED_EXPORT_SETUP = re.compile(r"exports\.setup\s*=\s*setup\b")
# Any AMD id: FirstSegment/rest… (WoltLab app JS namespace)
REQUIRE_MODULE = re.compile(r'''require\s*\(\s*\[\s*["']([A-Za-z][A-Za-z0-9_]*/[^"']+)["']\s*\]''')


def woltlab_module_to_js_path(module_id: str) -> str:
    """MyApp/Acp/Link/AddFormInit -> js/MyApp/Acp/Link/AddFormInit.js"""
    return f"js/{module_id}.js"


def module_require_style(root: Path, module_id: str) -> str:
    """Return named/default/both/none from the consumer's template usage."""
    uses_named = False
    uses_default = False
    sources: list[str] = []
    acp = root / "acptemplates"
    if acp.is_dir():
        for path in acp.rglob("*.tpl"):
            sources.append(path.read_text(encoding="utf-8", errors="replace"))
    tl = root / "templateListener.xml"
    if tl.is_file():
        sources.append(tl.read_text(encoding="utf-8", errors="replace"))

    escaped = re.escape(module_id)
    # Only literal single-module callbacks are supported; do not borrow calls
    # from a later require or from an unrelated callback parameter.
    callback = re.compile(
        rf'''require\s*\(\s*\[\s*["']{escaped}["']\s*\]\s*,\s*'''
        r'(?:function(?:\s+[A-Za-z_$][\w$]*)?\s*\(\s*(?P<function_alias>[A-Za-z_$][\w$]*)\s*\)'
        r'|\(\s*(?P<arrow_alias>[A-Za-z_$][\w$]*)\s*\)\s*=>'
        r'|(?P<bare_alias>[A-Za-z_$][\w$]*)\s*=>)\s*\{'
    )
    literals = re.compile(r'''"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|/\*[\s\S]*?\*/|//[^\n]*''')
    for text in sources:
        for match in callback.finditer(text):
            alias = next(value for value in match.groupdict().values() if value is not None)
            # Mask literals/comments before balancing braces, preserving offsets.
            tail = literals.sub(lambda token: ' ' * len(token.group()), text[match.end():])
            depth = 1
            end = None
            for index, character in enumerate(tail):
                if character == '{':
                    depth += 1
                elif character == '}':
                    depth -= 1
                    if depth == 0:
                        end = index
                        break
            if end is None:
                continue
            body = tail[:end]
            reference = r'(?<![\w$])' + re.escape(alias)
            if re.search(reference + r'\.default\.setup\s*\(', body):
                uses_default = True
            if re.search(reference + r'\.setup\s*\(', body):
                uses_named = True
    if uses_named and uses_default:
        return "both"
    if uses_named:
        return "named"
    if uses_default:
        return "default"
    return "none"


def scan_js_file(path: Path, require_style: str = "none") -> str | None:
    text = path.read_text(encoding="utf-8", errors="replace")
    has_default = bool(DEFAULT_EXPORT_SETUP.search(text))
    has_named = bool(NAMED_EXPORT_SETUP.search(text))
    if require_style in ("named", "both") and not has_named:
        if has_default:
            return "ACP requires Module.setup() but JS only has exports.default={setup}"
        return "missing exports.setup=setup (ACP require uses Module.setup)"
    if require_style in ("default", "both") and not has_default:
        return "ACP requires Module.default.setup() but JS has no default setup export"
    if require_style == "none" and has_default and not has_named:
        return "only exports.default={setup}, missing exports.setup=setup (prefer export { setup })"
    return None


def collect_modules(root: Path, prefix: str | None) -> set[str]:
    modules: set[str] = set()
    for base in [root / "acptemplates", root / "templateListener.xml"]:
        if base.is_file():
            texts = [base.read_text(encoding="utf-8", errors="replace")]
        elif base.is_dir():
            texts = [p.read_text(encoding="utf-8", errors="replace") for p in base.rglob("*.tpl")]
        else:
            continue
        for text in texts:
            for m in REQUIRE_MODULE.findall(text):
                if prefix and not m.startswith(prefix + "/"):
                    continue
                # Only modules that map to an existing js/ tree segment (or any if js missing)
                modules.add(m)
    return modules


def wcf_directory(source: Path) -> Path:
    explicit_wcf = source / "files_wcf"
    return explicit_wcf if explicit_wcf.is_dir() else source


def shipped_wcf_directories(root: Path, manifest: Path | None) -> tuple[Path, ...]:
    if manifest is None:
        return ()
    path = Path(__file__).resolve().parent / "check-language-pip-keys.py"
    spec = importlib.util.spec_from_file_location("swpm_amd_family_sources", path)
    family = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = family
    spec.loader.exec_module(family)
    dependencies = family.required_family_sources(root, manifest)
    pip = family.load_tool("swpm_amd_pips", "check-pip-sources.py")

    directories = []
    for source in dependencies:
        xml = source / "package.xml"
        package = ET.parse(xml).getroot()
        application_value = package.findtext("./{*}packageinformation/{*}isapplication", default="0")
        is_application = int(application_value.strip() or "0") != 0
        default_application = None if is_application else "wcf"
        _, instructions = pip.parse_package_xml(xml)
        for instruction in instructions:
            if instruction.group != "install" or instruction.pip_type != "file":
                continue
            if (instruction.application or default_application) != "wcf":
                continue
            archive = instruction.value or "files.tar"
            if archive == "files_wcf.tar":
                directories.append(wcf_directory(source))
            elif archive == "files.tar":
                directories.append(source / "files")
    return tuple(directories)


def module_path(directories: tuple[Path, ...], relative: str) -> Path | None:
    for directory in directories:
        candidate = directory / relative
        if directory.is_symlink():
            continue
        if candidate.resolve().is_relative_to(directory.resolve()) and candidate.is_file():
            return candidate
    return None


def scan_templates(root: Path, prefix: str | None = None, manifest: Path | None = None) -> list[str]:
    issues: list[str] = []
    sources = (wcf_directory(root), root / "files", *shipped_wcf_directories(root, manifest))
    for module_id in sorted(collect_modules(root, prefix)):
        js_rel = woltlab_module_to_js_path(module_id)
        js_path = module_path(sources, js_rel)
        style = module_require_style(root, module_id)
        if style == "none":
            continue
        if js_path is None:
            issues.append(f"missing {js_rel} (required as {module_id})")
            continue
        js_issue = scan_js_file(js_path, style)
        if js_issue:
            issues.append(f"{js_rel}: {js_issue}")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Check AMD named exports for ACP require().setup()")
    parser.add_argument(
        "--prefix",
        default=None,
        help="Optional AMD namespace prefix (e.g. MyApp); default: all require([\"Prefix/…\"]) modules",
    )
    parser.add_argument("plugin_dir", type=Path)
    parser.add_argument("--manifest", type=Path, help="Explicit family manifest; otherwise SWPM_FAMILY_MANIFEST")
    args = parser.parse_args()

    root = args.plugin_dir.resolve()
    if not root.is_dir():
        print(f"Not a directory: {root}", file=sys.stderr)
        return 2

    manifest = args.manifest
    if manifest is None:
        configured = os.environ.get("SWPM_FAMILY_MANIFEST") or os.environ.get("WOLTLAB_FAMILY_MANIFEST")
        if configured:
            manifest = Path(configured)
    try:
        issues = scan_templates(root, args.prefix, manifest)
    except (OSError, ValueError, ImportError, ET.ParseError) as error:
        print(f"AMD export check could not run: {error}", file=sys.stderr)
        return 2

    if issues:
        for issue in issues:
            print(issue)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
