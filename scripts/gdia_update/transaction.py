from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Callable

from .metadata import ReleaseManifest
from .state import UpdateState
from .storage import GenerationStore


EXIT_READY = 0
EXIT_FALLBACK_READY = 10
EXIT_REPAIR_REQUIRED = 20


class UpdateTransaction:
    def __init__(self, update_root: Path, program: Path, data: Path, store: GenerationStore,
                 state: UpdateState, install_official: Callable[[Path], None],
                 preflight: Callable[[], bool], runtime: Callable[[], bool]):
        self.update_root = update_root
        self.program = program
        self.data = data
        self.store = store
        self.state = state
        self.install_official = install_official
        self.preflight = preflight
        self.runtime = runtime
        self.journal = update_root / "transaction.json"
        self.rollback_generation = ""
        self.sequence = 0

    def _phase(self, phase: str, release_id: str) -> None:
        self.update_root.mkdir(parents=True, exist_ok=True)
        temporary = self.journal.with_suffix(".new")
        temporary.write_text(json.dumps({"schemaVersion": 1, "phase": phase,
                                         "releaseId": release_id,
                                         "previous": self.state.last_working_generation,
                                         "rollbackGeneration": self.rollback_generation,
                                         "sequence": self.sequence}) + "\n")
        os.replace(temporary, self.journal)

    @staticmethod
    def _extract_bridge(archive_path: Path, destination: Path) -> None:
        with zipfile.ZipFile(archive_path) as archive:
            expanded = 0
            for entry in archive.infolist():
                path = PurePosixPath(entry.filename)
                mode = entry.external_attr >> 16
                file_type = stat.S_IFMT(mode)
                expanded += entry.file_size
                if (path.is_absolute() or ".." in path.parts or stat.S_ISLNK(mode) or
                        (file_type and not (stat.S_ISREG(mode) or stat.S_ISDIR(mode))) or
                        entry.file_size > 64 * 1024 * 1024 or expanded > 128 * 1024 * 1024):
                    raise ValueError("unsafe bridge archive")
            archive.extractall(destination)

    def _rollback(self, release_id: str, reason: str) -> int:
        try:
            rollback_name = self.rollback_generation
            if not rollback_name and self.journal.exists():
                rollback_name = json.loads(self.journal.read_text()).get("rollbackGeneration", "")
            previous = self.store.generation(rollback_name or self.state.last_working_generation)
            self.store.restore(previous, self.program, self.data)
            if not self.store.verify(previous) or not self.store.verify_live(previous, self.program, self.data):
                return EXIT_REPAIR_REQUIRED
            if not self.preflight():
                return EXIT_REPAIR_REQUIRED
            sequence = json.loads(self.journal.read_text()).get("sequence", 0) if self.journal.exists() else 0
            self.state.failed_candidates[f"{release_id}:{sequence}"] = reason
            self.state.active_generation = self.state.last_working_generation
            self.state.save()
            self.journal.unlink(missing_ok=True)
            return EXIT_FALLBACK_READY
        except Exception:
            return EXIT_REPAIR_REQUIRED

    def recover(self) -> int:
        if not self.journal.exists():
            return EXIT_READY
        try:
            raw = json.loads(self.journal.read_text())
            self.rollback_generation = raw.get("rollbackGeneration", "")
            self.sequence = raw.get("sequence", 0)
            return self._rollback(raw.get("releaseId", "interrupted"), "interrupted transaction")
        except Exception:
            return EXIT_REPAIR_REQUIRED

    def run(self, manifest: ReleaseManifest, installer: Path, bridge_archive: Path) -> int:
        if f"{manifest.release_id}:{manifest.sequence}" in self.state.failed_candidates:
            return EXIT_FALLBACK_READY
        previous = self.store.generation(self.state.last_working_generation)
        if not self.store.verify(previous):
            return EXIT_REPAIR_REQUIRED
        if not self.store.has_capacity(self.program, self.data):
            return EXIT_FALLBACK_READY
        self.rollback_generation = f"rollback-{manifest.sequence}-{manifest.release_id}"
        self.sequence = manifest.sequence
        rollback = self.store.capture(self.rollback_generation, self.program, self.data, protected=True)
        if not self.store.verify(rollback):
            return EXIT_REPAIR_REQUIRED
        self._phase("install-official", manifest.release_id)
        try:
            self.install_official(installer)
            original = hashlib.sha256((self.program / "IAGrim.dll").read_bytes()).hexdigest()
            if original != manifest.original_dll_sha256:
                raise ValueError("official DLL hash mismatch")
            self._phase("install-bridge", manifest.release_id)
            with tempfile.TemporaryDirectory(prefix="gdia-bridge-") as directory:
                staged = Path(directory)
                self._extract_bridge(bridge_archive, staged)
                dll = staged / "IAGrim.dll"
                if hashlib.sha256(dll.read_bytes()).hexdigest() != manifest.patched_dll_sha256:
                    raise ValueError("bridge DLL hash mismatch")
                temporary = self.program / ".IAGrim.dll.gdia-new"
                shutil.copy2(dll, temporary)
                os.replace(temporary, self.program / "IAGrim.dll")
                manifest_file = staged / "bridge-manifest.json"
                if manifest_file.exists():
                    shutil.copy2(manifest_file, self.program / "decky-bridge-manifest.json")
            self._phase("preflight", manifest.release_id)
            if not self.preflight():
                raise RuntimeError("candidate preflight failed")
            self._phase("controlled-startup", manifest.release_id)
            if not self.runtime():
                raise RuntimeError("candidate startup failed")
            self._phase("commit", manifest.release_id)
            candidate = self.store.capture(manifest.release_id, self.program, self.data, protected=False)
            if not self.store.verify(candidate):
                raise RuntimeError("candidate generation verification failed")
            self.state.active_generation = manifest.release_id
            self.state.last_working_generation = manifest.release_id
            self.state.highest_sequence = manifest.sequence
            self.state.save()
            self.journal.unlink(missing_ok=True)
            return EXIT_READY
        except Exception as error:
            return self._rollback(manifest.release_id, str(error))
