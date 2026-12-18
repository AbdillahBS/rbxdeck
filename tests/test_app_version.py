"""Perbandingan versi untuk pengecekan update."""
import unittest

from tests import helpers  # noqa: F401
import app_version as V


class VersionTest(unittest.TestCase):
    def test_is_newer(self):
        self.assertTrue(V.is_newer("1.4", "1.3"))
        self.assertTrue(V.is_newer("1.3.1", "1.3"))
        self.assertTrue(V.is_newer("1.10", "1.9"))
        self.assertFalse(V.is_newer("1.3", "1.3"))
        self.assertFalse(V.is_newer("1.2", "1.3"))
        self.assertFalse(V.is_newer("", "1.3"))
        self.assertFalse(V.is_newer("abc", "1.3"))

    def test_changelog_matches_version(self):
        self.assertEqual(V.CHANGELOG[0]["version"], V.VERSION)
        for item in V.CHANGELOG:
            self.assertTrue(item["notes"], item["version"])


if __name__ == "__main__":
    unittest.main()
