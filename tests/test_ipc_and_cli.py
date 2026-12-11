"""Integration tests for CLI flags and single-instance QLocalServer IPC."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = REPO_ROOT / "screen-protect"


class IpcAndCliTests(unittest.TestCase):
    def _run_cli(self, env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(LAUNCHER), *args],
            env=env,
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )

    def test_daemon_ipc_arm_status_disarm_quit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ.copy()
            env["QT_QPA_PLATFORM"] = "offscreen"
            env["SCREEN_PROTECT_DATA_DIR"] = tmp
            env["SCREEN_PROTECT_IPC_NAME"] = f"sp_test_{uuid.uuid4().hex[:10]}"

            daemon = subprocess.Popen(
                [sys.executable, str(LAUNCHER), "--show"],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                # Wait for IPC socket readiness
                status_data = None
                for _ in range(30):
                    res = self._run_cli(env, "--status")
                    if res.returncode == 0 and res.stdout.strip():
                        status_data = json.loads(res.stdout.strip())
                        break
                    time.sleep(0.15)

                self.assertIsNotNone(status_data, "Daemon did not respond to --status")
                self.assertEqual(status_data["state"], "disarmed")

                res_arm = self._run_cli(env, "--arm-instant")
                self.assertEqual(res_arm.returncode, 0)

                res_st = self._run_cli(env, "--status")
                self.assertEqual(res_st.returncode, 0)
                self.assertEqual(json.loads(res_st.stdout)["state"], "armed")

                res_disarm = self._run_cli(env, "--disarm")
                self.assertEqual(res_disarm.returncode, 0)
                res_st2 = self._run_cli(env, "--status")
                self.assertEqual(json.loads(res_st2.stdout)["state"], "disarmed")

                res_quit = self._run_cli(env, "--quit")
                self.assertEqual(res_quit.returncode, 0)
                daemon.wait(timeout=5)
                self.assertEqual(daemon.returncode, 0)
            finally:
                if daemon.poll() is None:
                    daemon.kill()
                    daemon.wait(timeout=3)


if __name__ == "__main__":
    unittest.main()
