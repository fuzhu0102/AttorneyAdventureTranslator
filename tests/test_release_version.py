import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("release_version_test", root / "prepare_release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

class ReleaseVersionTests(unittest.TestCase):
    def test_release_name_and_windows_resource_match(self):
        name = f"AttorneyAdventureTranslator-v{release.APP_VERSION}"
        self.assertEqual(release.APP_BASENAME, name)
        with TemporaryDirectory() as folder, patch.object(release, "BUILD", Path(folder)):
            release.write_version_resource()
            resource = (release.BUILD / "version-info.txt").read_text(encoding="utf-8")
        self.assertIn(f"StringStruct('OriginalFilename', '{name}.exe')", resource)
        for field in ("FileVersion", "ProductVersion"):
            self.assertIn(f"StringStruct('{field}', '{release.APP_VERSION}')", resource)
        self.assertIn("flags=2," if "-beta." in release.APP_VERSION else "flags=0,", resource)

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
