from __future__ import annotations

import json
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RuntimeEvidence:
    ready: bool
    reason: str


class RuntimeVerifier:
    def __init__(self, command: list[str], log_path: Path, status_path: Path,
                 *, cwd: Path | None = None, env: dict[str, str] | None = None):
        self.command = command
        self.log_path = log_path
        self.status_path = status_path
        self.cwd = cwd
        self.env = env

    def verify(self, expected_version: str, release_id: str, *, timeout: float = 60,
               stability: float = 15) -> RuntimeEvidence:
        offset = self.log_path.stat().st_size if self.log_path.exists() else 0
        started = time.time()
        begun = time.monotonic()
        process = subprocess.Popen(self.command, cwd=self.cwd, env=self.env,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   start_new_session=True)
        ready_at = None
        markers = (
            f"Running version {expected_version}",
            "Decky item transfer bridge started",
            "WebView2 initialization successful",
            "UI signalled readiness",
            "WebView2 navigation succeeded",
        )
        try:
            while time.monotonic() - begun < timeout:
                fresh = ""
                if self.log_path.exists():
                    with self.log_path.open(encoding="utf-8", errors="replace") as handle:
                        handle.seek(offset)
                        fresh = handle.read()
                lowered = fresh.lower()
                if "fatal" in lowered or "webview2 initialization failed" in lowered or "unhandled exception" in lowered:
                    return RuntimeEvidence(False, "fatal error in fresh Item Assistant log")
                status_ready = False
                if self.status_path.exists() and self.status_path.stat().st_mtime >= started:
                    try:
                        status = json.loads(self.status_path.read_text())
                        status_ready = status.get("version") == 1 and status.get("ready") is True
                    except (OSError, json.JSONDecodeError):
                        pass
                if all(marker in fresh for marker in markers) and status_ready and process.poll() is None:
                    ready_at = ready_at or time.monotonic()
                    if time.monotonic() - ready_at >= stability:
                        return RuntimeEvidence(True, "candidate UI and bridge reached fresh readiness")
                if process.poll() is not None:
                    return RuntimeEvidence(False, "candidate exited before readiness")
                time.sleep(0.05)
            return RuntimeEvidence(False, "candidate readiness timeout")
        finally:
            if process.poll() is None:
                try:
                    os.killpg(process.pid, 15)
                    process.wait(timeout=3)
                except (ProcessLookupError, subprocess.TimeoutExpired):
                    try:
                        os.killpg(process.pid, 9)
                    except ProcessLookupError:
                        pass
