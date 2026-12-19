import unittest

from scripts.check_repository import check_paths, check_text, is_text


class RepositoryChecksTests(unittest.TestCase):
    def test_valid_paths(self):
        self.assertEqual(check_paths(["src/a.py", "src/b.py"]), [])

    def test_path_checks(self):
        errors = check_paths(["Src/a.py", "src/b.py", "White Space.py", "caf\u00e9.py"])
        self.assertTrue(any("case-insensitive collision" in error for error in errors))
        self.assertTrue(any("whitespace" in error for error in errors))
        self.assertTrue(any("non-ASCII" in error for error in errors))

    def test_case_only_file_collision(self):
        self.assertTrue(check_paths(["src/Test.py", "src/test.py"]))

    def test_text_checks(self):
        self.assertEqual(check_text("good.py", "caf\u00e9".encode("utf-8")), [])
        self.assertIn("invalid UTF-8", check_text("bad.py", b"\xff")[0])
        self.assertIn("BOM", check_text("bad.py", b"\xef\xbb\xbftext")[0])
        self.assertIn("not NFC", check_text("bad.py", "cafe\u0301".encode("utf-8"))[0])

    def test_binary_files_are_not_decoded(self):
        self.assertFalse(is_text("favicon.ico"))
        self.assertTrue(is_text("config.yaml.in"))
        self.assertTrue(is_text("src/.gitignore"))
