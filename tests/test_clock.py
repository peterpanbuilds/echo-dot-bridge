"""Synthetic clocks and private, temporary state only."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from timers import clock


class Countdown(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "state.json"
        self.mono, self.wall = 500_000, 1_800_000_000_000
        self.boot = "first"
        self.enterContext(patch.object(clock, "_sample", lambda: (self.mono, self.wall)))
        self.enterContext(patch.object(clock, "_boot_id", lambda: self.boot))
        self.clock = clock.Clock(self.path)

    def advance(self, ms):
        self.mono += ms
        self.wall += ms

    def request(self, op, seconds=0, name=""):
        return self.clock.apply(dict(op=op, seconds=seconds, name=name))

    def test_deadline_rounding_restart_and_expiry(self):
        self.assertEqual(self.clock.tick(), dict(count=0, seconds=0, total=0,
                                                name="", ringing=False, paused=False))
        self.assertEqual(self.request("start", 8, "煮面"),
                         dict(ok=True, code="start", seconds=8, count=1, name="煮面"))
        if os.name == "posix":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.advance(7999)
        self.assertEqual(self.request("status")["seconds"], 1)
        self.advance(1)
        self.assertEqual(self.request("status")["code"], "ringing")
        self.advance(59999)
        self.clock = clock.Clock(self.path)
        self.assertTrue(self.clock.tick()["ringing"])
        self.advance(1)
        self.assertEqual(self.clock.tick()["count"], 0)
        self.assertEqual(clock.Clock(self.path).tick()["count"], 0)

    def test_multiple_timers_stop_only_due_and_keep_next(self):
        self.request("start", 40, "洗衣")
        self.request("start", 4)
        self.request("start", 3)
        self.assertEqual(self.request("start", 10, "洗衣")["code"], "duplicate")
        self.assertEqual(self.request("status")["seconds"], 3)
        self.assertEqual(self.request("status", name="洗衣")["seconds"], 40)
        for op in ("cancel", "pause", "resume"):
            self.assertEqual(self.request(op)["code"], "ambiguous")
        self.assertEqual(self.request("add", 1)["code"], "ambiguous")
        self.assertEqual(self.request("cancel", name="洗碗")["code"], "missing")
        self.advance(4100)
        self.assertEqual(self.request("stop")["count"], 1)
        self.assertFalse(self.clock.tick()["ringing"])
        self.assertEqual(self.request("stop")["ok"], False)
        self.assertEqual(self.request("status")["name"], "洗衣")
        self.request("start", 360)
        self.assertEqual(self.request("cancel", name="*")["count"], 0)
        self.assertEqual(self.request("status")["code"], "missing")

    def test_pause_adjust_and_resume_with_fractional_remaining(self):
        self.request("start", 5)
        self.advance(2300)
        self.assertEqual(self.request("pause")["seconds"], 3)
        self.assertEqual(self.request("pause")["code"], "state")
        self.advance(1_000_000)
        self.clock = clock.Clock(self.path)
        self.assertEqual(self.request("status")["code"], "paused")
        self.assertEqual(self.request("subtract", 3)["ok"], False)
        self.assertEqual(self.request("add", 6)["seconds"], 9)
        self.assertEqual(self.clock.tick()["total"], 11)
        self.assertEqual(self.request("resume")["seconds"], 9)
        self.assertEqual(self.request("resume")["code"], "state")
        self.assertEqual(self.request("subtract", 1)["seconds"], 8)
        self.assertEqual(self.clock.tick()["total"], 10)
        self.advance(7699)
        self.assertFalse(self.clock.tick()["ringing"])
        self.advance(1)
        self.assertTrue(self.clock.tick()["ringing"])
        self.assertEqual(self.request("add", 20)["code"], "state")
        self.assertEqual(self.request("cancel")["count"], 0)

    def test_wall_adjustment_same_boot_then_reboot(self):
        self.request("start", 60)
        self.wall += 7200_000
        self.advance(1000)
        self.clock = clock.Clock(self.path)
        self.assertEqual(self.clock.tick()["seconds"], 59)
        self.wall -= 3600_000
        self.advance(1000)
        self.assertEqual(self.clock.tick()["seconds"], 58)
        self.wall += 3000
        self.mono = 2000
        self.boot = "second"
        self.clock = clock.Clock(self.path)
        self.assertEqual(self.clock.tick()["seconds"], 55)
        self.wall += 115_000
        self.boot = "third"
        self.assertEqual(clock.Clock(self.path).tick()["count"], 0)

    def test_invalid_commands_and_limits(self):
        for cmd in (None, {}, {"op": []}, {"op": "start", "seconds": True, "name": ""},
                    {"op": "start", "seconds": 1, "name": "a\nb"}):
            self.assertEqual(self.clock.apply(cmd)["code"], "invalid")
        for x in (-1, 0, 86401, 1.5):
            self.assertFalse(self.request("start", x)["ok"])
        self.assertFalse(self.request("start", 3, "*")["ok"])
        self.assertTrue(self.request("start", 86400)["ok"])
        self.assertFalse(self.request("add", 1)["ok"])
        self.assertFalse(self.request("subtract", 86400)["ok"])
        for _ in range(clock.MAX_TIMERS - 1):
            self.assertTrue(self.request("start", 1)["ok"])
        self.assertEqual(self.request("start", 1)["code"], "limit")

    def test_reboot_preserves_pause_and_only_unexpired_ring_window(self):
        self.request("start", 15, "煮面")
        self.request("pause")
        self.request("start", 1, "水")
        self.request("start", 125, "茶")
        self.assertEqual(self.clock.tick()["name"], "水")
        self.boot = "new"
        self.wall += 60_500
        self.mono = 500
        self.clock = clock.Clock(self.path)
        self.assertTrue(self.clock.tick()["ringing"])
        self.advance(500)
        self.assertEqual(self.clock.tick()["name"], "茶")
        self.assertEqual(self.request("status", name="煮面")["seconds"], 15)
        self.request("cancel", name="茶")
        self.assertTrue(self.clock.tick()["paused"])
        self.assertEqual(self.request("resume")["seconds"], 15)

    def test_bad_state_fields_fail_closed(self):
        self.request("start", 10, "test")
        state = json.loads(self.path.read_bytes())
        row = state["items"][0]
        for rows in ([row, row], [row[:-1]], [["*", 10, 0, False]],
                     [["", 10, 0, True]], [["", 10, 10_001, False]],
                     [["", 10, 100.0, False]], [["", 10, -60_000, False]]):
            state["items"] = rows
            self.path.write_text(json.dumps(state))
            with self.assertRaises(ValueError):
                clock.Clock(self.path)

    def test_atomic_error_preserves_original_and_silences_expired(self):
        self.request("start", 1)
        original = self.path.read_bytes()
        with patch.object(clock.os, "replace", side_effect=OSError):
            self.assertEqual(self.request("cancel")["code"], "storage")
            self.assertEqual(self.request("start", 60)["code"], "storage")
            self.assertEqual(self.clock.tick()["count"], 1)
            self.assertEqual(self.path.read_bytes(), original)
            self.assertEqual(list(self.path.parent.iterdir()), [self.path])
            self.advance(61000)
            self.assertEqual(self.clock.tick()["count"], 0)
        self.clock.tick()
        self.assertNotEqual(self.path.read_bytes(), original)

    def test_invalid_state_never_overwritten(self):
        for text in ("malformed", "{}", "[]", "null", "x" * 100_000):
            self.path.write_text(text)
            with self.assertRaises(ValueError):
                clock.Clock(self.path)
            self.assertEqual(self.path.read_text(), text)
