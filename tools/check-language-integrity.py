#!/usr/bin/env python3
"""
Validate structural integrity of language/*.xml files:

1. Invalid attributes on <item> — WoltLab's language.xsd allows ONLY `name`.
   A `variant="informal"` attribute does not exist in WoltLab; on import the
   attribute is ignored and duplicate names silently overwrite each other
   (last one wins). Formal/informal German belongs INSIDE the value:
   {if LANGUAGE_USE_INFORMAL_VARIANT}du{else}Sie{/if}
2. Duplicate item names within one file — non-deterministic install result.
3. Template scripting ({if ...}) inside the wcf.global category — the
   wcf.global category does not support template scripting.
4. Nested {lang} calls within imported item values.

Usage: python3 check-language-integrity.py [plugin_dir]
Output: one issue per line: <file>:<line>:<message>  (empty = clean)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from xml.parsers import expat


LANG_TAG = re.compile(r"\{/?lang(?:\s|\})")


def check_file(path: Path) -> list[str]:
    """Collect diagnostics at the opening item line, even for multiline CDATA."""
    issues: list[str] = []
    seen: dict[str, int] = {}
    parser = expat.ParserCreate(namespace_separator="|")
    category = ""
    value: list[str] | None = None
    name = ""
    line = 0

    def start(tag: str, attrs: dict[str, str]) -> None:
        nonlocal category, value, name, line
        tag = tag.rsplit("|", 1)[-1]
        if tag == "category":
            category = attrs.get("name", "")
        if tag != "item":
            return

        line = parser.CurrentLineNumber
        name = attrs.get("name", "")
        if not name:
            issues.append(f"{path}:{line}:Fehlender Name für <item>")
        for attribute in sorted(attrs.keys() - {"name"}):
            issues.append(
                f"{path}:{line}:Ungültiges Attribut '{attribute}' auf <item name=\"{name}\"> "
                "— language.xsd erlaubt nur 'name'"
            )
        if name in seen:
            issues.append(f"{path}:{line}:Doppelter Key '{name}' (erste Definition Zeile {seen[name]})")
        else:
            seen[name] = line
        # A deletion has no category and no translatable value.
        value = [] if category else None

    def text(data: str) -> None:
        if value is not None:
            value.append(data)

    def end(tag: str) -> None:
        nonlocal category, value
        tag = tag.rsplit("|", 1)[-1]
        if tag == "category":
            category = ""
        if tag == "item" and value is not None:
            # Match the order in WoltLab's TemplateScriptingCompiler.
            content = re.sub(r"\{literal\}.*?\{/literal\}", " ", "".join(value), flags=re.S)
            content = re.sub(r"\{\*.*?\*\}", "", content, flags=re.S)
            if category == "wcf.global" and re.search(r"\{if\s", content):
                issues.append(f"{path}:{line}:Template-Scripting in wcf.global ('{name}') — dort nicht unterstützt")
            if LANG_TAG.search(content):
                issues.append(f"{path}:{line}:Kein {{lang}} im Sprachwert '{name}'. "
                              "Text direkt angeben oder als Variable übergeben.")
            value = None

    def reject_doctype(*_args) -> None:
        raise ValueError("DOCTYPE in Sprachdatei nicht unterstützt")

    parser.StartDoctypeDeclHandler = reject_doctype
    parser.StartElementHandler = start
    parser.CharacterDataHandler = text
    parser.EndElementHandler = end
    try:
        with path.open("rb") as source:
            parser.ParseFile(source)
    except (OSError, expat.ExpatError, ValueError, LookupError) as error:
        issues.append(f"{path}:{parser.CurrentLineNumber}:Sprach-XML nicht lesbar ({error})")
    return issues


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    lang_dir = root / "language"
    if not lang_dir.is_dir():
        return 0
    issues: list[str] = []
    for xml in sorted(lang_dir.glob("*.xml")):
        issues.extend(check_file(xml))
    for issue in issues:
        print(issue)
    return 0


if __name__ == "__main__":
    sys.exit(main())
