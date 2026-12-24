#!/usr/bin/env python3
"""Trusted tiny two-patch fixture for the shared recipe audit machinery."""
import difflib
import hashlib
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
AUDIT = ROOT / "tools/cloud/check-recipe.py"
HELPER = ROOT / "tools/system/kernel.sh"
verify_cache = runpy.run_path(str(AUDIT))["verify_cache"]


def patch_text(old, new):
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                        fromfile="a/notes.txt", tofile="b/notes.txt"))


class RecipeAudit(unittest.TestCase):
    def test_conflicting_scope_is_rejected_before_cache_lookup(self):
        for scope, flag, value in (("apps", "--kernel-profile", "default"),
                                   ("cores", "--app-component", "frontend"),
                                   ("kernel", "--core", "gearsystem")):
            with tempfile.TemporaryDirectory() as tmp:
                missing = Path(tmp) / "not-created"
                got = subprocess.run(["python3", "-B", AUDIT, "--inputs", missing,
                                      "--scope", scope, flag, value], text=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     timeout=15)
                self.assertEqual(got.returncode, 2, got.stdout)
                self.assertIn(flag + " requires --scope", got.stdout)
                self.assertFalse(missing.exists())

    def test_real_order_and_changed_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = "top\nanchor\nold\nbottom\nend\n"
            middle = old.replace("old", "middle")
            new = middle.replace("middle", "new")
            first, second = root / "01.patch", root / "02.patch"
            first.write_text(patch_text(old, middle))
            second.write_text(patch_text(middle, new))
            notes = root / "notes.txt"

            def apply(a, b):
                notes.write_text(old)
                return subprocess.run(["bash", "-euc",
                                       'source "$1"; recipe_patch "$2" -p1 --fuzz=0; '
                                       'recipe_patch "$3" -p1 --fuzz=0',
                                       "fixture", HELPER, a, b], cwd=root, text=True,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      timeout=15)

            got = apply(first, second)
            self.assertEqual(got.returncode, 0, got.stdout)
            self.assertEqual(notes.read_text(), new)
            self.assertLess(got.stdout.index("Applying patch: " + str(first)),
                            got.stdout.index("Applying patch: " + str(second)))

            got = apply(second, first)
            self.assertNotEqual(got.returncode, 0)
            self.assertIn("Applying patch: " + str(second), got.stdout)
            self.assertNotIn("Applying patch: " + str(first), got.stdout)

            second.write_text(second.read_text().replace(" anchor", " missing"))
            got = apply(first, second)
            self.assertNotEqual(got.returncode, 0)
            self.assertIn("Applying patch: " + str(second), got.stdout)
            # GNU patch: "Hunk #1 FAILED". macOS words it differently.
            self.assertRegex(got.stdout, "(?i)hunks? .*fail|fail.* hunk")
            self.assertEqual(notes.read_text(), middle)

    def test_cache_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = b"verified archive fixture"
            record = {"file": "boot/source.tgz", "sha256": hashlib.sha256(data).hexdigest()}
            work = root / "never-extracted"
            with self.assertRaisesRegex(ValueError, "missing"):
                verify_cache(root, [record])
            source = root / record["file"]
            source.parent.mkdir()
            source.write_bytes(data)
            verify_cache(root, [record])
            source.write_bytes(data + b"!")
            with self.assertRaisesRegex(ValueError, "mismatch"):
                verify_cache(root, [record])
            source.unlink()
            source.symlink_to(__file__)
            with self.assertRaisesRegex(ValueError, "symlink"):
                verify_cache(root, [record])
            # The real CLI rejects missing pinned inputs before creating
            # the scratch work directory or starting kernel.sh.
            got = subprocess.run(["python3", "-B", AUDIT, "--inputs", root,
                                  "--work-parent", work], text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15)
            self.assertNotEqual(got.returncode, 0)
            self.assertIn("boot/linux.tar.xz: missing", got.stdout)
            self.assertIn("patches.tgz: missing", got.stdout)
            self.assertFalse(work.exists())


if __name__ == "__main__":
    unittest.main()
