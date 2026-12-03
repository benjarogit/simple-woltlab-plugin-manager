#!/usr/bin/env python3
"""Required-family language ownership, locale isolation and failure cases."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

TOOLS = Path(__file__).resolve().parents[1]
CHECKER = TOOLS / "check-language-pip-keys.py"
KEY = "wcf.acp.option.vendor_feature"


class RequiredLanguageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="swpm-required-language-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def package(self, directory, identifier, requires=(), optional=(), languages=True, wrapped=False):
        outer = self.root / directory
        path = outer / "temp_edit" if wrapped else outer
        path.mkdir(parents=True, exist_ok=True)
        root = ET.Element("package", {"name": identifier, "xmlns": "http://www.woltlab.com"})
        info = ET.SubElement(root, "packageinformation")
        ET.SubElement(info, "version").text = "1.0.0"
        required = ET.SubElement(root, "requiredpackages")
        for dependency in requires:
            ET.SubElement(required, "requiredpackage", {"minversion": "1.0.0"}).text = dependency
        opts = ET.SubElement(root, "optionalpackages")
        for dependency in optional:
            ET.SubElement(opts, "optionalpackage").text = dependency
        install = ET.SubElement(root, "instructions", {"type": "install"})
        if languages:
            ET.SubElement(install, "instruction", {"type": "language"})
        ET.ElementTree(root).write(path / "package.xml", encoding="unicode")
        return path

    def language(self, root, code, keys=(), filename=None):
        directory = root / "language"
        directory.mkdir(exist_ok=True)
        language = ET.Element("language", {"languagecode": code})
        category = ET.SubElement(language, "category", {"name": "wcf.acp.option"})
        for key in keys:
            ET.SubElement(category, "item", {"name": key}).text = "Translated fixture"
        ET.ElementTree(language).write(directory / (filename or code + ".xml"), encoding="unicode")

    def options(self, root):
        (root / "option.xml").write_text(
            '<options><import><options><option name="vendor_feature"/></options></import></options>'
        )

    def manifest(self, roots, whitelist=None):
        path = self.root / "family.json"
        data = {"paths": [str(p) for p in roots], "versionStrategy": "lockstep"}
        if whitelist is not None:
            data["packages"] = whitelist
        path.write_text(json.dumps(data))
        return path

    def run_check(self, root, manifest=None, count=False, env_manifest=False):
        env = dict(os.environ)
        env.pop("SWPM_FAMILY_MANIFEST", None)
        env.pop("WOLTLAB_FAMILY_MANIFEST", None)
        args = ["python3", str(CHECKER), str(root)]
        if manifest is not None:
            if env_manifest:
                env["SWPM_FAMILY_MANIFEST"] = str(manifest)
            else:
                args += ["--manifest", str(manifest)]
        if count:
            args.append("--count")
        return subprocess.run(args, capture_output=True, text=True, env=env)

    def base_and_addon(self, base_languages=True, wrapped=False):
        base = self.package("base", "com.vendor.base", languages=base_languages, wrapped=wrapped)
        addon = self.package("addon", "com.vendor.base.addon", ["com.vendor.base"])
        for code in ["de", "en"]:
            self.language(base, code, [KEY])
            self.language(addon, code)
        self.options(addon)
        return base, addon

    def test_direct_required_package_supplies_shared_keys(self):
        base, addon = self.base_and_addon()
        result = self.run_check(addon, self.manifest([addon, base]))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "")

    def test_duplicate_installed_key_reports_locale_and_package_ids(self):
        base, addon = self.base_and_addon()
        self.language(addon, "en", [KEY])
        manifest = self.manifest([addon, base])
        result = self.run_check(addon, manifest)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(
            result.stdout.strip(),
            f"en:{KEY}: Mehrfach importiert von com.vendor.base, com.vendor.base.addon",
        )
        count = self.run_check(addon, manifest, count=True)
        self.assertEqual((count.returncode, count.stdout.strip()), (1, "1"))

    def test_transitive_family_can_have_two_required_owners(self):
        base, addon = self.base_and_addon()
        leaf = self.package("leaf", "com.vendor.leaf", ["com.vendor.base.addon"])
        self.language(addon, "de", [KEY])
        manifest = self.manifest([leaf, addon, base])
        result = self.run_check(leaf, manifest)
        self.assertEqual(result.returncode, 1)
        expected = f"de:{KEY}: Mehrfach importiert von com.vendor.base, com.vendor.base.addon"
        self.assertIn(expected, result.stdout)
        build = subprocess.run(
            ["bash", str(TOOLS / "swpm-run-checks.sh"), "--mode", "build", str(leaf)],
            capture_output=True, text=True, env=dict(os.environ, SWPM_FAMILY_MANIFEST=str(manifest)),
        )
        self.assertIn(expected, build.stdout)

    def test_unshipped_addon_catalogue_does_not_claim_ownership(self):
        base, addon = self.base_and_addon()
        xml = addon / "package.xml"
        xml.write_text(xml.read_text().replace('<instruction type="language" />', ""))
        self.language(addon, "en", [KEY])
        result = self.run_check(addon, self.manifest([addon, base]))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_optional_sibling_does_not_supply_or_claim_language_in_required_closure(self):
        base, addon = self.base_and_addon()
        sibling = self.package("sibling", "com.vendor.sibling", ["com.vendor.base"])
        self.language(sibling, "en", [KEY])
        result = self.run_check(addon, self.manifest([addon, base, sibling]))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_same_package_can_supply_distinct_wildcard_language_targets(self):
        base, addon = self.base_and_addon()
        self.language(base, "en", [KEY], "extra-en.xml")
        result = self.run_check(addon, self.manifest([addon, base]))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_unshipped_addon_catalogue_does_not_set_required_locales(self):
        base, addon = self.base_and_addon(base_languages=True)
        (base / "language/de.xml").unlink()
        (addon / "language/en.xml").unlink()
        xml = addon / "package.xml"
        xml.write_text(xml.read_text().replace('<instruction type="language" />', ""))
        result = self.run_check(addon, self.manifest([addon, base]))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_explicit_language_target_controls_collision(self):
        base, addon = self.base_and_addon()
        self.language(addon, "en", [KEY])
        xml = addon / "package.xml"
        xml.write_text(xml.read_text().replace(
            '<instruction type="language" />',
            '<instruction type="language" languagecode="de">language/en.xml</instruction>',
        ))
        result = self.run_check(addon, self.manifest([addon, base]))
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"de:{KEY}: Mehrfach importiert", result.stdout)
        self.assertNotIn(f"en:{KEY}: Mehrfach importiert", result.stdout)

    def test_wildcard_cannot_claim_two_files_for_one_target(self):
        base, addon = self.base_and_addon()
        self.language(addon, "en", [KEY], "second.en.xml")
        result = self.run_check(addon, self.manifest([addon, base]))
        self.assertEqual(result.returncode, 2)
        self.assertIn("Mehrdeutiges Sprach-PIP-Ziel en: language/en.xml, language/second.en.xml", result.stderr)
        self.assertNotIn("Mehrfach importiert", result.stdout)

    def test_transitive_required_sources_are_guaranteed(self):
        base, middle = self.base_and_addon()
        leaf = self.package("leaf", "com.vendor.base.leaf", ["com.vendor.base.addon"])
        self.options(leaf)
        self.language(leaf, "de")
        self.language(leaf, "en")
        result = self.run_check(leaf, self.manifest([leaf, middle, base]))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_optional_sibling_cannot_supply_keys(self):
        base = self.package("base", "com.vendor.base")
        sibling = self.package("sibling", "com.vendor.base.optional", ["com.vendor.base"])
        addon = self.package("addon", "com.vendor.base.addon", ["com.vendor.base"], ["com.vendor.base.optional"])
        for code in ["de", "en"]:
            self.language(base, code)
            self.language(sibling, code, [KEY])
            self.language(addon, code)
        self.options(addon)
        result = self.run_check(addon, self.manifest([addon, base, sibling]))
        self.assertEqual(result.returncode, 1)
        self.assertIn(KEY, result.stdout)
        self.assertIn("de, en", result.stdout)

    def test_missing_english_key_is_not_replaced_by_german(self):
        base, addon = self.base_and_addon()
        self.language(base, "en")
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 1)
        self.assertIn("fehlt in en", result.stdout)
        self.assertNotIn("fehlt in de", result.stdout)

    def test_dependency_language_delete_is_not_a_translation(self):
        base, addon = self.base_and_addon()
        xml = base / "language/en.xml"
        xml.write_text(
            f'<language languagecode="en"><delete><category name="wcf.acp.option">'
            f'<item name="{KEY}"/></category></delete></language>'
        )
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 1)
        self.assertIn("fehlt in en", result.stdout)
        self.assertNotIn("fehlt in de", result.stdout)

    def test_missing_german_key_is_not_replaced_by_english(self):
        base, addon = self.base_and_addon()
        self.language(base, "de")
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 1)
        self.assertIn("fehlt in de", result.stdout)

    def test_explicit_language_target_controls_catalogue(self):
        base, addon = self.base_and_addon()
        (base / "language/de.xml").unlink()
        self.language(base, "en", [KEY], "german-phrases.xml")
        xml = base / "package.xml"
        xml.write_text(xml.read_text().replace(
            '<instruction type="language" />',
            '<instruction type="language" languagecode="de">language/german-phrases.xml</instruction>'
            '<instruction type="language">language/en.xml</instruction>',
        ))
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_dependency_does_not_force_extra_locales_on_single_language_plugin(self):
        base, addon = self.base_and_addon()
        (addon / "language/de.xml").unlink()
        self.language(base, "de")
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_undeclared_dependency_language_files_do_not_hide_missing_keys(self):
        base, addon = self.base_and_addon(base_languages=False)
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 1)
        self.assertIn(KEY, result.stdout)

    def test_wrapped_dependency_and_manifest_whitelist_work(self):
        base, addon = self.base_and_addon(wrapped=True)
        manifest = self.manifest([base.parent, addon], [
            {"id": "com.vendor.base", "path": str(base.parent)},
            {"id": "com.vendor.base.addon", "path": str(addon)},
        ])
        result = self.run_check(addon, manifest)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_manifest_environment_is_supported(self):
        base, addon = self.base_and_addon()
        result = self.run_check(addon, self.manifest([base, addon]), env_manifest=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_manifest_is_visible_failure(self):
        _, addon = self.base_and_addon()
        result = self.run_check(addon, self.root / "absent.json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("nicht ausführbar", result.stderr)

    def test_root_not_in_manifest_cannot_borrow_a_different_package(self):
        base, addon = self.base_and_addon()
        result = self.run_check(addon, self.manifest([base]))
        self.assertEqual(result.returncode, 2)
        self.assertIn("gehört nicht", result.stderr)

    def test_required_cycle_is_visible_failure(self):
        base, addon = self.base_and_addon()
        self.package("base", "com.vendor.base", ["com.vendor.base.addon"])
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 2)
        self.assertIn("Zyklus", result.stderr)

    def test_standalone_package_still_checks_only_its_own_keys(self):
        base, addon = self.base_and_addon()
        result = self.run_check(addon)
        self.assertEqual(result.returncode, 1)
        self.assertIn(KEY, result.stdout)
        self.language(addon, "de", [KEY])
        self.language(addon, "en", [KEY])
        self.assertEqual(self.run_check(addon).returncode, 0)

    def test_count_reports_missing_keys_without_false_success(self):
        base, addon = self.base_and_addon()
        self.language(base, "en")
        result = self.run_check(addon, self.manifest([base, addon]), count=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(), "1")

    def test_no_language_files_cannot_make_required_keys_pass(self):
        addon = self.package("addon", "com.vendor.feature", languages=False)
        self.options(addon)
        result = self.run_check(addon)
        self.assertEqual(result.returncode, 1)
        self.assertIn("keine garantierte Sprachdatei", result.stdout)

    def test_malformed_language_file_is_visible_failure(self):
        base, addon = self.base_and_addon()
        (base / "language/de.xml").write_text("<language>")
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 2)
        self.assertIn("nicht ausführbar", result.stderr)

    def test_explicit_language_payload_uses_existing_pip_parser(self):
        base, addon = self.base_and_addon()
        xml = base / "package.xml"
        xml.write_text(xml.read_text().replace('<instruction type="language" />',
                                               '<instruction type="language">translations/*.xml</instruction>'))
        (base / "language").rename(base / "translations")
        result = self.run_check(addon, self.manifest([base, addon]))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
