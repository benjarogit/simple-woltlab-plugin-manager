#!/usr/bin/env python3
"""Regression test: missing <excludedpackages> must not break numeric validation."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
VALIDATE = TOOLS / "validate-plugin.sh"


def make_reference_root(base: Path) -> tuple[Path, Path]:
    root = base / "references" / "6.3"
    root.mkdir(parents=True)
    rows = []
    for name in ("woltlab-github", "woltlab-docs", "woltlab-d-ts"):
        repo = root / name
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.invalid"], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.name", "SWPM Test"], check=True)
        if name == "woltlab-github":
            core = repo / "wcfsetup/install/files/lib/system/WCF.class.php"
            core.parent.mkdir(parents=True)
            core.write_text("<?php define('WCF_VERSION', '6.3.0 dev 1');\n", encoding="utf-8")
        else:
            (repo / "README.md").write_text("fixture\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "fixture"], check=True)
        origin = f"https://example.invalid/{name}.git"
        subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", origin], check=True)
        commit = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        rows.append({
            "name": name,
            "path": str(repo.resolve()),
            "branch": "6.3",
            "local_commit": commit,
            "url": origin,
        })
    lock = {"schema": 1, "line": "6.3", "references": rows}
    (root / "reference-lock.json").write_text(json.dumps(lock), encoding="utf-8")
    return root, base / "plugin"


class ValidateExcludedPackagesTests(unittest.TestCase):
    def test_missing_excludedpackages_warns_without_shell_integer_error(self):
        with tempfile.TemporaryDirectory(prefix="swpm-no-excluded-") as tmp:
            base = Path(tmp)
            refs, plugin = make_reference_root(base)
            plugin.mkdir()
            (plugin / "package.xml").write_text(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<package name="com.vendor.sample">\n'
                '  <packageinformation>\n'
                '    <packagename>Sample</packagename>\n'
                '    <version>1.0.0</version>\n'
                '  </packageinformation>\n'
                '  <requiredpackages>\n'
                '    <requiredpackage minversion="6.3.0 dev 1">com.woltlab.wcf</requiredpackage>\n'
                '  </requiredpackages>\n'
                '  <instructions type="install"/>\n'
                '</package>\n',
                encoding="utf-8",
            )
            env = os.environ.copy()
            env["WOLTLAB_REFERENCES_ROOT"] = str(refs)
            env["WOLTLAB_REF_LINE"] = "6.3"
            result = subprocess.run(
                ["bash", str(VALIDATE), "--strict", str(plugin)],
                capture_output=True,
                text=True,
                timeout=90,
                env=env,
            )
            output = result.stdout + result.stderr
            self.assertNotIn("Ganzzahl erwartet", output)
            self.assertNotIn("integer expression expected", output)
            self.assertIn("excludedpackages fehlt", output)


if __name__ == "__main__":
    unittest.main()
