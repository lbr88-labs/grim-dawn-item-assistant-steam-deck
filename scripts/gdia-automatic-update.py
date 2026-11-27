#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

from gdia_update.metadata import MetadataError, select_release, verify_release_manifest
from gdia_update.runtime import RuntimeVerifier
from gdia_update.state import UpdateLock, UpdateState
from gdia_update.storage import GenerationStore
from gdia_update.transaction import EXIT_FALLBACK_READY, EXIT_READY, EXIT_REPAIR_REQUIRED, UpdateTransaction


BASELINE_VERSION = "1.5.9816.11710"
BASELINE_BRIDGE_HASH = "b216467285fca364d91a1ceba6d6584941b2c51a8bd690d08eba4fbb4125cf5f"


def fetch(url: str, destination: Path, expected_size: int, expected_hash: str) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "gdia-steam-deck-updater/1"})
    with urllib.request.urlopen(request, timeout=10) as response, destination.open("wb") as output:
        remaining = expected_size
        while remaining:
            chunk = response.read(min(1024 * 1024, remaining))
            if not chunk:
                break
            output.write(chunk)
            remaining -= len(chunk)
    verify_artifact(destination, expected_size, expected_hash)


def verify_artifact(path: Path, expected_size: int, expected_hash: str) -> None:
    if path.stat().st_size != expected_size:
        raise ValueError("artifact size mismatch")
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
        raise ValueError("artifact hash mismatch")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture-baseline", action="store_true")
    parser.add_argument("--tool-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--program-dir", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--update-root", type=Path, required=True)
    args = parser.parse_args()

    store = GenerationStore(args.update_root)
    state = UpdateState.load(args.update_root / "state.json")
    try:
        with UpdateLock(args.update_root / "update.lock"):
            transaction = UpdateTransaction(
                args.update_root, args.program_dir, args.data_dir, store, state,
                lambda installer: subprocess.run(
                    [str(args.tool_dir / "upstream-proton"), "runinprefix", str(installer), "/S"],
                    check=True, timeout=300),
                lambda: subprocess.run([
                    sys.executable, str(args.tool_dir / "runtime-preflight.py"),
                    str(args.program_dir / "IAGrim.dll"), str(args.program_dir / "decky-bridge-manifest.json"),
                    str(args.data_dir / "settings.json")], timeout=30).returncode == 0,
                lambda: False,
            )
            recovered = transaction.recover()
            if recovered == EXIT_REPAIR_REQUIRED:
                return recovered
            if not state.active_generation:
                bridge = args.program_dir / "IAGrim.dll"
                if not bridge.is_file() or hashlib.sha256(bridge.read_bytes()).hexdigest() != BASELINE_BRIDGE_HASH:
                    print("ERROR: current bridge is not the verified baseline", file=sys.stderr)
                    return EXIT_REPAIR_REQUIRED
                baseline = store.capture("generation-1", args.program_dir, args.data_dir, protected=True)
                if not store.verify(baseline):
                    return EXIT_REPAIR_REQUIRED
                state.active_generation = state.last_working_generation = "generation-1"
                state.save()
            if args.capture_baseline:
                return EXIT_READY

            config_path = args.tool_dir / "update-config.json"
            if not config_path.exists():
                return EXIT_READY
            config = json.loads(config_path.read_text())

            try:
                api_request = urllib.request.Request(
                    config["releasesApi"], headers={"User-Agent": "gdia-steam-deck-updater/1",
                                                     "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(api_request, timeout=10) as response:
                    listing = select_release(response.read(2 * 1024 * 1024), config["repository"])
                with urllib.request.urlopen(urllib.request.Request(
                        listing.manifest_url, headers={"User-Agent": "gdia-steam-deck-updater/1"}),
                        timeout=10) as response:
                    raw_manifest = response.read(1024 * 1024)
                manifest = verify_release_manifest(
                    raw_manifest, repository=config["repository"], release_tag=listing.tag,
                    highest_sequence=state.highest_sequence, updater_version=1)
            except (OSError, ValueError, KeyError, MetadataError):
                return EXIT_READY if recovered == EXIT_READY else recovered
            state.highest_sequence = max(state.highest_sequence, manifest.sequence)
            state.save()
            failed_key = f"{manifest.release_id}:{manifest.sequence}"
            if manifest.release_id == state.active_generation or failed_key in state.failed_candidates:
                return EXIT_READY
            cache = args.update_root / "artifacts"
            cache.mkdir(parents=True, exist_ok=True)
            paths = {}
            try:
                for name, artifact in manifest.artifacts.items():
                    target = cache / artifact.sha256
                    if not target.exists():
                        temporary = target.with_suffix(".partial")
                        fetch(artifact.url, temporary, artifact.size, artifact.sha256)
                        os.replace(temporary, target)
                    verify_artifact(target, artifact.size, artifact.sha256)
                    paths[name] = target
            except (OSError, ValueError):
                return EXIT_READY
            # The transaction's runtime callback is candidate-specific and is replaced here.
            transaction.runtime = lambda: RuntimeVerifier(
                [str(args.tool_dir / "upstream-proton"), "runinprefix", "C:/Program Files/IAGD/IAGrim.exe"],
                args.data_dir / "log.txt", args.data_dir / "decky-bridge/status.json",
                cwd=args.program_dir,
            ).verify(manifest.item_assistant_version, manifest.release_id).ready
            return transaction.run(manifest, paths["installer"], paths["bridge"])
    except BlockingIOError:
        return EXIT_REPAIR_REQUIRED


if __name__ == "__main__":
    raise SystemExit(main())
