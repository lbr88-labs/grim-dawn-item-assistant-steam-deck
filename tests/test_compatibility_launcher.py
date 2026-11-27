import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class CompatibilityLauncherTests(unittest.TestCase):
    def test_automatic_updater_runs_before_runtime_preflight(self) -> None:
        launcher = (ROOT / "compatibility-tool/proton").read_text(encoding="utf-8")
        update = launcher.index("gdia-automatic-update.py")
        preflight = launcher.index("runtime-preflight.py")
        self.assertLess(update, preflight)
        self.assertIn('update_status', launcher)
        self.assertIn('"$update_status" -ne 0 && "$update_status" -ne 10', launcher)

    def test_installer_packages_updater_modules(self) -> None:
        installer = (ROOT / "scripts/install-compatibility-tool.sh").read_text(encoding="utf-8")
        self.assertIn("gdia-automatic-update.py", installer)
        self.assertIn("gdia_update", installer)

    def test_launcher_does_not_force_webview2_software_rendering(self) -> None:
        launcher = (ROOT / "compatibility-tool/proton").read_text(encoding="utf-8")
        self.assertNotIn("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", launcher)
        self.assertNotIn("--disable-gpu", launcher)


if __name__ == "__main__":
    unittest.main()
