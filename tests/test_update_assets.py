import unittest
from app.update_assets import asset_name, select_asset


class UpdateAssetsTest(unittest.TestCase):
    def test_platform_names(self):
        cases = [
            ("win32", "AMD64", "LiveRecorder-Setup-1.2.3-x64.exe"),
            ("win32", "ARM64", "LiveRecorder-Setup-1.2.3-arm64.exe"),
            ("darwin", "x86_64", "LiveRecorder-darwin-x86_64.zip"),
            ("darwin", "arm64", "LiveRecorder-darwin-arm64.zip"),
            ("linux", "x86_64", "LiveRecorder-linux-x86_64.tar.gz"),
            ("linux", "aarch64", "LiveRecorder-linux-aarch64.tar.gz"),
        ]
        for system, machine, expected in cases:
            with self.subTest(system=system, machine=machine):
                self.assertEqual(asset_name("v1.2.3", system, machine), expected)

    def test_missing_asset(self):
        self.assertIsNone(select_asset({"tag_name": "v1.2.3", "assets": []}, "darwin", "arm64"))
        self.assertIsNone(asset_name("v1.2.3", "unknown", "arm64"))

    def test_select_exact_asset(self):
        release = {"tag_name": "v1.2.3", "assets": [
            {"name": "LiveRecorder-darwin-arm64.zip", "browser_download_url": "https://example.com/package", "size": 123}
        ]}
        self.assertEqual(select_asset(release, "darwin", "arm64")["size"], 123)


if __name__ == "__main__":
    unittest.main()
