import tempfile
import unittest
from pathlib import Path

from scripts.gdia_update.storage import GenerationStore


class StorageTests(unittest.TestCase):
    def test_capture_verify_and_restore_complete_pair(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            program, data = root / "live-program", root / "live-data"
            program.mkdir(); data.mkdir()
            (program / "IAGrim.dll").write_bytes(b"working bridge")
            (data / "userdata.db").write_bytes(b"items")
            store = GenerationStore(root / "update")
            generation = store.capture("generation-1", program, data, protected=True)
            self.assertTrue(store.verify(generation))
            (program / "IAGrim.dll").write_bytes(b"broken")
            (data / "userdata.db").write_bytes(b"changed")
            store.restore(generation, program, data)
            self.assertEqual((program / "IAGrim.dll").read_bytes(), b"working bridge")
            self.assertEqual((data / "userdata.db").read_bytes(), b"items")

    def test_generation_name_cannot_escape_store(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                GenerationStore(Path(directory)).generation("../escape")


if __name__ == "__main__":
    unittest.main()
