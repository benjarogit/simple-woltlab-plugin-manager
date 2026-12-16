#!/usr/bin/env python3
"""Verify that SWPM rejects WCF files which its explicit layout would omit."""

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest


TOOLS = Path(__file__).resolve().parents[1]
PACKAGE_XML = """<package name="com.vendor.sample" xmlns="http://www.woltlab.com">
    <packageinformation><version>1.0.0</version></packageinformation>
    <instructions type="install">
        <instruction type="file" application="wcf">files_wcf.tar</instruction>
    </instructions>
</package>"""


class WcfSourceLayoutTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "package.xml").write_text(PACKAGE_XML, encoding="utf-8")

    def write_source(self, relative):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture", encoding="utf-8")

    def check(self, *args):
        return subprocess.run(
            ["python3", str(TOOLS / "check-pip-sources.py"), *args, str(self.root)],
            text=True,
            capture_output=True,
            check=False,
        )

    def test_root_uninstall_is_a_wcf_file_source(self):
        self.write_source("acp/uninstall/com.vendor.sample.php")
        self.assertEqual(self.check("--strict").returncode, 0)

    def test_explicit_layout_accepts_empty_root_scaffolding(self):
        self.write_source("files_wcf/js/Vendor/Sample.js")
        self.write_source("js/.gitkeep")
        (self.root / "lib/bootstrap").mkdir(parents=True)
        self.assertEqual(self.check("--strict").returncode, 0)

    def test_root_module_is_rejected_if_explicit_layout_would_omit_it(self):
        self.write_source("js/Vendor/Sample.js")
        self.write_source("files_wcf/lib/bootstrap/com.vendor.sample.php")
        result = self.check("--strict")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Gemischtes WCF-Dateilayout", result.stdout)
        self.assertIn("  - js/", result.stdout)

    def test_all_shadowed_directories_reported_in_json(self):
        self.write_source("js/Vendor/Sample.js")
        self.write_source("lib/bootstrap/com.vendor.sample.php")
        self.write_source("acp/uninstall/com.vendor.sample.php")
        (self.root / "files_wcf").mkdir()
        result = self.check("--json")
        self.assertEqual(result.returncode, 2)
        report = json.loads(result.stdout)
        self.assertFalse(report["ok"])
        self.assertEqual(report["shadowed_wcf_sources"], ["js/", "lib/bootstrap/", "acp/uninstall/"])


if __name__ == "__main__":
    unittest.main()
