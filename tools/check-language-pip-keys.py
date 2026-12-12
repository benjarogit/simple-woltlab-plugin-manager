#!/usr/bin/env python3
"""Prüft, ob implizite PIP-Sprachkeys in den Sprachdateien definiert sind.

Hintergrund (Praxis-Befund 2026-07-16):
- userGroupOption.xml, option.xml und acpMenu.xml erzeugen Sprachkeys implizit
  aus den name-Attributen (wcf.acp.group.option.<name>,
  wcf.acp.group.option.category.<name>, wcf.acp.option.<name>,
  wcf.acp.option.category.<name>, ACP-Menüpunkt-Namen).
- Diese Keys tauchen nirgends im Plugin-Code auf — check-language-keys.py
  (Code-Nutzung) kann sie deshalb nicht finden.
- Fehlt ein Key, zeigt das ACP den rohen Key an (z. B.
  "wcf.acp.group.option.category.admin.myaddon" als Tab-Titel in den
  Gruppenrechten) — sichtbarer Defekt, fällt im Store-Review auf.

Geprüft werden nur Kategorien/Optionen, die das Plugin selbst deklariert.
Mit explizitem Familienmanifest können passende Sprachkeys aus tatsächlich
erforderlichen, transitiven Paketen stammen. Optionale Geschwister und nicht
per Install-PIP ausgelieferte Sprachdateien sind keine garantierten Quellen.
Der Verbraucher behält seine eigenen Zielsprachen; eine mehrsprachige Basis
erzwingt keine weiteren Übersetzungen für ein einsprachiges Zusatzpaket.
Hinweis: Wer eine bereits im Core existierende Options-Kategorie erneut
deklariert, bekommt einen False Positive — Kategorien gehören nur in die XML,
wenn das Plugin sie anlegt.

Ausgabe: <pip-datei>:<key>:fehlt-in:<sprachdateien>
Exit 0 = sauber, 1 = Funde.

Usage:
  check-language-pip-keys.py PLUGIN_DIR
  check-language-pip-keys.py --count PLUGIN_DIR
  check-language-pip-keys.py --manifest FAMILY.json PLUGIN_DIR
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET


def local_tag(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def defined_language_keys(root: Path, files: list[Path] | None = None) -> dict[Path, set[str]]:
    """Alle <item name="…">-Keys je Basis-Sprachdatei (language/*.xml)."""
    result: dict[Path, set[str]] = {}
    if files is None:
        files = list((root / "language").glob("*.xml"))
        if (root / "language.xml").is_file():
            files.append(root / "language.xml")
    for xml in sorted(files):
        language = ET.parse(xml).getroot()
        for deletion in language.findall("./{*}delete"):
            language.remove(deletion)
        keys = {
            el.get("name")
            for el in language.iter()
            if local_tag(el.tag) == "item" and el.get("name")
        }
        result[xml] = keys
    return result


def load_tool(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def required_family_sources(root: Path, manifest: Path | None) -> tuple[Path, ...]:
    """Use the authoritative family graph; optional siblings never supply keys."""
    if manifest is None:
        return ()
    family = load_tool("swpm_language_family", "check-family-deps.py")
    result, errors = family.build_family(manifest.resolve())
    if errors or not result.get("ok"):
        raise ValueError("Ungültige Paketfamilie: " + "; ".join(errors))
    xml = family.find_package_xml(root)
    if xml is None:
        raise ValueError("package.xml des geprüften Pakets fehlt")
    metadata = family.read_package_meta(xml)
    packages = {package["id"]: package for package in result["packages"]}
    current = packages.get(metadata["id"])
    if current is None or Path(current["xml"]).resolve() != xml.resolve():
        raise ValueError("Geprüftes Paket gehört nicht zum angegebenen Familienmanifest")
    seen = {metadata["id"]}
    pending = [dependency for dependency, _ in current["requires"] if dependency in packages]
    sources = []
    while pending:
        identifier = pending.pop()
        if identifier in seen:
            continue
        seen.add(identifier)
        package = packages[identifier]
        sources.append(Path(package["xml"]).resolve().parent)
        pending.extend(dependency for dependency, _ in package["requires"] if dependency in packages)
    return tuple(sources)


def shipped_language_payloads(root: Path) -> dict[Path, set[str]]:
    """Only install-declared language payloads are guaranteed for a dependency.

    Reuse the PIP parser. LanguagePackageInstallationPlugin supports the usual
    language/*.xml default and explicit filename/wildcard instructions.
    """
    pip = load_tool("swpm_language_pips", "check-pip-sources.py")
    _, instructions = pip.parse_package_xml(root / "package.xml")
    files: dict[Path, set[str]] = {}
    for instruction in instructions:
        if instruction.group != "install" or instruction.pip_type != "language":
            continue
        pattern = instruction.value or "language/*.xml"
        if Path(pattern).is_absolute() or ".." in Path(pattern).parts:
            raise ValueError(f"Sprach-PIP verlässt den Paketbaum: {pattern}")
        instruction_targets: dict[str, Path] = {}
        for filename in sorted(root.glob(pattern)):
            if filename.is_file():
                resolved = filename.resolve()
                if not resolved.is_relative_to(root.resolve()):
                    raise ValueError(f"Sprach-PIP verweist außerhalb des Paketbaums: {filename}")
                # The native PIP uses a single-file override when supplied.
                # Wildcard instructions derive each destination from the filename.
                code = instruction.language_code if "*" not in pattern else None
                if code is None:
                    match = re.search(r"([a-z-]+)\.xml$", filename.name, re.IGNORECASE)
                    if match is None:
                        raise ValueError(f"Sprachcode der PIP-Datei fehlt: {filename}")
                    code = match.group(1)
                code = code.lower()
                if code in instruction_targets:
                    first = instruction_targets[code].relative_to(root)
                    second = filename.relative_to(root)
                    raise ValueError(f"Mehrdeutiges Sprach-PIP-Ziel {code}: {first}, {second}")
                instruction_targets[code] = filename
        for code, filename in instruction_targets.items():
            files.setdefault(filename, set()).add(code)
    return files


def language_code(filename: Path) -> str:
    return (ET.parse(filename).getroot().get("languagecode") or filename.stem).lower()


def language_catalogues(root: Path, dependencies: tuple[Path, ...]) -> dict[str, set[str]]:
    """Join matching language codes, never EN text into a missing DE phrase."""
    own_keys = defined_language_keys(root)
    requested_codes = {language_code(filename) for filename in own_keys}
    catalogues: dict[str, set[str]] = {}
    for source in (root, *dependencies):
        if dependencies:
            destinations = shipped_language_payloads(source)
            keys_by_file = defined_language_keys(source, list(destinations))
            if source == root:
                requested_codes = set().union(*destinations.values())
        else:
            keys_by_file = own_keys
            destinations = {file: {language_code(file)} for file in keys_by_file}
        for filename, keys in keys_by_file.items():
            # Preserve the consumer's locale set. A multilingual base must not
            # suddenly require a standalone EN-only add-on to translate DE/FR.
            for code in destinations[filename]:
                if not requested_codes or code in requested_codes:
                    catalogues.setdefault(code, set()).update(keys)
    return catalogues


def shared_language_owners(root: Path, dependencies: tuple[Path, ...]) -> dict[tuple[str, str], set[str]]:
    """Find separate packages that ship the same language item on install."""
    owners: dict[tuple[str, str], set[str]] = {}
    if not dependencies:
        return owners
    for package in (root, *dependencies):
        identifier = ET.parse(package / "package.xml").getroot().attrib["name"]
        payloads = shipped_language_payloads(package)
        for filename, keys in defined_language_keys(package, list(payloads)).items():
            for code in payloads[filename]:
                for key in keys:
                    owners.setdefault((code, key), set()).add(identifier)
    return {entry: packages for entry, packages in owners.items() if len(packages) > 1}


def under_delete(el: ET.Element, parent_map: dict[ET.Element, ET.Element]) -> bool:
    """True, wenn das Element unter einem <delete>-Vorfahren liegt (keine ACP-Phrasen nötig)."""
    parent = parent_map.get(el)
    while parent is not None:
        if local_tag(parent.tag) == "delete":
            return True
        parent = parent_map.get(parent)
    return False


def parent_map(root: ET.Element) -> dict[ET.Element, ET.Element]:
    """ElementTree hat keine parent-API — Parent-Map einmalig bauen."""
    mapping: dict[ET.Element, ET.Element] = {}
    for parent in root.iter():
        for child in parent:
            mapping[child] = parent
    return mapping


def required_keys(root: Path) -> list[tuple[Path, str, str]]:
    """(pip-datei, key, art) aller implizit erzeugten Sprachkeys."""
    required: list[tuple[Path, str, str]] = []

    def collect(path: Path, category_prefix: str, option_prefix: str, what: str) -> None:
        if not path.is_file():
            return
        try:
            tree = ET.parse(path)
        except ET.ParseError:
            return
        xml_root = tree.getroot()
        parents = parent_map(xml_root)
        for el in xml_root.iter():
            if under_delete(el, parents):
                continue
            tag = local_tag(el.tag)
            name = el.get("name") or ""
            if not name:
                continue
            if tag == "category":
                required.append((path, f"{category_prefix}{name}", f"{what}-Kategorie"))
            elif tag == "option":
                required.append((path, f"{option_prefix}{name}", what))

    collect(
        root / "userGroupOption.xml",
        "wcf.acp.group.option.category.", "wcf.acp.group.option.", "Gruppenrecht",
    )
    collect(
        root / "option.xml",
        "wcf.acp.option.category.", "wcf.acp.option.", "Option",
    )

    acp_menu = root / "acpMenu.xml"
    if acp_menu.is_file():
        try:
            for el in ET.parse(acp_menu).getroot().iter():
                if local_tag(el.tag) == "acpmenuitem" and el.get("name"):
                    required.append((acp_menu, el.get("name"), "ACP-Menüpunkt"))
        except ET.ParseError:
            pass

    return required


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Implizite PIP-Sprachkeys gegen language/*.xml prüfen"
    )
    parser.add_argument("plugin_dir", type=Path)
    parser.add_argument("--count", action="store_true")
    parser.add_argument("--manifest", type=Path, help="Explizites Paketfamilienmanifest (sonst SWPM_FAMILY_MANIFEST)")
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
        dependencies = required_family_sources(root, manifest)
        lang_keys = language_catalogues(root, dependencies)
        shared_keys = shared_language_owners(root, dependencies)
    except (OSError, ValueError, ET.ParseError, ImportError) as error:
        print(f"PIP-Sprachprüfung nicht ausführbar: {error}", file=sys.stderr)
        return 2

    total = len(shared_keys)
    if not args.count:
        for (code, key), owners in sorted(shared_keys.items()):
            print(f"{code}:{key}: Mehrfach importiert von {', '.join(sorted(owners))}")
    for pip_path, key, what in required_keys(root):
        missing_in = sorted(
            code for code, keys in lang_keys.items() if key not in keys
        )
        if not lang_keys:
            missing_in = ["keine garantierte Sprachdatei vorhanden"]
        if not missing_in:
            continue
        total += 1
        if not args.count:
            rel = pip_path.relative_to(root) if pip_path.is_relative_to(root) else pip_path
            print(
                f"{rel}:{key}:{what} fehlt in {', '.join(missing_in)} — "
                "ACP zeigt sonst den rohen Sprachkey an"
            )

    if args.count:
        print(total)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
