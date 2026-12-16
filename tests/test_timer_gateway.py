"""Test the wire protocol without a paired device, account, models or microphone."""
import asyncio
import json
import threading
import unittest
from unittest.mock import AsyncMock

from timers.gateway import Session, IDLE, STOP
from timers.speaker import countdown, button_event, KEY, Engine


def msg(kind, **kwargs):
    return json.dumps(dict(type=kind, **kwargs))


WAKE = msg("trigger", action="start", source="wake_word", keyword="hey dot")
BUTTON = msg("trigger", action="toggle", source="button")
LISTEN = msg("state", state="listening")
SPEAK = msg("state", state="speaking")
AUDIO = b"\x01" + bytes(644)
ANSWER = b"\x02" + b"x" * 644


class Pipe:
    def __init__(self):
        self.out = []

    async def send(self, data):
        self.out.append(data)


class Stub:
    text = "帮我定时十分钟"
    talking = False
    released = False

    def feed(self, frame):
        return self.text, [frame]

    def reset(self):
        pass

    def drain(self):
        return []


class Flow(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.device, self.cloud, self.detector = Pipe(), Pipe(), Stub()
        self.control = AsyncMock(return_value=dict(ok=True, code="start", count=1,
                                                  seconds=600, name="一号"))
        self.words = []
        self.session = Session(self.device, self.cloud, self.detector,
                               lambda s: self.words.append(s) or bytes(640), self.control)

    async def begin(self):
        await self.session.up(WAKE)
        await self.session.down(LISTEN)

    async def test_timer_reply_and_hangup(self):
        await self.begin()
        await self.session.up(AUDIO)
        await self.session.down(ANSWER)
        await self.session.down(IDLE)
        await asyncio.sleep(.55)
        self.assertEqual(self.cloud.out, [WAKE, STOP])
        self.control.assert_any_await({"op": "start", "seconds": 600, "name": ""})
        self.assertNotIn(ANSWER, self.device.out)
        self.assertIn("十分钟", self.words[0])
        self.assertEqual(self.device.out[-1], IDLE)
        await self.session.up(AUDIO)
        self.assertEqual(self.cloud.out, [WAKE, STOP])
        await self.begin()
        self.assertEqual(self.cloud.out[-1], WAKE)

    async def test_early_command_survives_connecting(self):
        await self.session.up(WAKE)
        await self.session.down(msg("state", state="connecting"))
        await self.session.up(AUDIO)
        self.assertEqual(self.cloud.out, [WAKE])
        await self.session.down(LISTEN)
        await self.session.up(AUDIO)
        self.assertEqual(self.cloud.out, [WAKE, STOP])
        await self.session.down(IDLE)
        await self.session.up(BUTTON)

    async def test_opening_greeting_cannot_erase_connecting_command(self):
        await self.session.up(WAKE)
        await self.session.up(AUDIO)
        await self.session.down(LISTEN)
        await self.session.down(SPEAK)
        await self.session.up(AUDIO)
        self.assertEqual(self.cloud.out, [WAKE, STOP])
        await self.session.down(IDLE)
        await self.session.up(BUTTON)

    async def race(self, transition):
        entered, release = threading.Event(), threading.Event()

        def blocked(frame):
            entered.set()
            if not release.wait(2):
                raise TimeoutError("decoder not released")
            return "帮我定时十分钟", [frame]

        await self.begin()
        self.detector.feed = blocked
        task = asyncio.create_task(self.session.up(AUDIO))
        try:
            self.assertTrue(await asyncio.to_thread(entered.wait, 1))
            await self.session.down(transition)
        finally:
            release.set()
            await task

    async def test_speaking_during_decode_preserves_command(self):
        await self.race(SPEAK)
        self.assertEqual(self.cloud.out, [WAKE, STOP])
        await self.session.down(IDLE)
        await self.session.up(BUTTON)

    async def test_idle_during_decode_still_discards_command(self):
        await self.race(IDLE)
        self.assertEqual(self.cloud.out, [WAKE])
        self.assertFalse(self.session.active)

    async def test_finish_listening_phrase_during_start_of_reply(self):
        await self.begin()
        self.detector.talking = True
        await self.session.down(SPEAK)
        await self.session.up(AUDIO)
        self.assertEqual(self.cloud.out, [WAKE, STOP])
        await self.session.down(IDLE)
        await self.session.up(BUTTON)

    async def test_reply_alone_cannot_start_timer(self):
        await self.begin()
        await self.session.end_opening(asyncio.get_running_loop().time())  # after the quiet first turn
        await self.session.down(SPEAK)
        for _ in range(40):
            await self.session.down(ANSWER)
            await self.session.up(AUDIO)
        self.assertEqual(self.cloud.out, [WAKE] + [AUDIO] * 40)

    async def test_overlap_is_bounded_and_does_not_swallow_chat(self):
        await self.begin()
        await self.session.end_opening(asyncio.get_running_loop().time())  # after the quiet first turn
        held = []
        self.detector.talking = True
        self.detector.feed = lambda f: (held.append(f) or "", [])
        self.detector.drain = lambda: held.copy()
        await self.session.up(AUDIO)
        await self.session.down(SPEAK)
        for _ in range(40):
            await self.session.up(AUDIO)
        self.assertEqual(self.cloud.out, [WAKE] + [AUDIO] * 41)
        self.assertLess(len(held), 40)

    async def test_old_idle_does_not_kill_new_call(self):
        await self.begin()
        await self.session.up(BUTTON)
        next_call = asyncio.create_task(self.session.up(WAKE))
        await asyncio.sleep(.02)
        self.assertEqual(self.cloud.out[-1], STOP)
        await self.session.down(IDLE)
        await asyncio.wait_for(next_call, .5)
        await self.session.down(LISTEN)
        self.assertTrue(self.session.active)
        self.assertEqual(self.cloud.out[-1], WAKE)

    async def test_mute_and_idle_discard_audio(self):
        await self.begin()
        self.detector.reset = unittest.mock.Mock()
        await self.session.up(msg("mute", muted=True))
        self.detector.reset.assert_called_once()
        await self.session.down(IDLE)
        self.assertGreaterEqual(self.detector.reset.call_count, 2)

    async def test_chat_and_button(self):
        await self.begin()
        self.detector.text = "如果我要倒计时十分钟怎么办"
        await self.session.up(AUDIO)
        await asyncio.sleep(.06)
        self.assertIn(AUDIO, self.cloud.out)
        await self.session.end_opening(asyncio.get_running_loop().time())  # after the quiet first turn
        await self.session.down(ANSWER)
        self.assertEqual(self.device.out[-1], ANSWER)
        await self.session.up(BUTTON)
        self.assertEqual(self.cloud.out[-1], STOP)
        await self.session.down(IDLE)
        self.assertFalse(self.words)

    async def test_no_trigger_or_muted(self):
        await self.session.up(AUDIO)
        self.assertFalse(self.cloud.out)
        await self.begin()
        await self.session.up(msg("mute", muted=True))
        await self.session.up(AUDIO)
        self.assertNotIn(STOP, self.cloud.out)
        self.assertNotIn(AUDIO, self.cloud.out)
        await self.session.down(IDLE)

    async def test_failed_ack_never_confirms(self):
        await self.begin()
        self.control.side_effect = TimeoutError()
        await self.session.up(AUDIO)
        await self.session.down(IDLE)
        await asyncio.sleep(.55)
        self.assertIn("未能确认", self.words[0])
        self.assertEqual(self.device.out[-1], IDLE)

    async def test_ringing_key_does_not_open_call(self):
        self.control.return_value = {"consumed": True}
        await self.session.up(BUTTON)
        self.assertFalse(self.cloud.out)
        self.assertEqual(self.device.out[-1], IDLE)

    async def test_timer_during_chat(self):
        await self.begin()
        self.detector.text = "我想和你聊天"
        await self.session.up(AUDIO)
        await self.session.down(msg("state", state="speaking"))
        await self.session.down(ANSWER)
        await self.session.down(LISTEN)
        self.detector.text = "倒计时十分钟"
        await self.session.up(AUDIO)
        self.assertEqual(self.cloud.out[-1], STOP)
        await self.session.up(BUTTON)
        await self.session.down(IDLE)
        self.assertEqual(self.device.out[-1], IDLE)


class Indicators(unittest.TestCase):
    def engine(self):
        clock = unittest.mock.Mock()
        clock.tick.return_value = dict(count=0, ringing=False, paused=False)

        def stop(command):
            self.assertEqual(command, dict(op="stop", name="", seconds=0))
            ok = clock.tick.return_value["ringing"]
            clock.tick.return_value["ringing"] = False
            return {"ok": ok}

        clock.apply.side_effect = stop
        return Engine(clock, unittest.mock.Mock(playing=False))

    def physical_stop(self, engine, now):
        engine.clock.tick.return_value["ringing"] = True
        engine.button = 42
        event = KEY.pack(0, 0, 1, 583, 1)
        with unittest.mock.patch("timers.speaker.os.read", return_value=event), \
                unittest.mock.patch("timers.speaker.os.close") as close:
            engine.tick(now)
            close.assert_called_once_with(42)
        self.assertFalse(engine.clock.tick()["ringing"])

    def test_late_button_echo_does_not_stop_another_timer(self):
        engine = self.engine()
        self.physical_stop(engine, 1.)
        engine.clock.tick.return_value["ringing"] = True
        # An independent local press must still stop the next ringing timer.
        with unittest.mock.patch.object(engine, "tick"):
            self.assertTrue(engine.command({"op": "button"}, 2.1)["consumed"])
        self.assertTrue(engine.clock.tick()["ringing"])
        self.assertEqual(engine.clock.apply.call_count, 1)
        self.physical_stop(engine, 2.2)
        self.assertTrue(engine.command({"op": "button"}, 2.3)["consumed"])
        self.assertFalse(engine.command({"op": "button"}, 2.4)["consumed"])
        self.assertEqual(engine.clock.apply.call_count, 2)

    def test_button_rpc_first_closes_listener_and_allows_next_call(self):
        engine = self.engine()
        self.assertFalse(engine.command({"op": "button"}, 1.)["consumed"])
        engine.clock.tick.return_value["ringing"] = True
        engine.button = 42
        with unittest.mock.patch("timers.speaker.os.close") as close:
            self.assertTrue(engine.command({"op": "button"}, 2.)["consumed"])
            close.assert_called_once_with(42)
        self.assertFalse(engine.command({"op": "button"}, 2.2)["consumed"])
        self.assertEqual(engine.clock.apply.call_count, 1)

    def test_button_echo_expires_and_does_not_swallow_wake(self):
        engine = self.engine()
        self.physical_stop(engine, 1.)
        self.assertFalse(engine.command({"op": "wake"}, 1.1)["consumed"])
        self.assertFalse(engine.command({"op": "button"}, 3.1)["consumed"])

    def test_two_local_stops_each_consume_exactly_one_button_echo(self):
        engine = self.engine()
        self.physical_stop(engine, 1.)
        self.physical_stop(engine, 1.5)
        self.assertTrue(engine.command({"op": "button"}, 1.6)["consumed"])
        self.assertTrue(engine.command({"op": "button"}, 1.7)["consumed"])
        self.assertFalse(engine.command({"op": "button"}, 1.8)["consumed"])

    def test_unsuccessful_stop_does_not_swallow_forwarded_press(self):
        engine = self.engine()
        # Timer expired between reading the physical key and applying stop.
        engine.button = 42
        event = KEY.pack(0, 0, 1, 583, 1)
        with unittest.mock.patch("timers.speaker.os.read", return_value=event):
            engine.read_button(1.)
        engine.button = None
        self.assertFalse(engine.command({"op": "button"}, 1.1)["consumed"])

    def test_display(self):
        snap = dict(count=1, seconds=66, total=132, ringing=False, paused=False)
        self.assertEqual(countdown(snap).count("000000"), 6)
        self.assertFalse(countdown(dict(snap, paused=True)))
        self.assertFalse(countdown(dict(snap, count=0)))
        self.assertIn("FF", countdown(dict(snap, ringing=True, seconds=0)))

    def test_button_only_on_press(self):
        self.assertTrue(button_event(KEY.pack(0, 0, 1, 583, 1)))
        for key, value in [(583, 0), (583, 2), (114, 1)]:
            self.assertFalse(button_event(KEY.pack(0, 0, 1, key, value)))
