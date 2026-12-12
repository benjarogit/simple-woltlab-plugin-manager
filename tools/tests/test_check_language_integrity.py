from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


TOOLS = Path(__file__).resolve().parents[1]


class LanguageIntegrityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / "language").mkdir()
        self.path = self.root / "language/en.xml"

    def check(self, body):
        self.path.write_text('<language xmlns="http://www.woltlab.com" languagecode="en">\n'
                             + body + '\n</language>', encoding="utf-8")
        return subprocess.check_output(
            [sys.executable, str(TOOLS / "check-language-integrity.py"), str(self.root)],
            text=True,
        ).splitlines()

    def test_nested_language_tags_in_both_layouts(self):
        for start, end in [("", ""), ("<import>", "</import>")]:
            for tag in ["{lang}example.label.title{/lang}", "{lang __literal=true}\nexample.label.title{/lang}"]:
                with self.subTest(layout=start, tag=tag):
                    issues = self.check(start + '<category name="example.label">\n'
                                        '<item name="example.label.help"><![CDATA[' + tag +
                                        ']]></item></category>' + end)
                    self.assertEqual(len(issues), 1)
                    self.assertIn("en.xml:3:", issues[0])
                    self.assertIn("example.label.help", issues[0])
                    self.assertIn("{lang}", issues[0])

    def test_only_item_values_are_checked(self):
        (self.root / "example.tpl").write_text("{lang}example.label.title{/lang}")
        self.assertEqual(self.check("""
            <import><category name="example.label">
                <!-- <item name="example.label.title">{lang}other.example.item{/lang}</item> -->
                <item name="example.label.title"><![CDATA[
                    {if LANGUAGE_USE_INFORMAL_VARIANT}A{else}B{/if}
                ]]></item>
                <item name="example.label.help">Text<!-- {lang}example.label.title{/lang} --></item>
            </category></import>
            <delete><item name="example.label.old"/></delete>
        """), [])

    def test_literal_and_template_comment_exclude_only_their_own_contents(self):
        for example in ["{literal}{lang}example.label.title{/lang}{/literal}",
                        "{* example\n{lang}example.label.title{/lang} *}"]:
            for call in ["", "{lang}example.label.other{/lang}"]:
                with self.subTest(example=example, call=call):
                    body = ('<category name="example.label"><item name="example.label.help"><![CDATA['
                            + example + call + ']]></item></category>')
                    self.assertEqual(len(self.check(body)), int(bool(call)))

    def test_previous_checks_still_apply_to_multiline_items(self):
        issues = self.check("""
            <category name="wcf.global">
                <item name="wcf.global.example"
                      variant="informal"><![CDATA[
                    {if $enabled}Yes{/if}
                ]]></item>
                <item name="wcf.global.example">No</item>
            </category>
        """)
        self.assertEqual(len(issues), 3)
        for message in ["variant", "Doppelter Key", "Template-Scripting"]:
            self.assertTrue(any(message in issue for issue in issues), message)

    def test_malformed_xml_does_not_pass_silently(self):
        issues = self.check('<category name="example.label"><item name="example.label.help">')
        self.assertTrue(issues)
        self.assertIn("en.xml:", issues[0])

    def test_unexpected_doctype_is_reported(self):
        self.path.write_text('<!DOCTYPE language><language/>', encoding="utf-8")
        result = subprocess.check_output(
            [sys.executable, str(TOOLS / "check-language-integrity.py"), str(self.root)], text=True,
        )
        self.assertIn("DOCTYPE", result)

    def test_build_gate_rejects_the_nested_call_only(self):
        for value, expected in [("Title", 0), ("{lang}example.label.title{/lang}", 2)]:
            self.check('<category name="example.label"><item name="example.label.title">Title</item>'
                       '<item name="example.label.help"><![CDATA[' + value + ']]></item></category>')
            result = subprocess.run(
                ["bash", str(TOOLS / "swpm-run-checks.sh"), "--mode", "build", "--strict-layout", str(self.root)],
                text=True, capture_output=True, timeout=30,
            )
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
            if expected:
                self.assertIn("example.label.help", result.stdout)


if __name__ == "__main__":
    unittest.main()
