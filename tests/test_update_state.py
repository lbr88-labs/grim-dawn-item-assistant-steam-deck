import tempfile
import unittest
from pathlib import Path

from scripts.gdia_update.state import UpdateLock, UpdateState


class StateTests(unittest.TestCase):
    def test_state_is_atomic_and_lock_is_exclusive(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = UpdateState(root / "state.json")
            state.active_generation = "generation-1"
            state.highest_sequence = 4
            state.save()
            loaded = UpdateState.load(root / "state.json")
            self.assertEqual((loaded.active_generation, loaded.highest_sequence), ("generation-1", 4))
            self.assertFalse((root / "state.json.new").exists())
            with UpdateLock(root / "update.lock"):
                with self.assertRaises(BlockingIOError):
                    with UpdateLock(root / "update.lock"):
                        pass


if __name__ == "__main__":
    unittest.main()
