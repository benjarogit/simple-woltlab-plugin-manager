#!/usr/bin/env python3
"""Verify code language keys used by WoltLab FormBuilder validation errors."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


TOOL = Path(__file__).resolve().parents[1] / "check-language-keys.py"


class FormFieldErrorLanguageTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        (self.root / "package.xml").write_text('<package name="com.example.probe"/>')
        (self.root / "language").mkdir()
        (self.root / "Form.php").write_text(
            """<?php
new FormFieldValidationError(
    'capacity',
    'probe.form.error.capacity',
);
new \\wcf\\system\\form\\builder\\field\\validation\\FormFieldValidationError(
    type: "required",
    languageItem: "probe.form.error.required",
);
new FormFieldValidationError('empty');
new FormFieldValidationError('dynamic', 'probe.form.error.dynamic' . $suffix);
new OtherFormFieldValidationError('type', 'probe.form.error.foreign');
"""
        )

    def check(self, en_keys):
        for locale, keys in (
            ("de", ("probe.form.error.capacity", "probe.form.error.required")),
            ("en", en_keys),
        ):
            labels = "".join(f'<item name="{key}">Text</item>' for key in keys)
            (self.root / "language" / f"{locale}.xml").write_text(f"<language>{labels}</language>")
        env = os.environ.copy()
        env.pop("SWPM_FAMILY_MANIFEST", None)
        env.pop("WOLTLAB_FAMILY_MANIFEST", None)
        return subprocess.run([sys.executable, "-B", str(TOOL), str(self.root)],
                              env=env, text=True, capture_output=True)

    def test_used_labels_are_not_orphaned(self):
        result = self.check(("probe.form.error.capacity", "probe.form.error.required"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("=== Used keys (wcf.* + app): 2 ", result.stdout)
        self.assertNotIn("probe.form.error.", result.stdout)

    def test_missing_translation_reports_the_literal_line(self):
        result = self.check(("probe.form.error.required",))
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(f"probe.form.error.capacity  @ {self.root / 'Form.php'}:4", result.stdout)

    def test_large_report_keeps_both_missing_sections_and_cleans_up(self):
        # Exercise the actual validator branch under pipefail, including cleanup.
        for locale in ("de", "en"):
            labels = "".join(f'<item name="probe.unused.{i}">Text</item>' for i in range(12000))
            (self.root / "language" / f"{locale}.xml").write_text(f"<language>{labels}</language>")
        validator = (TOOL.parent / "validate-plugin.sh").read_text()
        start = validator.index('    LANG_KEYS_CHECK=')
        block = validator[start:validator.index("\nelse\n", start)]
        script = """
set -euo pipefail
TOOLS_DIR=$1
LANG_SRC=$2
export TMPDIR="$LANG_SRC"
YELLOW= NC= ERRORS=0
print_error() { echo "$*"; }
log() { :; }
""" + block + """
test "$ERRORS" -eq 1
test ! -e "$LANG_KEY_OUT"
echo reached-summary
"""
        env = os.environ.copy()
        env.pop("SWPM_FAMILY_MANIFEST", None)
        env.pop("WOLTLAB_FAMILY_MANIFEST", None)
        result = subprocess.run(
            ["bash", "-c", script, "language-report", str(TOOL.parent), str(self.root)],
            text=True, capture_output=True, env=env,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("reached-summary", result.stdout)
        self.assertIn("not in DE", result.stdout)
        self.assertIn("not in EN", result.stdout)
        self.assertEqual(result.stdout.count(f"probe.form.error.capacity  @ {self.root / 'Form.php'}:4"), 2)
        self.assertNotIn("probe.unused.", result.stdout)

    def test_only_required_install_language_resolves_shared_keys(self):
        dependency = self.root / "required"
        dependency.mkdir()
        (dependency / "language").mkdir()
        base_xml = dependency / "package.xml"
        addon_xml = self.root / "package.xml"
        version = "<packageinformation><version>1.0.0</version></packageinformation>"
        language_pip = '<instructions type="install"><instruction type="language"/></instructions>'
        requirement = ('<requiredpackages><requiredpackage minversion="1.0.0">'
                       'com.example.base</requiredpackage></requiredpackages>')
        base_xml.write_text(f'<package name="com.example.base">{version}{language_pip}</package>')
        addon_xml.write_text(f'<package name="com.example.probe">{version}{requirement}{language_pip}</package>')
        manifest = self.root / "family.json"
        manifest.write_text(json.dumps({"paths": [str(dependency), str(self.root)], "versionStrategy": "lockstep"}))
        shared = '<language><item name="probe.form.error.capacity">Fixture</item></language>'
        own = '<language><item name="probe.form.error.required">Fixture</item></language>'
        for locale in ("de", "en"):
            (dependency / "language" / f"{locale}.xml").write_text(shared)
            (self.root / "language" / f"{locale}.xml").write_text(own)

        env = dict(os.environ, SWPM_FAMILY_MANIFEST=str(manifest))
        args = [sys.executable, "-B", str(TOOL), str(self.root)]
        passed = subprocess.run(args, env=env, text=True, capture_output=True)
        self.assertEqual(passed.returncode, 0, passed.stdout + passed.stderr)
        (dependency / "language" / "en.xml").write_text(
            '<language><delete><category name="probe.form">'
            '<item name="probe.form.error.capacity"/></category></delete></language>'
        )
        missing = subprocess.run(args, env=env, text=True, capture_output=True)
        self.assertEqual(missing.returncode, 2, missing.stdout + missing.stderr)
        self.assertIn("not in EN) ---\nprobe.form.error.capacity", missing.stdout)
        self.assertNotIn("not in DE) ---\nprobe.form.error.capacity", missing.stdout)


if __name__ == "__main__":
    unittest.main()
