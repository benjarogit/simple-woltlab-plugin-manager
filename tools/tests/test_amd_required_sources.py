#!/usr/bin/env python3
"""Generic AMD consumer/export checks with explicit required-family sources."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

TOOLS = Path(__file__).resolve().parents[1]
CHECKER = TOOLS / "check-js-amd-exports.py"
MODULE = "Vendor/Ui/Copy"
NAMED = "function setup() {}; exports.setup = setup;"
DEFAULT = "function setup() {}; exports.default = { setup };"


class AmdRequiredSourcesTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="swpm-amd-required-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def package(self, name, identifier, requires=(), optional=(), wrapped=False, *,
                file_pips=(("wcf", "files_wcf.tar"), ("wcf", "")), application=False):
        outer = self.root / name
        source = outer / "temp_edit" if wrapped else outer
        source.mkdir(parents=True, exist_ok=True)
        package = ET.Element("package", {"name": identifier})
        info = ET.SubElement(package, "packageinformation")
        ET.SubElement(info, "version").text = "1.0.0"
        if application:
            ET.SubElement(info, "isapplication").text = "1"
        install = ET.SubElement(package, "instructions", {"type": "install"})
        for destination, archive in file_pips:
            attributes = {"type": "file"}
            if destination is not None:
                attributes["application"] = destination
            ET.SubElement(install, "instruction", attributes).text = archive
        required = ET.SubElement(package, "requiredpackages")
        for dependency in requires:
            ET.SubElement(required, "requiredpackage", {"minversion": "1.0.0"}).text = dependency
        options = ET.SubElement(package, "optionalpackages")
        for dependency in optional:
            ET.SubElement(options, "optionalpackage").text = dependency
        ET.ElementTree(package).write(source / "package.xml", encoding="unicode")
        return source

    def module(self, source, text=NAMED, layout="", module=MODULE):
        path = source / layout / "js" / (module + ".js")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def consumer(self, source, invocation="Copy.setup();", quote='"', listener=False):
        text = f'require([{quote}{MODULE}{quote}], (Copy) => {{ {invocation} }});'
        if listener:
            path = source / "templateListener.xml"
            text = '<data><templatecode><![CDATA[' + text + ']]></templatecode></data>'
        else:
            path = source / "acptemplates/example.tpl"
            path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def manifest(self, roots, whitelist=None):
        path = self.root / "family.json"
        data = {"paths": [str(r) for r in roots], "versionStrategy": "lockstep"}
        if whitelist is not None:
            data["packages"] = whitelist
        path.write_text(json.dumps(data))
        return path

    def pair(self, wrapped=False):
        base = self.package("base", "com.vendor.base", wrapped=wrapped)
        addon = self.package("addon", "com.vendor.base.addon", ["com.vendor.base"])
        self.consumer(addon)
        return base, addon

    def run_check(self, source, manifest=None, env_manifest=False, prefix=None):
        env = dict(os.environ)
        env.pop("SWPM_FAMILY_MANIFEST", None)
        env.pop("WOLTLAB_FAMILY_MANIFEST", None)
        args = ["python3", str(CHECKER), str(source)]
        if manifest is not None:
            if env_manifest:
                env["SWPM_FAMILY_MANIFEST"] = str(manifest)
            else:
                args += ["--manifest", str(manifest)]
        if prefix:
            args += ["--prefix", prefix]
        return subprocess.run(args, capture_output=True, text=True, env=env)

    def test_standalone_module_in_each_supported_local_layout(self):
        source = self.package("plugin", "com.vendor.feature")
        self.consumer(source)
        for layout in ["", "files", "files_wcf"]:
            with self.subTest(layout=layout):
                path = self.module(source, layout=layout)
                result = self.run_check(source)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                path.unlink()

    def test_required_base_module_in_each_supported_layout(self):
        base, addon = self.pair()
        manifest = self.manifest([addon, base])
        for layout in ["", "files", "files_wcf"]:
            with self.subTest(layout=layout):
                path = self.module(base, layout=layout)
                result = self.run_check(addon, manifest)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                path.unlink()

    def test_required_package_without_wcf_file_pip_cannot_supply_a_module(self):
        for pips in ((), (("otherapp", "files_wcf.tar"),), ((None, "files_wcf.tar"),)):
            with self.subTest(pips=pips):
                base = self.package("base", "com.vendor.base", file_pips=pips, application=True)
                addon = self.package("addon", "com.vendor.base.addon", ["com.vendor.base"])
                self.consumer(addon)
                self.module(base)
                result = self.run_check(addon, self.manifest([base, addon]))
                self.assertEqual(result.returncode, 1)
                self.assertIn("missing js/Vendor/Ui/Copy.js", result.stdout)

    def test_non_application_default_file_pip_installs_to_wcf(self):
        base = self.package("base", "com.vendor.base", file_pips=((None, ""),))
        addon = self.package("addon", "com.vendor.base.addon", ["com.vendor.base"])
        self.consumer(addon)
        self.module(base, layout="files")
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_explicit_wcf_layout_does_not_borrow_shadowed_root_module(self):
        base, addon = self.pair()
        self.module(base)
        (base / "files_wcf").mkdir()
        manifest = self.manifest([base, addon])

        result = self.run_check(addon, manifest)
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing js/Vendor/Ui/Copy.js", result.stdout)

        self.module(base, DEFAULT, layout="files_wcf")
        result = self.run_check(addon, manifest)
        self.assertEqual(result.returncode, 1)
        self.assertIn("only has exports.default", result.stdout)

    def test_transitive_required_module_is_available(self):
        base, middle = self.pair()
        leaf = self.package("leaf", "com.vendor.base.leaf", ["com.vendor.base.addon"])
        self.consumer(leaf)
        self.module(base)
        result = self.run_check(leaf, self.manifest([leaf, middle, base]))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_optional_sibling_cannot_supply_module(self):
        base = self.package("base", "com.vendor.base")
        sibling = self.package("optional", "com.vendor.base.optional", ["com.vendor.base"])
        addon = self.package("addon", "com.vendor.base.addon", ["com.vendor.base"], ["com.vendor.base.optional"])
        self.consumer(addon)
        self.module(sibling)
        result = self.run_check(addon, self.manifest([base, sibling, addon]))
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing js/Vendor/Ui/Copy.js", result.stdout)

    def test_no_implicit_manifest_or_sibling_discovery(self):
        base, addon = self.pair()
        self.module(base)
        self.manifest([base, addon])
        result = self.run_check(addon)
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing", result.stdout)

    def test_missing_module_in_valid_family_still_fails(self):
        base, addon = self.pair()
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing", result.stdout)

    def test_required_default_only_module_fails_named_consumer(self):
        base, addon = self.pair()
        self.module(base, DEFAULT)
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 1)
        self.assertIn("only has exports.default", result.stdout)

    def test_existing_module_without_any_setup_export_fails(self):
        base, addon = self.pair()
        self.module(base, "exports.other = function() {};")
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing exports.setup", result.stdout)

    def test_local_wrong_export_is_not_masked_by_valid_required_source(self):
        base, addon = self.pair()
        self.module(base)
        self.module(addon, DEFAULT)
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 1)

    def test_default_consumer_requires_actual_default_export(self):
        source = self.package("plugin", "com.vendor.feature")
        self.consumer(source, "Copy.default.setup();")
        path = self.module(source, DEFAULT)
        self.assertEqual(self.run_check(source).returncode, 0)
        path.write_text(NAMED)
        result = self.run_check(source)
        self.assertEqual(result.returncode, 1)
        self.assertIn("no default setup export", result.stdout)

    def test_both_consumer_styles_require_both_exports(self):
        source = self.package("plugin", "com.vendor.feature")
        self.consumer(source, "Copy.setup(); Copy.default.setup();")
        path = self.module(source, NAMED + DEFAULT)
        self.assertEqual(self.run_check(source).returncode, 0)
        for text in [NAMED, DEFAULT]:
            with self.subTest(export=text):
                path.write_text(text)
                self.assertEqual(self.run_check(source).returncode, 1)

    def test_single_quotes_and_setup_arguments_are_checked(self):
        source = self.package("plugin", "com.vendor.feature")
        self.consumer(source, 'Copy.setup({ label: "x" });', quote="'")
        path = self.module(source)
        self.assertEqual(self.run_check(source).returncode, 0)
        path.write_text(DEFAULT)
        self.assertEqual(self.run_check(source).returncode, 1)

    def test_distinct_module_callbacks_keep_mixed_styles_independent(self):
        source = self.package("plugin", "com.vendor.feature")
        self.consumer(source)
        template = source / "acptemplates/example.tpl"
        template.write_text('require(["Vendor/A"], function(A) { A.setup(); });\n'
                            'require(["Vendor/B"], function(B) { B.default.setup(); });')
        self.module(source, NAMED, module="Vendor/A")
        self.module(source, DEFAULT, module="Vendor/B")
        self.assertEqual(self.run_check(source).returncode, 0)

    def test_callback_alias_prevents_cross_module_false_pass(self):
        source = self.package("plugin", "com.vendor.feature")
        self.consumer(source)
        template = source / "acptemplates/example.tpl"
        template.write_text('require(["Vendor/A"], (A) => { A.setup(); });\n'
                            'require(["Vendor/B"], (B) => { B.default.setup(); });')
        self.module(source, DEFAULT, module="Vendor/A")
        self.module(source, NAMED, module="Vendor/B")
        result = self.run_check(source)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Vendor/A.js", result.stdout)
        self.assertIn("Vendor/B.js", result.stdout)

    def test_callback_bounds_survive_nested_braces_literals_and_comments(self):
        source = self.package("plugin", "com.vendor.feature")
        self.consumer(source)
        template = source / "acptemplates/example.tpl"
        template.write_text('require(["Vendor/A"], function(A) { '
                            'if (true) { A.setup({label: "} A.default.setup()"}); } '
                            '/* } A.default.setup(); */ });\n'
                            'require(["Vendor/B"], B => { B.default.setup(); });')
        self.module(source, NAMED, module="Vendor/A")
        self.module(source, DEFAULT, module="Vendor/B")
        self.assertEqual(self.run_check(source).returncode, 0)

    def test_same_module_separate_callbacks_combine_actual_styles(self):
        source = self.package("plugin", "com.vendor.feature")
        self.consumer(source)
        (source / "acptemplates/example.tpl").write_text(
            f'require(["{MODULE}"], (First) => {{ First.setup(); }});\n'
            f'require(["{MODULE}"], function(Second) {{ Second.default.setup(); }});')
        path = self.module(source, NAMED + DEFAULT)
        self.assertEqual(self.run_check(source).returncode, 0)
        path.write_text(NAMED)
        self.assertEqual(self.run_check(source).returncode, 1)

    def test_template_listener_uses_same_guaranteed_sources(self):
        base, addon = self.pair()
        (addon / "acptemplates/example.tpl").unlink()
        self.consumer(addon, listener=True)
        self.module(base)
        self.assertEqual(self.run_check(addon, self.manifest([base, addon])).returncode, 0)

    def test_optional_prefix_filter_remains_available(self):
        source = self.package("plugin", "com.vendor.feature")
        self.consumer(source)
        self.assertEqual(self.run_check(source, prefix="OtherVendor").returncode, 0)
        self.assertEqual(self.run_check(source, prefix="Vendor").returncode, 1)

    def test_env_manifest_and_wrapped_whitelist_sources(self):
        base, addon = self.pair(wrapped=True)
        self.module(base, layout="files_wcf")
        manifest = self.manifest([base.parent, addon], [
            {"id": "com.vendor.base", "path": str(base.parent)},
            {"id": "com.vendor.base.addon", "path": str(addon)},
        ])
        self.assertEqual(self.run_check(addon, manifest, env_manifest=True).returncode, 0)

    def test_missing_manifest_is_visible_failure(self):
        _, addon = self.pair()
        result = self.run_check(addon, self.root / "absent.json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("could not run", result.stderr)

    def test_malformed_manifest_is_visible_failure_even_without_consumers(self):
        source = self.package("plugin", "com.vendor.feature")
        manifest = self.root / "bad.json"
        manifest.write_text("{")
        result = self.run_check(source, manifest)
        self.assertEqual(result.returncode, 2)
        self.assertIn("could not run", result.stderr)

    def test_required_cycle_is_visible_failure(self):
        base, addon = self.pair()
        self.package("base", "com.vendor.base", ["com.vendor.base.addon"])
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 2)
        self.assertIn("Zyklus", result.stderr)

    def test_wrong_manifest_member_cannot_borrow_modules(self):
        base, addon = self.pair()
        self.module(base)
        result = self.run_check(addon, self.manifest([base]))
        self.assertEqual(result.returncode, 2)
        self.assertIn("gehört nicht", result.stderr)

    def test_module_path_cannot_escape_declared_source(self):
        source = self.package("plugin", "com.vendor.feature")
        self.consumer(source)
        template = source / "acptemplates/example.tpl"
        template.write_text(template.read_text().replace(MODULE, "Vendor/../../../outside"))
        (self.root / "outside.js").write_text(NAMED)
        result = self.run_check(source)
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing", result.stdout)


class AmdValidatorCallerTests(unittest.TestCase):
    """Execute the real validator AMD block, isolated from package/live mutation."""
    def run_caller(self, checker_text=None, manifest=None):
        with tempfile.TemporaryDirectory(prefix="swpm-amd-caller-") as directory:
            root = Path(directory)
            tools = root / "tools"
            tools.mkdir()
            if checker_text is None:
                tools = TOOLS
            else:
                (tools / "check-js-amd-exports.py").write_text(checker_text)
            validator = (TOOLS / "validate-plugin.sh").read_text()
            block = validator.split("# JS AMD named exports for ACP require().setup()\n", 1)[1]
            block = block.split("# 5. Prüfe Übersetzungen", 1)[0]
            preamble = '''TOOLS_DIR=$1
AMD_BASE=$2
ERRORS=0
WARNINGS=0
print_error() { printf 'ERROR:%s\\n' "$*"; }
print_success() { printf 'SUCCESS:%s\\n' "$*"; }
print_warning() { printf 'WARNING:%s\\n' "$*"; }
log() { :; }
'''
            env = dict(os.environ)
            env.pop("SWPM_FAMILY_MANIFEST", None)
            env.pop("WOLTLAB_FAMILY_MANIFEST", None)
            if manifest:
                env["SWPM_FAMILY_MANIFEST"] = str(root / "missing-manifest.json")
            return subprocess.run(["bash", "-c", preamble + block + '\nexit "$ERRORS"\n',
                                   "amd-caller", str(tools), str(root)],
                                  capture_output=True, text=True, env=env)

    def test_stdout_finding_reaches_validator(self):
        result = self.run_caller('print("missing js/Vendor/Ui/Copy.js")\nraise SystemExit(1)\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ERROR:", result.stdout)
        self.assertNotIn("SUCCESS:", result.stdout)

    def test_stderr_only_failure_reaches_validator(self):
        result = self.run_caller('import sys\nprint("resolver failed", file=sys.stderr)\nraise SystemExit(2)\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("resolver failed", result.stdout)
        self.assertNotIn("SUCCESS:", result.stdout)

    def test_silent_failure_reaches_validator(self):
        result = self.run_caller('raise SystemExit(2)\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Exit 2", result.stdout)
        self.assertNotIn("SUCCESS:", result.stdout)

    def test_clean_checker_succeeds(self):
        result = self.run_caller('raise SystemExit(0)\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("SUCCESS:", result.stdout)
        self.assertNotIn("ERROR:", result.stdout)

    def test_actual_checker_bad_manifest_reaches_validator(self):
        result = self.run_caller(manifest=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("could not run", result.stdout)
        self.assertNotIn("SUCCESS:", result.stdout)


if __name__ == "__main__":
    unittest.main()
