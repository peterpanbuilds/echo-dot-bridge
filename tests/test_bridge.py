"""Run with python3 -B -m unittest discover -s tests -v on Linux."""
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))
import status


def config():
    return tomllib.loads((ROOT / "config.example.toml").read_text())


class BridgeTests(unittest.TestCase):
    def test_wake_paths(self):
        cfg = config()
        status.check_config(cfg)
        sat = cfg["satellite"]
        self.assertEqual(sat["assistant_mic_sock"], sat["call_mic_sock"])
        self.assertEqual(sat["wake_word_phrase"].count("@hey_dot"), 2)
        self.assertTrue(sat["enable_wake_word"])
        self.assertEqual(cfg["bridge"]["routes"]["hey_dot"], cfg["bridge"]["backend"])

    def test_external_bind_refused(self):
        cfg = config()
        cfg["bridge"]["host"] = "0.0.0.0"
        with self.assertRaises(SystemExit):
            status.check_config(cfg)

    def test_remote_destination_refused(self):
        cfg = config()
        cfg["satellite"]["bridge_url"] = "ws://other.invalid:8765/ws"
        with self.assertRaises(SystemExit):
            status.check_config(cfg)

    def test_unexpected_route_refused(self):
        cfg = config()
        cfg["bridge"]["routes"]["hey_dot"] = "other"
        with self.assertRaises(SystemExit):
            status.check_config(cfg)

    def test_no_login_assumption(self):
        self.assertIn("unverified", status.call_summary(None)[0])

    def test_call_results(self):
        for message, expected in (("Voice call started", 0), ("Failed to start call", 4),
                                  ("Failed to start call: auth_required", 3)):
            event = {"MESSAGE": list(message.encode()), "__REALTIME_TIMESTAMP": "1700000000000000"}
            self.assertEqual(status.call_summary(event)[1], expected)

    def test_missing_service(self):
        with patch.object(status, "prop", return_value="inactive"):
            with self.assertRaisesRegex(SystemExit, "inactive"):
                status.inspect(config())

    def test_session_identity(self):
        values = {"ActiveState": "active", "InvocationID": "a" * 32, "MainPID": "27"}
        links = ['0 0 127.0.0.1:8765 127.0.0.1:1234 users:(("dotdot",pid=18,fd=2))',
                 '0 0 127.0.0.1:1234 127.0.0.1:8765 users:(("ssh",pid=27,fd=4))']
        cfg = config()
        hello = "Satellite Hello received peer_addr=127.0.0.1:1234 device_id=my-speaker"
        replies = {"ss": 'LISTEN 0 128 127.0.0.1:8765 *:* users:(("dotdot",pid=18,fd=1))',
                   "journalctl": hello, "/bin/bash": "dotdot_mic\ndotdot_spk_sink"}
        with patch.object(status, "prop", side_effect=lambda unit, key: values[key]), \
             patch.object(status, "connections", return_value=links), \
             patch.object(status, "output", side_effect=lambda cmd, *args: replies[cmd]):
            self.assertEqual(status.inspect(cfg)[0], "my-speaker")
            replies["journalctl"] = hello.replace("1234", "4321")
            with self.assertRaisesRegex(SystemExit, "hello"):
                status.inspect(cfg)
            values["MainPID"] = "28"
            with self.assertRaisesRegex(SystemExit, "tunnel"):
                status.inspect(cfg)


@unittest.skipUnless(sys.platform.startswith("linux") and os.geteuid() != 0, "non-root Linux")
class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.base = self.home / ".local/share/echo-dotdot"

    def run_script(self, *args):
        return subprocess.run(args, cwd=ROOT, env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"},
                              capture_output=True, text=True, timeout=15)

    def install(self):
        result = self.run_script("bash", "install.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.base / "bridge/.env"

    def test_private_install(self):
        secret = self.install()
        self.assertEqual(secret.stat().st_mode & 0o777, 0o600)
        self.assertTrue(re.fullmatch(r"DOTDOT_TOKEN=[a-f0-9]{64}\n", secret.read_text()))
        self.assertTrue(os.access(self.base / "bin/voice-stack", os.X_OK))
        self.assertEqual(len(list(self.home.glob(".config/systemd/user/*.service"))), 2)

    def test_refuse_reinstall(self):
        secret = self.install()
        before = secret.read_bytes()
        self.assertNotEqual(self.run_script("bash", "install.sh").returncode, 0)
        self.assertEqual(secret.read_bytes(), before)

    def test_protect_existing_unit(self):
        unit = self.home / ".config/systemd/user/echo-dotdot.service"
        unit.parent.mkdir(parents=True)
        unit.write_text("custom")
        self.assertNotEqual(self.run_script("bash", "install.sh").returncode, 0)
        self.assertEqual(unit.read_text(), "custom")
        self.assertFalse(self.base.exists())

    def test_insecure_permissions(self):
        self.install().chmod(0o644)
        result = self.run_script("python3", "-B", self.base / "status.py", "--config-only")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("permissions", result.stderr)

    def test_shell_syntax(self):
        for file in ("install.sh", "host/env.sh", "host/voice-stack"):
            self.assertEqual(self.run_script("bash", "-n", file).returncode, 0)
