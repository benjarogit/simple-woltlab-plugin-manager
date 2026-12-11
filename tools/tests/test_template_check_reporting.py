"""Contract tests for the package validator's template-check report."""

from pathlib import Path
import subprocess
import tempfile
import unittest


TOOLS = Path(__file__).resolve().parents[1]
CSS_SCOPE = "Dynamische CSS-Werte in style-Attributen separat"
SUCCESS = "SUCCESS:Keine Befunde zu Modifiern oder Script-Ausgabe"


class TemplateCheckReportingTests(unittest.TestCase):
    def run_validator_block(self, source, checker=None, missing=False):
        validator = (TOOLS / "validate-plugin.sh").read_text(encoding="utf-8")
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
                    (tools / "check-template-xss.py").write_text(checker, encoding="utf-8")
            preamble = '''
TOOLS_DIR=$1
EXTRACTED_DIR=$2
WARNINGS=0
print_success() { printf 'SUCCESS:%s\\n' "$*"; }
print_warning() { printf 'WARNING:%s\\n' "$*"; }
print_info() { printf 'INFO:%s\\n' "$*"; }
log() { :; }
'''
            return subprocess.run(
                ["bash", "-ec", preamble + block + '\nexit "$WARNINGS"\n',
                 "template-check", str(tools), str(root)],
                capture_output=True, text=True, check=False,
            )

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


if __name__ == "__main__":
    unittest.main()
