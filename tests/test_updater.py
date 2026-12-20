import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import updater


class UpdaterTests(unittest.TestCase):
    def test_version_compare(self):
        self.assertTrue(updater.is_newer("v1.1.0", "1.0.2"))
        self.assertFalse(updater.is_newer("1.0.2", "1.0.2"))
        self.assertFalse(updater.is_newer("1.0.1", "1.0.2"))

    def test_check_update_installed_selects_setup(self):
        payload = {
            "tag_name": "v1.1.0",
            "name": "v1.1.0",
            "body": "notes",
            "html_url": "https://github.com/example/release",
            "assets": [
                {"name": "QuotaIsland.exe", "browser_download_url": "https://example.com/exe", "digest": "sha256:" + "a" * 64, "size": 10},
                {"name": "QuotaIsland-Setup-1.1.0.exe", "browser_download_url": "https://example.com/setup", "digest": "sha256:" + "b" * 64, "size": 20},
            ],
        }
        with mock.patch.object(updater, "_run_curl", return_value=json.dumps(payload)), mock.patch.object(updater, "_installed_mode", return_value=True):
            info = updater.check_update("1.0.2")
        self.assertTrue(info["update_available"])
        self.assertEqual(info["mode"], "installed")
        self.assertEqual(info["asset"]["name"], "QuotaIsland-Setup-1.1.0.exe")

    def test_check_update_portable_selects_exe(self):
        payload = {
            "tag_name": "v1.1.0",
            "assets": [{"name": "QuotaIsland.exe", "browser_download_url": "https://example.com/exe", "digest": "sha256:" + "a" * 64, "size": 10}],
        }
        with mock.patch.object(updater, "_run_curl", return_value=json.dumps(payload)), mock.patch.object(updater, "_installed_mode", return_value=False):
            info = updater.check_update("1.0.2")
        self.assertEqual(info["mode"], "portable")
        self.assertEqual(info["asset"]["name"], "QuotaIsland.exe")

    def test_download_verifies_sha256(self):
        content = b"update-package"
        digest = hashlib.sha256(content).hexdigest()
        info = {"latest": "1.1.0", "asset": {"name": "QuotaIsland.exe", "url": "https://example.com/exe", "digest": "sha256:" + digest}}

        def fake_curl(args, timeout=60):
            output = Path(args[args.index("--output") + 1])
            output.write_bytes(content)
            return ""

        with tempfile.TemporaryDirectory() as temp_dir, mock.patch.object(updater.tempfile, "gettempdir", return_value=temp_dir), mock.patch.object(updater, "_run_curl", side_effect=fake_curl):
            path = updater.download_update(info)
            self.assertEqual(Path(path).read_bytes(), content)

    def test_download_rejects_bad_digest(self):
        content = b"update-package"
        info = {"latest": "1.1.0", "asset": {"name": "QuotaIsland.exe", "url": "https://example.com/exe", "digest": "sha256:" + "0" * 64}}

        def fake_curl(args, timeout=60):
            output = Path(args[args.index("--output") + 1])
            output.write_bytes(content)
            return ""

        with tempfile.TemporaryDirectory() as temp_dir, mock.patch.object(updater.tempfile, "gettempdir", return_value=temp_dir), mock.patch.object(updater, "_run_curl", side_effect=fake_curl):
            with self.assertRaises(updater.UpdateError):
                updater.download_update(info)

    def test_schedule_apply_writes_helper_and_detaches(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            package = Path(temp_dir) / "QuotaIsland-Setup-1.1.0.exe"
            package.write_bytes(b"setup")
            with mock.patch.object(updater.subprocess, "Popen") as popen:
                script = updater.schedule_apply(str(package), {"mode": "installed", "latest": "1.1.0"})
            text = Path(script).read_text(encoding="utf-8")
            self.assertIn("/VERYSILENT", text)
            self.assertIn("Start-Process", text)
            popen.assert_called_once()


if __name__ == "__main__":
    unittest.main()
