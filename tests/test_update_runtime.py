import json
import tempfile
import unittest
from pathlib import Path

from scripts.gdia_update.runtime import RuntimeVerifier


class RuntimeTests(unittest.TestCase):
    def test_fresh_readiness_evidence_succeeds(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            log, status = root / "log.txt", root / "status.json"
            log.write_text("stale fatal error\n")
            command = ["bash", "-c", (
                f"printf '%s\\n' 'Running version 2.0' 'Decky item transfer bridge started' "
                f"'WebView2 initialization successful' 'UI signalled readiness' "
                f"'WebView2 navigation succeeded' >> '{log}'; "
                f"printf '%s' '{{\"version\":1,\"ready\":true}}' > '{status}'; sleep 1"
            )]
            evidence = RuntimeVerifier(command, log, status).verify("2.0", "release-2", timeout=2, stability=.1)
            self.assertTrue(evidence.ready)

    def test_stale_status_and_new_fatal_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            log, status = root / "log.txt", root / "status.json"
            log.write_text("WebView2 initialization successful\nUI signalled readiness\n")
            status.write_text(json.dumps({"version": 1, "ready": True}))
            command = ["bash", "-c", f"printf '%s\\n' 'FATAL new failure' >> '{log}'; sleep 1"]
            evidence = RuntimeVerifier(command, log, status).verify("2.0", "release-2", timeout=.5, stability=.1)
            self.assertFalse(evidence.ready)
            self.assertIn("fatal", evidence.reason.lower())


if __name__ == "__main__":
    unittest.main()
