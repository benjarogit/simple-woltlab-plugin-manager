#!/usr/bin/env python3
"""Generic family metadata regressions. No builds, Suite bootstrap or SQL."""
import importlib.util
import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

TOOLS = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("family_deps", TOOLS / "check-family-deps.py")
family = importlib.util.module_from_spec(spec)
spec.loader.exec_module(family)


class FamilyTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="swpm-family-tests-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def package(self, directory, identifier, version="1.0.0", requires=(), excludes=(), optional=()):
        path = self.root / directory
        path.mkdir(parents=True, exist_ok=True)
        package = ET.Element("package", {"name": identifier})
        info = ET.SubElement(package, "packageinformation")
        if version is not None:
            ET.SubElement(info, "version").text = version
        dependencies = ET.SubElement(package, "requiredpackages")
        for name, minimum in requires:
            ET.SubElement(dependencies, "requiredpackage", {"minversion": minimum}).text = name
        excluded = ET.SubElement(package, "excludedpackages")
        for name, threshold in excludes:
            ET.SubElement(excluded, "excludedpackage", {"version": threshold}).text = name
        options = ET.SubElement(package, "optionalpackages")
        for name in optional:
            ET.SubElement(options, "optionalpackage").text = name
        ET.ElementTree(package).write(path / "package.xml", encoding="unicode")
        return path

    def check(self, paths, strategy="independent"):
        manifest = self.root / "family.json"
        manifest.write_text(json.dumps({"paths": [str(p) for p in paths], "versionStrategy": strategy}))
        result, errors = family.build_family(manifest)
        self.assertEqual(bool(result.get("ok")), not errors)
        return result, errors

    def pair(self, base_version="1.0.0", addon_version="1.0.0", minimum="1.0.0", **kwargs):
        base = self.package("base", "com.vendor.base", base_version)
        addon = self.package("addon", "com.vendor.base.addon", addon_version,
                             [("com.vendor.base", minimum)], **kwargs)
        return [addon, base]

    def test_topological_order_is_dependency_first(self):
        result, errors = self.check(self.pair())
        self.assertFalse(errors)
        self.assertEqual([p["id"] for p in result["packages"]], ["com.vendor.base", "com.vendor.base.addon"])

    def test_independent_versions_and_absent_optional_are_valid(self):
        _, errors = self.check(self.pair(addon_version="2.0.0", optional=["com.vendor.optional.absent"]))
        self.assertFalse(errors)

    def test_sibling_requirements_and_exclusions(self):
        packages = self.pair()
        extra = self.package("extra", "com.vendor.extra",
                             requires=[("com.vendor.base.addon", "1.0.0")])
        result, errors = self.check([extra, *packages])
        self.assertFalse(errors)
        self.assertEqual(result["packages"][-1]["id"], "com.vendor.extra")
        self.package("base", "com.vendor.base", excludes=[("com.vendor.extra", "*")])
        _, errors = self.check([extra, *packages])
        self.assertTrue(any("com.vendor.extra" in error and "schließt" in error for error in errors))

    def test_lockstep_unequal_versions_are_invalid(self):
        _, errors = self.check(self.pair(addon_version="2.0.0"), "lockstep")
        self.assertTrue(any("lockstep" in error for error in errors))

    def test_every_package_needs_valid_native_version(self):
        for version in [None, "", "broken", "1.0", "1.0.0 RC", "1.0.0 banana 1", "1.0.0 pl 1"]:
            with self.subTest(version=version):
                _, errors = self.check(self.pair(addon_version=version), "lockstep")
                self.assertTrue(any("Paketversion" in error for error in errors))

    def test_prerelease_does_not_satisfy_stable_minimum(self):
        for version in ["1.0.0 dev 1", "1.0.0 Alpha 10", "1.0.0 Beta 2", "1.0.0 RC 99"]:
            with self.subTest(version=version):
                _, errors = self.check(self.pair(base_version=version))
                self.assertTrue(any("minversion" in error for error in errors))

    def test_prerelease_counter_matters(self):
        _, errors = self.check(self.pair(base_version="1.0.0 RC 1", minimum="1.0.0 RC 2"))
        self.assertTrue(errors)
        _, errors = self.check(self.pair(base_version="1.0.0 RC 2", minimum="1.0.0 RC 1"))
        self.assertFalse(errors)

    def test_invalid_required_version_is_rejected(self):
        _, errors = self.check(self.pair(minimum="1.0"))
        self.assertTrue(any("minversion" in error for error in errors))

    def test_exclusion_threshold_below_equal_above(self):
        for threshold, conflict in [("0.9.9", True), ("1.0.0", True), ("1.0.1", False), ("*", True)]:
            with self.subTest(threshold=threshold):
                _, errors = self.check(self.pair(excludes=[("com.vendor.base", threshold)]))
                self.assertEqual(any("schließt" in error for error in errors), conflict)

    def test_exclusion_from_base_to_addon_is_checked(self):
        paths = self.pair()
        paths[1] = self.package("base", "com.vendor.base", excludes=[("com.vendor.base.addon", "1.0.0")])
        _, errors = self.check(paths)
        self.assertTrue(any("schließt" in error for error in errors))

    def test_exclusion_prerelease_boundary_matches_native_order(self):
        _, errors = self.check(self.pair(base_version="1.0.0 RC 1", minimum="1.0.0 RC 1",
                                         excludes=[("com.vendor.base", "1.0.0")]))
        self.assertFalse(errors)
        _, errors = self.check(self.pair(excludes=[("com.vendor.base", "1.0.0 RC 1")]))
        self.assertTrue(errors)

    def test_excluded_optional_absent_package_is_not_required(self):
        _, errors = self.check(self.pair(excludes=[("com.vendor.optional.absent", "*")]))
        self.assertFalse(errors)

    def test_invalid_exclusion_version_is_rejected(self):
        _, errors = self.check(self.pair(excludes=[("com.vendor.base", "1.*")]))
        self.assertTrue(any("Ausschlussversion" in error for error in errors))

    def test_missing_exclusion_version_is_not_an_implicit_wildcard(self):
        paths = self.pair(excludes=[("com.vendor.base", "*")])
        xml = paths[0] / "package.xml"
        xml.write_text(xml.read_text().replace(' version="*"', ""))
        _, errors = self.check(paths)
        self.assertTrue(any("Ausschlussversion" in error for error in errors))

    def test_shared_framework_interval_must_be_nonempty(self):
        base = self.package("base", "com.vendor.base", requires=[("com.woltlab.wcf", "6.3.0")],
                            excludes=[("com.woltlab.wcf", "7.0.0 Alpha 1")])
        for minimum, conflict in [("6.3.0", False), ("7.0.0 Alpha 1", True), ("7.0.0", True)]:
            with self.subTest(minimum=minimum):
                addon = self.package("addon", "com.vendor.base.addon",
                                     requires=[("com.vendor.base", "1.0.0"), ("com.woltlab.wcf", minimum)])
                _, errors = self.check([addon, base])
                self.assertEqual(any("gemeinsamer Versionsbereich" in error for error in errors), conflict)

    def test_required_framework_cannot_be_excluded_entirely(self):
        base = self.package("base", "com.vendor.base", requires=[("com.woltlab.wcf", "")],
                            excludes=[("com.woltlab.wcf", "*")])
        _, errors = self.check([base])
        self.assertTrue(any("gemeinsamer Versionsbereich" in error for error in errors))

    def test_unknown_strategy_is_not_silently_independent(self):
        for strategy in ["typo-lockstep", 17, 0, False, None, "", [], {}]:
            with self.subTest(strategy=strategy):
                _, errors = self.check(self.pair(), strategy)
                self.assertTrue(any("versionStrategy" in error for error in errors))

    def test_duplicate_ids_are_rejected(self):
        base = self.package("base", "com.vendor.base")
        duplicate = self.package("duplicate", "com.vendor.base")
        _, errors = self.check([base, duplicate])
        self.assertTrue(any("Doppelte" in error for error in errors))

    def test_missing_required_package_is_rejected(self):
        addon = self.package("addon", "com.vendor.base.addon", requires=[("com.vendor.absent", "1.0.0")])
        _, errors = self.check([addon])
        self.assertTrue(any("nicht in der Familie" in error for error in errors))

    def test_cycles_are_rejected(self):
        a = self.package("a", "com.vendor.a", requires=[("com.vendor.b", "1.0.0")])
        b = self.package("b", "com.vendor.b", requires=[("com.vendor.a", "1.0.0")])
        _, errors = self.check([a, b])
        self.assertTrue(any("Zyklus" in error for error in errors))

    def test_existing_demo_fixtures_keep_expected_exit_codes(self):
        for name, code in [("swpm-family.json", 0), ("swpm-family.negative-missing.json", 2),
                           ("swpm-family.negative-orphan.json", 2)]:
            with self.subTest(manifest=name):
                result = subprocess.run(["python3", str(TOOLS / "check-family-deps.py"), "--manifest",
                                         str(TOOLS / "fixtures/family-demo" / name), "--json"],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(json.loads(result.stdout)["ok"], code == 0)

    def test_version_comparator_matches_actual_native_package(self):
        php = shutil.which("php")
        reference = os.environ.get("SWPM_TEST_WCF_FILES")
        if not reference:
            self.skipTest("Set SWPM_TEST_WCF_FILES for the optional native comparator check")
        native = Path(reference) / "lib/data/package/Package.class.php"
        self.assertIsNotNone(php, "PHP is required for the selected native comparison")
        self.assertTrue(native.is_file(), "Missing Package.class.php in selected WCF files")
        probe = self.root / "native-compare.php"
        probe.write_text('''<?php
namespace wcf\\data { class DatabaseObject {} interface ILinkableObject { public function getLink(): string; } }
namespace wcf\\system\\request { interface IRouteController { public function getTitle(): string; } }
namespace {
require $argv[1];
$pairs = json_decode(file_get_contents($argv[2]), true, flags: JSON_THROW_ON_ERROR);
echo json_encode(array_map(fn($pair) => \\wcf\\data\\package\\Package::compareVersion($pair[0], $pair[1], '>='), $pairs));
}
''')
        versions = ["0.9.9", "1.0.0 dev 1", "1.0.0 dev 2", "1.0.0 Alpha 1", "1.0.0 Beta 1",
                    "1.0.0 RC 1", "1.0.0 RC 2", "1.0.0", "1.0.0 pl 1", "1.0.1", "2.0.0"]
        pairs = list(itertools.product(versions, repeat=2))
        data = self.root / "pairs.json"
        data.write_text(json.dumps(pairs))
        result = subprocess.run([php, str(probe), str(native), str(data)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([family.version_gte(a, b) for a, b in pairs], json.loads(result.stdout))


if __name__ == "__main__":
    unittest.main()
