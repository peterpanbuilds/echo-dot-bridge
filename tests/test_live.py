"""No real audio, hardware or service configuration is used by these tests."""
import io
import json
import math
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock

from ring import live
from ring.routing import VOICE


def tone(volume):
    return b"".join(struct.pack("<h", int(volume*math.sin(i*.23))) for i in range(800))


def levels(line):
    return [max(bytes.fromhex(v)) for v in line.strip().splitlines()[-1].split(":")[1].split(",")]


class Dynamics(unittest.TestCase):
    def test_quiet_drop_and_no_pcm_retention(self):
        meter = live.Envelope()
        self.assertEqual(meter.push(tone(0)), 0)
        peak = meter.push(tone(8500))
        self.assertGreater(peak, .6)
        self.assertLess(meter.push(tone(0)), peak)
        for _ in range(10):
            meter.push(tone(0))
        self.assertEqual(meter.level, 0)
        self.assertFalse(any(isinstance(x, (bytes, bytearray)) for x in vars(meter).values()))

    def test_quiet_and_loud_arcs(self):
        low = levels(live.voice(.13, "steady"))
        high = levels(live.voice(.9, "steady"))
        self.assertEqual(len(high), 12)
        self.assertGreater(sum(high), sum(low)*2)
        self.assertGreater(sum(bool(x) for x in high), sum(bool(x) for x in low))
        self.assertLessEqual(max(high), 220)
        self.assertEqual(max(levels(live.voice(0, "steady"))), 0)

    def test_rhythm_changes_colour(self):
        meter = live.Envelope()
        for _ in range(4):
            for i in range(6):
                meter.push(tone(10500 if i < 2 else 0))
        self.assertEqual(meter.style, "bright")
        self.assertNotEqual(live.voice(.5, meter.style), live.voice(.5, "soft"))
        for _ in range(26):
            meter.push(tone(1100))
        self.assertEqual(meter.style, "soft")

    def test_direction_uses_installed_renderer(self):
        text = live.listening()
        info = json.loads(text.splitlines()[0].removeprefix("# direction "))
        self.assertEqual(info["kind"], "speaker")
        self.assertEqual(len(info["colours"]), 2)
        self.assertNotIn("loop", text)

    def test_aliases_duplicate_and_late_stop(self):
        plan = live.Plan()
        for msg, cue in VOICE.items():
            plan.accept(msg, 2)
            self.assertEqual(plan.cue, cue)
        plan.accept("play act_tts_speaking", 3)
        self.assertEqual(plan.cue, "speak")
        plan.accept("play act_tts_speaking", 7)
        self.assertEqual(plan.started, 3)
        plan.accept("stop act_listening", 9)
        self.assertEqual(plan.cue, "speak")
        plan.accept("stop act_speaking", 10)
        self.assertIsNone(plan.cue)

    def test_expires_and_rejects_injected_events(self):
        for bad in ["play act_error 3\nclear", "turn on", "play fx_preview", "stop nonsense", "clear"]:
            plan = live.Plan()
            plan.accept("play act_listening", 1)
            plan.accept(bad, 2)
            self.assertIsNone(plan.cue)
        for msg in VOICE:
            plan = live.Plan()
            plan.accept(msg, 1)
            plan.expire(65)
            self.assertIsNone(plan.cue)

    def test_simulation_uses_all_states(self):
        from ring.live_demo import examples, build
        rows = examples()
        self.assertEqual(len(rows["frames"]), 260)
        self.assertEqual({f["key"] for f in rows["frames"]},
                         {"listen", "connect", "idle", "steady", "soft", "bright"})
        for i, pixels in enumerate(rows["directions"]):
            self.assertEqual(pixels.index("26CCC2"), i)
        with tempfile.TemporaryDirectory() as out:
            path = Path(out)/"demo.html"
            build(path)
            self.assertNotIn("<!--TIMELINE-->", path.read_text(encoding="utf-8"))
            with self.assertRaises(FileExistsError):
                build(path)

    def test_expression_only_during_reply(self):
        plan = live.Plan()
        plan.accept("mood happy", 1)
        self.assertIsNone(plan.mood)
        plan.accept("play act_speaking", 2)
        plan.accept("mood happy", 2.5)
        self.assertEqual(plan.mood, "happy")
        self.assertNotEqual(live.voice(.6, plan.mood), live.voice(.6, "steady"))
        plan.expire(6.5)
        self.assertIsNone(plan.mood)
        plan.accept("mood comfort", 7)
        plan.accept("play act_listening", 8)
        self.assertIsNone(plan.mood)

    def test_meter_only_targets_output(self):
        self.assertIn("--device=biscuit_speaker.monitor", live.COMMAND)
        self.assertFalse(any("mic" in x for x in live.COMMAND))

    def test_pcm_reader_short_chunk_and_exit(self):
        fake = mock.Mock()
        fake.stdout = io.BytesIO()
        fake.stdout.fileno = lambda: 100
        fake.poll.return_value = None
        with mock.patch.object(live.subprocess, "Popen", return_value=fake), \
                mock.patch.object(live.os, "set_blocking", create=True), \
                mock.patch.object(live.os, "read", side_effect=[tone(8000)[:800], tone(8000)[800:], b""]):
            player = live.Monitor()
            player.start()
            player.read()
            self.assertEqual(player.meter.level, 0)
            player.read()
            self.assertGreater(player.meter.level, .5)
            player.read()
            self.assertIsNone(player.proc)
            self.assertEqual(len(player.pending), 0)
            fake.terminate.assert_called_once()


@unittest.skipUnless(hasattr(os, "mkfifo"), "Linux FIFOs")
class HardwareBoundary(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.audio = self.root / "biscuit-audio"
        self.ring = self.root / "biscuit-ring"
        for d in self.audio, self.ring:
            d.mkdir()
        self.mute = self.audio / "muted"
        self.mute.write_text("0")
        self.state = self.ring / "state"
        self.state.write_text('{"active":[],"active_count":0,"visible":null}')
        self.control = self.ring / "control"
        os.mkfifo(self.control, 0o600)
        self.inbox = os.open(self.control, os.O_RDWR|os.O_NONBLOCK)
        self.addCleanup(os.close, self.inbox)
        self.dev = live.Device(self.root)
        self.addCleanup(self.dev.close)

    def test_finite_play_and_scoped_cleanup(self):
        self.dev.show(live.listening())
        self.assertEqual(os.read(self.inbox, 512), f"play {self.dev.name} 0.8\n".encode())
        path = self.ring / "fx" / (self.dev.name+".animation")
        self.assertTrue(path.exists())
        self.dev.close()
        self.assertFalse(path.exists())
        self.assertEqual(os.read(self.inbox, 512), f"stop {self.dev.name}\n".encode())

    def test_yield_on_unknown_mute_other_or_volume(self):
        self.assertTrue(self.dev.free())
        self.mute.write_text("1")
        self.assertFalse(self.dev.free())
        self.mute.write_text("0")
        for n in ("volume_step-05", "act_mute", "act_music", "fx_other", "act_pipeline_error"):
            self.state.write_text(json.dumps({"active_count":1, "active":[{"name":n}], "visible":n}))
            self.assertFalse(self.dev.free())
        for invalid in ("", "{}", "null", '{"active":[null]}'):
            self.state.write_text(invalid)
            self.assertFalse(self.dev.free())
        self.state.unlink()
        self.assertFalse(self.dev.free())

    def test_fault_never_writes_control_file(self):
        self.control.unlink()
        self.control.write_text("keep")
        with self.assertRaises(OSError):
            self.dev.show(live.listening())
        self.assertEqual(self.control.read_text(), "keep")

    def test_meter_stops_when_muted(self):
        controller = live.Controller(self.dev)
        self.addCleanup(controller.close)
        with mock.patch.object(controller.monitor, "start") as start, \
                mock.patch.object(controller.monitor, "stop") as stop:
            controller.event("play act_listening", 1)
            controller.tick(1)
            start.assert_not_called()
            controller.event("play act_speaking", 2)
            controller.tick(2)
            start.assert_called_once()
            self.mute.write_text("1")
            controller.tick(2.1)
            self.assertTrue(stop.called)
            self.assertIsNone(controller.plan.cue)
            self.assertNotIn(b"clear", os.read(self.inbox, 2048))

    def test_live_event_stream_and_audio_without_hardware(self):
        # Real nonblocking FIFOs. The only audio source is a synthetic child.
        import select
        import sys
        import time
        from multiprocessing import get_context

        audio = ("import sys,time,struct\n"
                 "for v in [400]*4+[9600]*5+[0]*20:\n"
                 " sys.stdout.buffer.write(struct.pack('<hh',v,-v)*400)\n"
                 " sys.stdout.buffer.flush()\n"
                 " time.sleep(.05)")
        with mock.patch.object(live, "COMMAND", [sys.executable, "-B", "-c", audio]):
            proc = get_context("fork").Process(target=run_fixture, args=(self.root,))
            proc.start()
        events = self.root/"dot-ring"/"events"

        def receive():
            self.assertTrue(select.select([self.inbox], [], [], 2)[0], "renderer timeout")
            return os.read(self.inbox, 4096).decode().strip().splitlines()

        def expect_stop():
            end = time.monotonic()+2
            while time.monotonic() < end:
                if any(line.startswith("stop fx_dot_rt_") for line in receive()):
                    return
            self.fail("no stop")

        try:
            end = time.monotonic()+3
            while not events.exists() and time.monotonic() < end:
                time.sleep(.01)
            self.assertTrue(events.is_fifo())
            self.assertEqual(events.stat().st_mode & 0o777, 0o600)
            time.sleep(.04)
            live.send(events, "play act_listening")
            line = receive()[0]
            self.assertRegex(line, r"^play fx_dot_rt_[a-f0-9]+ 0\.8$")
            name = line.split()[1]
            out = self.ring/"fx"/(name+".animation")
            self.assertTrue(out.read_text().startswith("# direction "))
            live.send(events, "play act_speaking")
            values = []
            end = time.monotonic()+2
            while time.monotonic() < end:
                receive()
                values.append(max(levels(out.read_text())))
                if max(values) > 150 and values[-1] == 0:
                    break
            self.assertGreater(max(values), 150)
            self.assertEqual(values[-1], 0)
            live.send(events, "stop act_speaking")
            expect_stop()
            self.assertFalse(out.exists())
            live.send(events, "play act_listening")
            receive()
            self.mute.write_text("1")
            expect_stop()
            self.assertTrue(proc.is_alive())
        finally:
            proc.terminate()
            proc.join(2)
            if proc.is_alive():
                proc.kill()
                proc.join()
        self.assertEqual(proc.exitcode, 0)
        self.assertFalse(list((self.ring/"fx").glob("*.animation")))


def run_fixture(root):
    import signal
    import sys
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    live.serve(root)
