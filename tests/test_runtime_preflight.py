import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/runtime-preflight.py"


class RuntimePreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.dll = self.root / "IAGrim.dll"
        self.manifest = self.root / "decky-bridge-manifest.json"
        self.settings = self.root / "settings.json"
        self.dll.write_bytes(b"verified bridge")
        self.manifest.write_text(json.dumps({
            "itemAssistantVersion": "1.5.9816.11710",
            "patchedDllSha256": hashlib.sha256(self.dll.read_bytes()).hexdigest(),
        }), encoding="utf-8")
        self.settings.write_text(json.dumps({
            "checkUpdatesDaily": False,
            "nextUpdateCheck": "/Date(0)/",
            "unrelated": "preserved",
        }), encoding="utf-8")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def run_preflight(self):
        return subprocess.run(
            ["python3", str(SCRIPT), str(self.dll), str(self.manifest), str(self.settings)],
            text=True, capture_output=True,
        )

    def test_verified_bridge_defers_only_the_builtin_update_check(self) -> None:
        result = self.run_preflight()
        self.assertEqual(result.returncode, 0, result.stderr)
        settings = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(settings["nextUpdateCheck"], "/Date(4102444800000)/")
        self.assertEqual(settings["unrelated"], "preserved")
        self.assertTrue(self.settings.with_suffix(".json.gdia-update-backup").is_file())

    def test_mismatched_bridge_blocks_launch_without_editing_settings(self) -> None:
        before = self.settings.read_bytes()
        self.dll.write_bytes(b"upstream update replaced bridge")
        result = self.run_preflight()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("bridge verification failed", result.stderr.lower())
        self.assertEqual(self.settings.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
