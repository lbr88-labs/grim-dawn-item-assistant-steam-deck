from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from pathlib import Path


class GenerationStore:
    MIN_FREE_BYTES = 2 * 1024 * 1024 * 1024

    def __init__(self, root: Path):
        self.root = root.resolve()
        self.generations = self.root / "generations"
        self.generations.mkdir(parents=True, exist_ok=True)

    def generation(self, name: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
            raise ValueError("invalid generation name")
        return self.generations / name

    @staticmethod
    def _inventory(root: Path) -> dict[str, dict[str, int | str]]:
        result = {}
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            relative = path.relative_to(root).as_posix()
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            result[relative] = {"sha256": digest, "size": path.stat().st_size}
        return result

    def capture(self, name: str, program: Path, data: Path, *, protected: bool = False) -> Path:
        target = self.generation(name)
        if target.exists():
            if self.verify(target):
                return target
            raise ValueError("existing generation is invalid")
        staging = target.with_name(target.name + ".new")
        if staging.exists():
            shutil.rmtree(staging)
        shutil.copytree(program, staging / "program")
        shutil.copytree(data, staging / "user-data")
        manifest = {
            "schemaVersion": 1,
            "protected": protected,
            "program": self._inventory(staging / "program"),
            "userData": self._inventory(staging / "user-data"),
        }
        (staging / "inventory.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
        os.replace(staging, target)
        return target

    def verify(self, generation: Path) -> bool:
        try:
            manifest = json.loads((generation / "inventory.json").read_text())
            return (manifest["program"] == self._inventory(generation / "program") and
                    manifest["userData"] == self._inventory(generation / "user-data"))
        except (OSError, KeyError, json.JSONDecodeError):
            return False

    def verify_live(self, generation: Path, program: Path, data: Path) -> bool:
        try:
            manifest = json.loads((generation / "inventory.json").read_text())
            return (manifest["program"] == self._inventory(program) and
                    manifest["userData"] == self._inventory(data))
        except (OSError, KeyError, json.JSONDecodeError):
            return False

    def has_capacity(self, program: Path, data: Path) -> bool:
        required = sum(item.stat().st_size for root in (program, data)
                       for item in root.rglob("*") if item.is_file())
        usage = shutil.disk_usage(self.root)
        return usage.free - required >= self.MIN_FREE_BYTES

    def restore(self, generation: Path, program: Path, data: Path) -> None:
        if not self.verify(generation):
            raise ValueError("generation verification failed")
        for source, destination in ((generation / "program", program), (generation / "user-data", data)):
            staging = destination.with_name(destination.name + ".restore-new")
            if staging.exists():
                shutil.rmtree(staging)
            shutil.copytree(source, staging)
            if destination.exists():
                shutil.rmtree(destination)
            os.replace(staging, destination)
