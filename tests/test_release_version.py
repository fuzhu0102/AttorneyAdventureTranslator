import importlib.util
from pathlib import Path
import unittest

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("release_version_test", root / "prepare_release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

class ReleaseVersionTests(unittest.TestCase):
    def test_three_four_and_beta_versions(self):
        for version, expected in (("0.1.8", (0,1,8,0)), ("0.1.8.1", (0,1,8,1)), ("0.1.8-beta.23", (0,1,8,23))):
            with self.subTest(version=version):
                self.assertEqual(release.windows_version(version), expected)

    def test_invalid_versions_are_rejected(self):
        for version in ("0.1", "0.1.8.1-beta.2", "0.1.8.65536", "0.1.8-beta.65536", "0.1.8.1.2"):
            with self.subTest(version=version), self.assertRaises(ValueError):
                release.windows_version(version)

if __name__ == "__main__":
    unittest.main()
