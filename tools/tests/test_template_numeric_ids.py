import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class NumericIds(unittest.TestCase):
    def check(self, source):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.tpl'
            path.write_text(source, encoding='utf-8')
            checker = Path(__file__).resolve().parents[1] / 'check-template-modifiers.py'
            return subprocess.check_output([sys.executable, checker, tmp], text=True).splitlines()

    def test_numeric_attribute_locations(self):
        findings = self.check("""<li {if $item->active}class="active"{/if}
 data-object-id = '{#$item->getObjectID()}'>
 <button DATA-LINK-ID="{#$item->linkID|intval}"></button></li>""")
        self.assertEqual(len(findings), 2)
        self.assertIn('test.tpl:2:data-object-id', findings[0])
        self.assertIn('test.tpl:3:data-link-id', findings[1])

    def test_display_numbers_and_non_attributes(self):
        self.assertEqual(self.check("""
<a data-link-id="{@$item->linkID|intval}" title='data-link-id="{#$n}"'>{#$n}</a>
<li data-object-id="{$id}" data-price="{#$price}"></li>
{* <i data-link-id="{#$id}"></i> *}
<!-- <i data-object-id="{#$id}"></i> -->
{literal}<i data-link-id="{#$id}"></i>{/literal}
<script>const example = '<i data-object-id="{#$id}">';</script>
"""), [])

    def test_existing_modifier_diagnostic(self):
        self.assertIn('unknownfunc', self.check('{$value|unknownfunc}')[0])


if __name__ == '__main__':
    unittest.main()
