"""Contract tests for the package validator's template-check report."""

from pathlib import Path
import json
import os
import subprocess
import tempfile
import unittest


TOOLS = Path(__file__).resolve().parents[1]
CSS_SCOPE = "Dynamische CSS-Werte in style-Attributen separat"
SUCCESS = "SUCCESS:Keine Befunde zu Modifiern oder Script-Ausgabe"


class TemplateCheckReportingTests(unittest.TestCase):
    def run_validator_block(self, source, checker=None, missing=False, *, modifiers=False):
        validator = (TOOLS / "validate-plugin.sh").read_text(encoding="utf-8")
        if modifiers:
            block = validator.split("# Template-Check: Unbekannte Modifier", 1)[1].split("\n", 1)[1]
            block = block.split("# Template-Check: Ungültige Foreach", 1)[0]
            filename = "check-template-modifiers.py"
        else:
            filename = "check-template-xss.py"
            block = validator.split("# Vorlagencheck: ungültige Modifier und Script-Ausgabe\n", 1)[1]
            block = block.split("# Funktions-Check: RPC-Endpoint-Registrierung", 1)[0]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "style.tpl").write_bytes(source.encode("utf-8") if isinstance(source, str) else source)
            tools = TOOLS
            if checker is not None or missing:
                tools = root / "tools"
                tools.mkdir()
                if checker is not None:
                    (tools / filename).write_text(checker, encoding="utf-8")
            preamble = '''
TOOLS_DIR=$1
EXTRACTED_DIR=$2
ERRORS=0
WARNINGS=0
print_error() { echo "ERROR:$*"; }
print_success() { printf 'SUCCESS:%s\\n' "$*"; }
print_warning() { printf 'WARNING:%s\\n' "$*"; }
print_info() { printf 'INFO:%s\\n' "$*"; }
log() { :; }
'''
            return subprocess.run(
                ["bash", "-ec", preamble + block + '\nexit "$((ERRORS + WARNINGS))"\n',
                 "template-check", str(tools), str(root)],
                capture_output=True, text=True, check=False,
            )

    def test_modifier_crash_never_counts_as_success(self):
        for prefix in ("", "print('example.tpl:2:unknown')\n"):
            with self.subTest(prefix=prefix):
                result = self.run_validator_block("", prefix + "raise SystemExit(2)\n", modifiers=True)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("Modifier-Check nicht abgeschlossen (Exit 2)", result.stdout)
                self.assertNotIn("SUCCESS:", result.stdout)

    def test_modifier_results_and_empty_output(self):
        clean = self.run_validator_block("", "", modifiers=True)
        self.assertEqual(clean.returncode, 0)
        self.assertIn("SUCCESS:", clean.stdout)
        findings = self.run_validator_block(
            "", "print('example.tpl:2:unknown')\nprint('example.tpl:5:other')\n", modifiers=True
        )
        self.assertEqual(findings.returncode, 2)
        self.assertIn("unknown", findings.stdout)
        self.assertIn("other", findings.stdout)
        self.assertNotIn("SUCCESS:", findings.stdout)

    def test_styles_need_review_without_triggering_a_warning(self):
        for source in ('<span style="color: var(--wcfContentText)">Text</span>',
                       '<span style="color: {$validatedColor}">Text</span>'):
            with self.subTest(source=source):
                result = self.run_validator_block(source)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(CSS_SCOPE, result.stdout)
                self.assertIn(SUCCESS, result.stdout)

    def test_existing_modifier_finding_stays_a_warning(self):
        result = self.run_validator_block('<span>{$label|escape}</span>')
        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid-modifier", result.stdout)
        self.assertNotIn(SUCCESS, result.stdout)

    def test_checker_failure_cannot_look_clean(self):
        result = self.run_validator_block("", checker="raise SystemExit(2)\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Vorlagencheck nicht abgeschlossen (Exit 2)", result.stdout)
        self.assertNotIn(SUCCESS, result.stdout)

    def test_unreadable_template_is_not_a_completed_check(self):
        result = self.run_validator_block(bytes([255]))
        self.assertEqual(result.returncode, 1)
        self.assertIn("Vorlagencheck nicht abgeschlossen (Exit 2)", result.stdout)
        self.assertIn("read-error", result.stdout)
        self.assertNotIn(SUCCESS, result.stdout)

    def test_missing_checker_cannot_look_clean(self):
        result = self.run_validator_block("", missing=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Vorlagencheck übersprungen", result.stdout)
        self.assertNotIn(SUCCESS, result.stdout)


class IncludeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.core = self.root / "core"
        self.env = dict(os.environ, WOLTLAB_CORE_REFERENCE=str(self.core), WOLTLAB_ROOT="")
        for folder in ("templates", "acptemplates"):
            source = self.root / folder
            source.mkdir()
            (source / "exampleAdd.tpl").touch()
            (source / "exampleEdit.tpl").write_text("\n{include file='exampleAdd'}")
            target = self.core / ("templates" if folder == "templates" else "acp/templates")
            target.mkdir(parents=True)
            (target / "header.tpl").touch()
        self.package = self.root / "package.xml"
        self.package.write_text(
            '<package xmlns="http://www.woltlab.com"><instructions type="install">'
            '<instruction type="template" application="example"/>'
            '<instruction type="acpTemplate" application="example"/>'
            '</instructions></package>'
        )

    def check_layout(self, expected, *args):
        result = subprocess.run(
            ["python3", TOOLS / "check-template-layout.py", "--json", *args, self.root],
            text=True, capture_output=True, env=self.env,
        )
        self.assertEqual(result.returncode, expected, result.stderr)
        return json.loads(result.stdout)

    def test_both_pips(self):
        warnings = self.check_layout(0)["warnings"]
        self.assertEqual(len(warnings), 2)
        self.assertEqual(warnings, self.check_layout(2, "--strict")["warnings"])
        for folder, warning in zip(("templates", "acptemplates"), warnings):
            self.assertIn(folder + "/exampleEdit.tpl:2", warning)
            self.assertIn("application='example'", warning)

    def test_application_default_and_wcf_plugin(self):
        xml = self.package.read_text().replace(' application="example"', '')
        self.package.write_text(xml)
        self.assertEqual(self.check_layout(0, "--strict")["warnings"], [])
        self.package.write_text(xml.replace("<package ", '<package name="org.example.demo" ').replace(
            "<instructions ", "<packageinformation><isapplication>1</isapplication></packageinformation>"
            "<instructions "
        ))
        report = self.check_layout(2, "--strict")
        self.assertEqual(len(report["warnings"]), 2)
        self.assertIn("application='demo'", report["warnings"][0])

    def test_runner_scope(self):
        runner = (TOOLS / "swpm-run-checks.sh").read_text()
        block = runner[runner.index("has_findings()"):runner.index("FAIL_TOTAL=0")]
        for rc, out, finding in [(0, "INFO: skipped", False), (0, "  WARN: x", True), (1, "", True)]:
            result = subprocess.run(["bash", "-c", block + 'has_findings template-layout "$1" "$2"',
                                     "runner", str(rc), out])
            self.assertEqual(result.returncode, 0 if finding else 1)

    def test_scope(self):
        for path in self.root.glob("*templates/exampleEdit.tpl"):
            path.write_text("""
{include file='header'}
{include file="exampleAdd" application="example"}
{include application='other' file='exampleAdd'}
{include file=$template}
{include file='other'}
{* {include file='exampleAdd'} *}
{literal}{include file='exampleAdd'}{/literal}""")
        self.assertEqual(self.check_layout(0, "--strict")["warnings"], [])

    def test_core_collision_and_multiple_pips(self):
        (self.core / "acp/templates/exampleAdd.tpl").touch()
        self.package.write_text(self.package.read_text().replace(
            "</instructions>", '<instruction type="template" application="other"/></instructions>'
        ))
        report = self.check_layout(0, "--strict")
        self.assertEqual(len(report["include_skipped"]), 1)
        self.assertEqual(report["warnings"], [])

    def test_missing_reference(self):
        self.env["WOLTLAB_CORE_REFERENCE"] = ""
        self.assertEqual(len(self.check_layout(0)["include_skipped"]), 2)

    def test_validator_failure(self):
        validator = (TOOLS / "validate-plugin.sh").read_text()
        block = validator[validator.index("LAYOUT_ROOT="):validator.index("# 5c. PIP-Quellen")]
        preamble = """
TOOLS_DIR=$1
VALIDATE_SOURCE_DIR=$2
STRICT_LAYOUT=true
ERRORS=0
print_error() { echo "ERROR:$*"; }
print_success() { echo "SUCCESS:$*"; }
log() { :; }
"""
        for xml, message in [(self.package.read_text(), "application='example'"), ("<", "abgebrochen")]:
            self.package.write_text(xml)
            result = subprocess.run(
                ["bash", "-ec", preamble + block + '\nexit "$ERRORS"', "check", TOOLS, self.root],
                capture_output=True, text=True, env=self.env,
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn(message, result.stdout)
            self.assertNotIn("SUCCESS:", result.stdout)


if __name__ == "__main__":
    unittest.main()
