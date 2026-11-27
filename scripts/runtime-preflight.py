#!/usr/bin/env python3
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path


MANAGED_NEXT_UPDATE_CHECK = "/Date(4102444800000)/"


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> None:
    if len(sys.argv) != 4:
        fail("usage: runtime-preflight.py IAGRIM_DLL BRIDGE_MANIFEST SETTINGS_JSON")

    dll, manifest_path, settings_path = map(Path, sys.argv[1:])
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        expected = manifest["patchedDllSha256"]
    except (OSError, KeyError, json.JSONDecodeError) as error:
        fail(f"bridge verification failed: invalid manifest: {error}")

    if not dll.is_file():
        fail(f"bridge verification failed: missing {dll}")
    actual = hashlib.sha256(dll.read_bytes()).hexdigest()
    if actual != expected:
        fail(f"bridge verification failed: expected {expected}, found {actual}")

    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as error:
        fail(f"could not read Item Assistant settings: {error}")

    if settings.get("nextUpdateCheck") == MANAGED_NEXT_UPDATE_CHECK:
        return

    backup = settings_path.with_suffix(settings_path.suffix + ".gdia-update-backup")
    if not backup.exists():
        shutil.copy2(settings_path, backup)
    settings["nextUpdateCheck"] = MANAGED_NEXT_UPDATE_CHECK
    temporary = settings_path.with_suffix(settings_path.suffix + ".gdia-new")
    temporary.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, settings_path)


if __name__ == "__main__":
    main()
