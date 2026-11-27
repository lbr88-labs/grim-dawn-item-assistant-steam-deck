import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.gdia_update.metadata import ReleaseManifest
from scripts.gdia_update.state import UpdateState
from scripts.gdia_update.storage import GenerationStore
from scripts.gdia_update.transaction import EXIT_FALLBACK_READY, EXIT_READY, UpdateTransaction


class TransactionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.program, self.data = self.root / "program", self.root / "data"
        self.program.mkdir(); self.data.mkdir()
        (self.program / "IAGrim.dll").write_bytes(b"old bridge")
        (self.program / "IAGrim.exe").write_bytes(b"old exe")
        (self.data / "userdata.db").write_bytes(b"old data")
        self.store = GenerationStore(self.root / "update")
        baseline = self.store.capture("generation-1", self.program, self.data, protected=True)
        self.state = UpdateState(self.root / "update/state.json", "generation-1", "generation-1")
        self.state.save()
        self.bridge = self.root / "bridge.zip"
        with zipfile.ZipFile(self.bridge, "w") as archive:
            archive.writestr("IAGrim.dll", b"new bridge")
            archive.writestr("bridge-manifest.json", "{}")
        self.manifest = ReleaseManifest(2, "release-2", "2.0", "f" * 40,
                                        hashlib.sha256(b"official dll").hexdigest(),
                                        hashlib.sha256(b"new bridge").hexdigest(), 1, {}, {})

    def tearDown(self) -> None:
        self.temp.cleanup()

    def install_official(self, _: Path) -> None:
        (self.program / "IAGrim.exe").write_bytes(b"new exe")
        (self.program / "IAGrim.dll").write_bytes(b"official dll")
        (self.data / "userdata.db").write_bytes(b"new data")

    def transaction(self, *, preflight=lambda: True, runtime=lambda: True) -> UpdateTransaction:
        return UpdateTransaction(self.root / "update", self.program, self.data, self.store, self.state,
                                 self.install_official, preflight, runtime)

    def test_success_commits_candidate_generation(self) -> None:
        result = self.transaction().run(self.manifest, self.root / "installer.exe", self.bridge)
        self.assertEqual(result, EXIT_READY)
        self.assertEqual((self.program / "IAGrim.dll").read_bytes(), b"new bridge")
        self.assertEqual(self.state.active_generation, "release-2")
        self.assertTrue(self.store.verify(self.store.generation("release-2")))

    def test_post_mutation_failure_restores_complete_baseline(self) -> None:
        (self.data / "userdata.db").write_bytes(b"new items since baseline")
        result = self.transaction(runtime=lambda: False).run(
            self.manifest, self.root / "installer.exe", self.bridge)
        self.assertEqual(result, EXIT_FALLBACK_READY)
        self.assertEqual((self.program / "IAGrim.dll").read_bytes(), b"old bridge")
        self.assertEqual((self.data / "userdata.db").read_bytes(), b"new items since baseline")
        self.assertIn("release-2:2", self.state.failed_candidates)

    def test_bridge_archive_rejects_symlink_and_expansion_bomb(self) -> None:
        import stat
        with zipfile.ZipFile(self.bridge, "w") as archive:
            info = zipfile.ZipInfo("IAGrim.dll")
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, "target")
            archive.writestr("bridge-manifest.json", "{}")
        result = self.transaction().run(self.manifest, self.root / "installer.exe", self.bridge)
        self.assertEqual(result, EXIT_FALLBACK_READY)


if __name__ == "__main__":
    unittest.main()
