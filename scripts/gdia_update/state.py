from __future__ import annotations

import fcntl
import json
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class UpdateState:
    path: Path
    active_generation: str = ""
    last_working_generation: str = ""
    highest_sequence: int = 0
    failed_candidates: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> "UpdateState":
        if not path.exists():
            return cls(path)
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(path, raw.get("activeGeneration", ""), raw.get("lastWorkingGeneration", ""),
                   raw.get("highestSequence", 0), raw.get("failedCandidates", {}))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".new")
        temporary.write_text(json.dumps({
            "schemaVersion": 1,
            "activeGeneration": self.active_generation,
            "lastWorkingGeneration": self.last_working_generation,
            "highestSequence": self.highest_sequence,
            "failedCandidates": self.failed_candidates,
        }, indent=2) + "\n", encoding="utf-8")
        with temporary.open("rb") as handle:
            os.fsync(handle.fileno())
        os.replace(temporary, self.path)


class UpdateLock:
    def __init__(self, path: Path):
        self.path = path
        self.handle = None

    def __enter__(self) -> "UpdateLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+")
        try:
            fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.handle.close()
            self.handle = None
            raise
        return self

    def __exit__(self, *_: object) -> None:
        if self.handle is not None:
            fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
            self.handle.close()
