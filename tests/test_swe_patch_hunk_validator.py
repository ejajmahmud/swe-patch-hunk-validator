"""Unit tests for swe-patch-hunk-validator."""
import io
import json
import unittest
from contextlib import redirect_stdout

from swe_patch_hunk_validator import PatchValidationError, validate_and_apply_patch
from swe_patch_hunk_validator.cli import main as cli_main


class TestSwePatchHunkValidator(unittest.TestCase):
    def test_valid_patch_dry_run_updates_virtual_file(self) -> None:
        patch = (
            "--- a/app.py\n"
            "+++ b/app.py\n"
            "@@ -1,3 +1,3 @@\n"
            " a = 1\n"
            "-b = 2\n"
            "+b = 20\n"
            " c = 3\n"
        )
        rep = validate_and_apply_patch(patch, {"app.py": "a = 1\nb = 2\nc = 3\n"})
        self.assertTrue(rep.valid)
        self.assertEqual(rep.patched_files["app.py"], "a = 1\nb = 20\nc = 3\n")

    def test_detects_hunk_line_count_mismatch(self) -> None:
        bad = "--- a/app.py\n+++ b/app.py\n@@ -1,5 +1,3 @@\n a = 1\n-b = 2\n+b = 9\n c = 3\n"
        rep = validate_and_apply_patch(bad)
        self.assertFalse(rep.valid)
        self.assertIn("HUNK_OLD_COUNT_MISMATCH", {i.code for i in rep.issues})

    def test_blocks_path_traversal_attack(self) -> None:
        evil = "--- a/../../etc/passwd\n+++ b/../../etc/passwd\n@@ -1,1 +1,1 @@\n-x\n+y\n"
        rep = validate_and_apply_patch(evil, {})
        self.assertFalse(rep.valid)
        self.assertIn("PATH_TRAVERSAL", {i.code for i in rep.issues})

    def test_detects_stale_context_mismatch_and_supports_fuzz(self) -> None:
        patch = "--- a/f.py\n+++ b/f.py\n@@ -1,3 +1,3 @@\n x\n-old\n+new\n z\n"
        # Shifted down by 2 lines -> succeeds with fuzz=3, fails with fuzz=0
        shifted_src = "# hdr1\n# hdr2\nx\nold\nz\n"
        self.assertTrue(validate_and_apply_patch(patch, {"f.py": shifted_src}, max_fuzz_offset=3).valid)
        rep_strict = validate_and_apply_patch(patch, {"f.py": shifted_src}, max_fuzz_offset=0)
        self.assertFalse(rep_strict.valid)
        self.assertEqual(rep_strict.issues[0].code, "CONTEXT_MISMATCH")

    def test_new_file_and_empty_patch_error(self) -> None:
        new_patch = "--- /dev/null\n+++ b/new.txt\n@@ -0,0 +1,2 @@\n+hello\n+world\n"
        rep = validate_and_apply_patch(new_patch, {})
        self.assertTrue(rep.valid)
        self.assertEqual(rep.patched_files["new.txt"], "hello\nworld\n")
        with self.assertRaises(PatchValidationError):
            validate_and_apply_patch("   ")

    def test_cli_demo_json_passes(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli_main(["--demo", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertTrue(data["valid"])
        self.assertEqual(data["patched_files"], ["src/calc.py"])
