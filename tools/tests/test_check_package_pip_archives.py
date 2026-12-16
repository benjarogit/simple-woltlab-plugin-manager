#!/usr/bin/env python3
"""Unit tests for check-package-pip-archives.py (stdlib unittest)."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
HYPHEN = TOOLS / "check-package-pip-archives.py"


def _load_mod():
    spec = importlib.util.spec_from_file_location("check_package_pip_archives", HYPHEN)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["check_package_pip_archives"] = mod
    spec.loader.exec_module(mod)
    return mod


mod = _load_mod()


def _write_pkg(dir_path: Path, instructions: str) -> Path:
    pkg = dir_path / "package.xml"
    pkg.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<package name="com.vendor.test" xmlns="http://www.woltlab.com">
  <packageinformation>
    <version>1.0.0</version>
  </packageinformation>
  <instructions type="install">
    {instructions}
  </instructions>
</package>
""",
        encoding="utf-8",
    )
    return pkg


class ExpectedArchivesTests(unittest.TestCase):
    def test_empty_body_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pkg = _write_pkg(
                root,
                '<instruction type="file" />\n'
                '<instruction type="template" />\n'
                '<instruction type="acpTemplate" />',
            )
            self.assertEqual(
                mod.expected_archives(pkg),
                {"files.tar", "templates.tar", "acptemplates.tar"},
            )

    def test_explicit_body_and_wcf_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pkg = _write_pkg(
                root,
                '<instruction type="file">custom-files.tar</instruction>\n'
                '<instruction type="file" application="wcf" />',
            )
            self.assertEqual(
                mod.expected_archives(pkg),
                {"custom-files.tar", "files_wcf.tar"},
            )

    def test_list_root_archives_ignores_product_tarball(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "files.tar").write_bytes(b"x")
            (root / "com.vendor.test_v1.0.0.tar.gz").write_bytes(b"y")
            (root / "style.tar.gz").write_bytes(b"z")
            self.assertEqual(
                mod.list_root_archives(root),
                {"files.tar", "style.tar.gz"},
            )


class PackageContentsTests(unittest.TestCase):
    def test_unreadable_payload_and_demo_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_pkg(root, '<instruction type="template" />')
            payload = root / "templates.tar"
            payload.write_bytes(b"not an archive")
            self.assertIn("templates.tar", mod.check_dir(root)[0])
            with tarfile.open(payload, "w") as archive:
                archive.addfile(tarfile.TarInfo("demoRequest.tpl"))
            self.assertIn("demoRequest.tpl", mod.check_dir(root)[0])
            _write_pkg(root, "")
            self.assertIn("templates.tar", mod.check_dir(root)[0])

    def test_build_directory_and_finished_archive(self):
        for payload, name, accepted in (
            (None, "language/.DS_Store", False),
            ("files.tar", "./images/Thumbs.db", False),
            ("custom.tar", "__MACOSX/icons/file.png", False),
            ("files_wcf.tar", "js/._main.js", False),
            ("style.tgz", "images/DESKTOP.INI", False),
            ("files.tar", "config/.htaccess", True),
            ("files.tar", "images/thumbs.db.png", True),
        ):
            with self.subTest(payload=payload, name=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "package"
                root.mkdir()
                if payload is None:
                    _write_pkg(root, "")
                    (root / name).parent.mkdir()
                    (root / name).touch()
                else:
                    pip = "style" if payload == "style.tgz" else "file"
                    _write_pkg(root, f'<instruction type="{pip}">{payload}</instruction>')
                    mode = "w:gz" if pip == "style" else "w"
                    with tarfile.open(root / payload, mode) as archive:
                        archive.addfile(tarfile.TarInfo(name))
                package = Path(tmp) / "package.tar.gz"
                with tarfile.open(package, "w:gz") as archive:
                    archive.add(root, arcname=".")
                for args in ([root], ["--archive", package]):
                    with self.subTest(mode=str(args[0])):
                        result = subprocess.run([sys.executable, HYPHEN, *args], capture_output=True, text=True)
                        self.assertEqual(result.returncode, 0 if accepted else 2, result.stdout + result.stderr)
                        if not accepted:
                            self.assertIn(name, result.stdout)
                            if payload:
                                self.assertIn(payload, result.stdout)


class UpdateArchiveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.old = self.package("old", value="old")

    def package(self, name, *, value="new", steps=None, identifier="com.vendor.test",
                version="1.0.0", source="1.0.0", omit=None):
        install = '<instruction type="option"/><instruction type="objectType">types.xml</instruction>'
        update = "" if steps is None else (
            f'<instructions type="update" fromversion="{source}">{steps}</instructions>')
        xml = (f'<package name="{identifier}" xmlns="http://www.woltlab.com">'
               f'<packageinformation><version>{version}</version></packageinformation>'
               f'<instructions type="install">{install}</instructions>{update}</package>')
        path = self.root / (name + ".tar.gz")
        with tarfile.open(path, "w:gz") as archive:
            for key, text in [("package.xml", xml), ("option.xml", f"<data>{value}</data>"),
                              ("types.xml", f"<data>{value}</data>")]:
                if key != omit:
                    member = tarfile.TarInfo(key)
                    member.size = len(text.encode())
                    archive.addfile(member, io.BytesIO(text.encode()))
        return path

    def check(self, new, old=None, digest=None):
        old = old or self.old
        return subprocess.run(
            [sys.executable, "-B", HYPHEN, "--archive", new, "--baseline", old,
             "--baseline-sha256", digest or hashlib.sha256(old.read_bytes()).hexdigest()],
            capture_output=True, text=True)

    def test_same_version_different_payloads(self):
        new = self.package("update", version="1.0.1", steps="<void/>")
        missing = self.check(new)
        self.assertEqual(missing.returncode, 2)
        for key in ("types.xml", "option.xml"):
            self.assertIn(key, missing.stdout)
        self.assertEqual(self.check(new, self.package("current")).returncode, 0)
        self.assertEqual(subprocess.run([sys.executable, HYPHEN, "--archive", new],
                                        capture_output=True).returncode, 0)

    def test_matching_steps_and_manual_review(self):
        steps = '<instruction type="option"/><instruction type="objectType">types.xml</instruction>'
        new = self.package("full", version="1.0.1", steps=steps, source="1.0.*")
        self.assertEqual(self.check(new).returncode, 0)
        partial = self.package("partial", version="1.0.1", steps='<instruction type="option"/>')
        result = self.check(partial)
        self.assertIn("types.xml", result.stdout)
        self.assertNotIn("option.xml", result.stdout)
        script = self.package("script", version="1.0.1", steps='<instruction type="script">update.php</instruction>')
        self.assertIn("manuell", self.check(script).stdout)

    def test_invalid_baseline_and_wrong_route(self):
        new = self.package("update", version="1.0.1", steps="<void/>")
        for old, digest, text in [
            (self.old, "0" * 64, "SHA-256"),
            (self.package("other", identifier="com.vendor.other"), None, "Paketkennung"),
            (self.package("wrong", version="0.9.0"), None, "fromversion"),
            (self.package("missing", omit="option.xml"), None, "option.xml"),
        ]:
            with self.subTest(case=text):
                result = self.check(new, old, digest)
                self.assertEqual(result.returncode, 2)
                self.assertIn(text, result.stdout)

    def test_incomplete_arguments_and_universal_wildcard(self):
        new = self.package("wildcard", version="1.0.1", steps="<void/>", source="*")
        self.assertIn("fromversion", self.check(new).stdout)
        for args in (["--baseline", self.old], ["--baseline-sha256", "0" * 64]):
            result = subprocess.run([sys.executable, HYPHEN, "--archive", new, *args], capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"--baseline-sha256", result.stderr)


if __name__ == "__main__":
    unittest.main()
