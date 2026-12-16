#!/usr/bin/env python3
"""Fail if the installable package ships PIP archives that package.xml does not
request, contains OS metadata, or includes leftover demo templates.

Root cause this catches: reusing a build slot (e.g. basis-plugin/) leaves an old
templates.tar on disk; build.sh used to ``cp *.tar`` into the final archive even
when the current package has no ``<instruction type="template">``.

Usage:
  check-package-pip-archives.py PACKAGE_DIR
  check-package-pip-archives.py --archive path/to/pkg_v1.0.0.tar.gz

PACKAGE_DIR = unpacked package root (package.xml + *.tar). Exit 0 OK, 2 fail.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

# Default archive names when the instruction body is empty (WoltLab convention).
EMPTY_BODY_DEFAULTS = {
    "file": "files.tar",
    "template": "templates.tar",
    "acpTemplate": "acptemplates.tar",
    "style": "style.tar",
}

# Known scaffolding from WoltLab / demo packages — must not appear in other products.
DEMO_TEMPLATE_RE = re.compile(
    r"(^|/)(__wscDemo|wscDemoExtend|wscDemo|demoRequest\.tpl)",
    re.IGNORECASE,
)


def local_tag(elem: ET.Element) -> str:
    return elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag


def package_id(pkg_xml: Path) -> str:
    root = ET.parse(pkg_xml).getroot()
    return (root.attrib.get("name") or "").strip()


def expected_archives(pkg_xml: Path) -> set[str]:
    """Archive filenames referenced by install/update file/template/acpTemplate/style PIPs."""
    root = ET.parse(pkg_xml).getroot()
    out: set[str] = set()
    for node in root.iter():
        if local_tag(node) != "instruction":
            continue
        pip = (node.attrib.get("type") or "").strip()
        if pip not in EMPTY_BODY_DEFAULTS:
            continue
        body = (node.text or "").strip()
        app = (node.attrib.get("application") or "").strip()
        if body:
            out.add(body)
            continue
        if pip == "file" and app == "wcf":
            out.add("files_wcf.tar")
        else:
            out.add(EMPTY_BODY_DEFAULTS[pip])
    return out


def list_root_archives(dir_path: Path) -> set[str]:
    """PIP archives at package root (.tar / .tgz / style.tar.gz) — not the outer product .tar.gz."""
    names: set[str] = set()
    for p in dir_path.iterdir():
        if not p.is_file():
            continue
        name = p.name
        if name.endswith(".tar.gz") and name != "style.tar.gz":
            continue
        if name.endswith(".tar") or name.endswith(".tgz") or name == "style.tar.gz":
            names.add(name)
    return names


def is_system_metadata(name: str) -> bool:
    return any(part.casefold() in {".ds_store", "__macosx", "thumbs.db", "desktop.ini"}
               or part.startswith("._") for part in Path(name).parts)


def check_dir(package_dir: Path) -> list[str]:
    errors: list[str] = []
    pkg_xml = package_dir / "package.xml"
    if not pkg_xml.is_file():
        return [f"package.xml fehlt in {package_dir}"]

    pid = package_id(pkg_xml)
    expected = expected_archives(pkg_xml)
    present = list_root_archives(package_dir)

    for name in sorted(present - expected):
        errors.append(
            f"Überflüssiges Archiv im Paket-Root (nicht in package.xml): {name} "
            f"— typisch: Rest aus anderem Plugin im gleichen Build-Slot"
        )
    for name in sorted(expected - present):
        errors.append(f"In package.xml referenziert, fehlt aber im Paket: {name}")

    for path in sorted(package_dir.rglob("*")):
        if is_system_metadata(path.name):
            errors.append(f"Systemdatei im Paket: {path.relative_to(package_dir)}")

    for name in sorted(present & expected):
        check_demo = name == "templates.tar" and ".demo" not in pid.lower()
        try:
            with tarfile.open(package_dir / name, "r:*") as archive:
                for member in archive:
                    if is_system_metadata(member.name):
                        errors.append(f"Systemdatei in {name}: {member.name}")
                    if check_demo and member.isfile() and DEMO_TEMPLATE_RE.search(member.name):
                        errors.append(
                            f"Demo-/Scaffold-Template in templates.tar: {member.name} "
                            f"(Paket {pid} — fremder Rest, Store: keine überflüssigen Dateien)"
                        )
        except (tarfile.TarError, OSError, EOFError) as error:
            errors.append(f"Archiv {name} nicht lesbar: {error}")
    return errors


def check_outer_archive(archive: Path) -> list[str]:
    with tempfile.TemporaryDirectory(prefix="swpm-pip-arch-") as tmp:
        dest = Path(tmp)
        with tarfile.open(archive, "r:*") as tf:
            tf.extractall(dest)
        if (dest / "package.xml").is_file():
            return check_dir(dest)
        subs = [p for p in dest.iterdir() if p.is_dir()]
        if len(subs) == 1 and (subs[0] / "package.xml").is_file():
            return check_dir(subs[0])
        return [f"package.xml nicht gefunden in {archive}"]


def registration_sources(block: ET.Element) -> set[tuple[str, str]]:
    sources = set()
    for node in block:
        kind = node.get("type")
        if local_tag(node) == "instruction" and kind in ("option", "objectType"):
            sources.add((kind, (node.text or "").strip() or f"{kind}.xml"))
    return sources


def archive_registrations(path: Path, expected_hash: str | None = None):
    """Read declared install sources directly from the same file that was hashed."""
    with path.open("rb") as stream:
        if expected_hash is not None:
            digest = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
            if digest.hexdigest() != expected_hash.lower():
                raise ValueError("SHA-256 des Ausgangsarchivs stimmt nicht überein")
            stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r:*") as archive:
            files = {}
            for member in archive:
                if member.isdir():
                    continue
                name = member.name.removeprefix("./")
                if name in files:
                    raise ValueError(f"Doppelter Archiveintrag: {name}")
                files[name] = member

            def read(name):
                if name not in files or not files[name].isfile():
                    raise ValueError(f"Reguläre Datei fehlt im Paket: {name}")
                return archive.extractfile(files[name]).read()

            root = ET.fromstring(read("package.xml"))
            identity = (root.get("name") or "").strip()
            version = (root.findtext("./{*}packageinformation/{*}version") or "").strip()
            if local_tag(root) != "package" or not identity or not version:
                raise ValueError("Paketkennung oder Version fehlt")
            blocks = root.findall("./{*}instructions")
            install = [block for block in blocks if block.get("type") == "install"]
            if len(install) != 1:
                raise ValueError("Genau ein Installationsblock erforderlich")
            sources = {key: read(key[1]) for key in registration_sources(install[0])}
            return identity, version, sources, blocks


def check_update(archive: Path, baseline: Path, digest: str) -> list[str]:
    old_id, version, old, _ = archive_registrations(baseline, digest)
    new_id, _, new, blocks = archive_registrations(archive)
    if old_id != new_id:
        raise ValueError("Abweichende Paketkennung im Ausgangsarchiv")
    # PackageArchive indexes by fromversion, then uses the first matching block.
    updates = {node.get("fromversion"): node for node in blocks if node.get("type") == "update"}
    for pattern, block in updates.items():
        if not pattern or pattern == "*":
            continue
        if re.fullmatch(re.escape(pattern).replace(r"\*", ".*"), version, re.IGNORECASE):
            break
    else:
        raise ValueError(f"Kein passender Updateblock mit fromversion für {version}")
    covered = registration_sources(block)
    scripted = any(node.get("type") in ("script", "sql") for node in block)
    errors = []
    for key in sorted(old.keys() | new.keys()):
        if old.get(key) == new.get(key):
            continue
        kind, name = key
        if key not in new:
            errors.append(f"{kind}: entfernte Quelle {name} manuell prüfen")
        elif key not in covered:
            reason = "Skriptmigration manuell prüfen" if scripted else "Updateanweisung fehlt"
            errors.append(f"{kind}: {name} geändert seit {version}. {reason}")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", type=Path, help="Paket-Root oder fertiges .tar.gz")
    ap.add_argument(
        "--archive",
        action="store_true",
        help="path ist ein fertiges .tar.gz/.tar (sonst Verzeichnis)",
    )
    ap.add_argument("--baseline", type=Path, help="Ausgangsarchiv zum Vergleich von option und objectType")
    ap.add_argument("--baseline-sha256", help="Erwartete SHA-256 des Ausgangsarchivs")
    args = ap.parse_args()
    if (args.baseline is None) != (args.baseline_sha256 is None):
        ap.error("--baseline und --baseline-sha256 gemeinsam angeben")
    path: Path = args.path
    if not path.exists():
        print(f"Pfad nicht gefunden: {path}", file=sys.stderr)
        return 1

    as_archive = args.archive or path.name.endswith((".tar.gz", ".tgz"))
    if args.baseline and not as_archive:
        ap.error("--baseline erfordert ein fertiges Paketarchiv")
    try:
        errors = check_outer_archive(path) if as_archive else check_dir(path)
        if args.baseline:
            errors.extend(check_update(path, args.baseline, args.baseline_sha256))
    except (OSError, EOFError, ValueError, tarfile.TarError, ET.ParseError) as exc:
        errors = [str(exc)]

    if errors:
        print("check-package-pip-archives: FEHLER")
        for e in errors:
            print(f"  - {e}")
        return 2
    print("check-package-pip-archives: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
