"""Quiet first turn and the 定时六/定十六 guard. No device, account, models or microphone."""
import asyncio
import json
import unittest
from unittest.mock import AsyncMock

from timers import gateway
from timers.gateway import Session, STOP, SPEAK, LISTEN
from timers.intent import parse
from timers.reply import clarify


def msg(kind, **kwargs):
    return json.dumps(dict(type=kind, **kwargs))


WAKE = msg("trigger", action="start", source="wake_word", keyword="hey dot")
CONNECTING = msg("state", state="connecting")
LISTENING = msg("state", state="listening")
SPEAKING = msg("state", state="speaking")
IDLE = msg("state", state="idle")
AUDIO = b"\x01" + bytes(644)
GREETING = b"\x02" + b"g" * 644
ANSWER = b"\x02" + b"a" * 644


class Pipe:
    def __init__(self):
        self.out = []

    async def send(self, data):
        self.out.append(data)


class Script:
    """Detector stand-in. Each fed frame takes the next scripted step."""
    def __init__(self):
        self.steps = []
        self.talking = False
        self.released = False

    def feed(self, frame):
        if not self.steps:
            return "", [frame]
        talking, text = self.steps.pop(0)
        self.talking = talking
        return text, [frame]

    def reset(self):
        self.talking = False

    def drain(self):
        return []


SILENT = b"\x02" + bytes(644)


class Gate(Pipe):
    """Cloud pipe whose sends can be held open, as a slow socket would."""
    def __init__(self):
        super().__init__()
        self.open = asyncio.Event()
        self.open.set()
        self.waiting = asyncio.Event()

    async def send(self, data):
        if not self.open.is_set():
            self.waiting.set()
            await self.open.wait()
        self.out.append(data)


class Quiet(unittest.IsolatedAsyncioTestCase):
    """v5: cloud audio is held, never dropped, until the user's sentence ends."""
    def setUp(self):
        self.device, self.cloud, self.detector = Pipe(), Gate(), Script()
        self.control = AsyncMock(return_value=dict(ok=True, code="start", count=1,
                                                  seconds=360, name=""))
        self.words = []
        self.session = Session(self.device, self.cloud, self.detector,
                               lambda s: self.words.append(s) or bytes(640), self.control)

    async def asyncSetUp(self):
        # Shift the loop's clock to step through an opening without waiting.
        loop = asyncio.get_running_loop()
        real, self.shift = loop.time, 0.
        loop.time = lambda: real() + self.shift

    def wait(self, seconds):
        self.shift += seconds

    def played(self):
        return [d for d in self.device.out if isinstance(d, bytes)]

    async def greet(self, frames=5):
        """Wake, then the online call connects and starts its greeting."""
        await self.session.up(WAKE)
        await self.session.down(CONNECTING)
        await self.session.down(LISTENING)
        await self.session.down(SPEAKING)
        for _ in range(frames):
            await self.session.down(GREETING)

    async def talk(self, *steps):
        self.detector.steps = list(steps)
        for _ in steps:
            await self.session.up(AUDIO)

    async def stream(self, frame, count):
        for _ in range(count):
            await self.session.down(frame)
            self.wait(.02)

    async def test_greeting_is_silent_and_ring_stays_listening(self):
        await self.greet()
        self.assertNotIn(GREETING, self.device.out)
        self.assertNotIn(SPEAK, self.device.out)
        self.assertEqual(self.device.out.count(LISTEN), 1)
        self.assertEqual(self.session.state, "listening")

    async def test_command_over_greeting_is_handled_locally(self):
        await self.greet()
        self.detector.steps = [(True, ""), (True, ""), (False, "帮我定时六分钟")]
        for _ in range(3):
            await self.session.up(AUDIO)
        await self.session.down(GREETING)
        await self.session.down(IDLE)
        await asyncio.sleep(.5)
        self.control.assert_any_await({"op": "start", "seconds": 360, "name": ""})
        self.assertIn(STOP, self.cloud.out)
        self.assertNotIn(GREETING, self.device.out)
        self.assertIn("六分钟", self.words[0])

    async def test_reply_is_replayed_whole_and_greeting_never_plays(self):
        await self.greet()
        await self.talk((True, ""))
        await self.stream(GREETING, 50)           # 0-1.0 s greeting over the voice
        await self.session.down(LISTENING)
        await self.stream(SILENT, 20)             # voice has ended; cloud quiet
        await self.session.down(SPEAKING)
        await self.stream(ANSWER, 10)             # 1.4 s: reply before the close
        self.wait(.15)
        await self.talk((False, ""))              # 1.75 s: detector closes the sentence
        self.assertTrue(self.session.opening)
        self.assertEqual(self.played(), [])
        await self.stream(ANSWER, 25)             # held until 2.15 s, then live
        self.assertFalse(self.session.opening)
        self.assertNotIn(GREETING, self.device.out)
        self.assertEqual(self.played(), [ANSWER] * 35)
        self.assertEqual(self.device.out[self.device.out.index(SPEAK) + 1:], [ANSWER] * 35)

    async def test_short_reply_finished_before_release_still_plays(self):
        # Codex r3 P1-2: a 0.4 s reply ends and the cloud listens before TAIL_WAIT.
        await self.session.up(WAKE)
        await self.session.down(LISTENING)
        await self.talk((True, ""))
        self.wait(1.5)
        await self.session.down(SPEAKING)
        await self.stream(ANSWER, 20)
        await self.session.down(LISTENING)
        await self.stream(SILENT, 3)
        await self.talk((False, ""))
        await self.stream(SILENT, 25)
        self.assertFalse(self.session.opening)
        self.assertEqual([f for f in self.played() if f != SILENT], [ANSWER] * 20)
        self.assertEqual(self.device.out[self.device.out.index(SPEAK):][21], LISTEN)
        self.assertEqual(self.session.state, "listening")

    async def test_reply_with_nothing_heard_locally_plays_as_it_starts(self):
        # Codex r1/r3 P1-1: noise hides the voice from the local VAD.
        await self.greet(0)
        await self.stream(GREETING, 75)           # 0-1.5 s greeting
        await self.session.down(LISTENING)
        await self.stream(SILENT, 110)            # until 3.7 s
        await self.session.down(SPEAKING)
        await self.stream(ANSWER, 75)             # 3.7-5.2 s: a new run, so a reply
        self.assertFalse(self.session.opening)
        self.assertEqual(self.played(), [ANSWER] * 75)

    async def test_reply_joined_to_the_greeting_plays_at_the_limit(self):
        # Host real-model run: noise, reply 0.28 s after the greeting, nothing heard.
        await self.greet(0)
        await self.stream(SILENT, 40)
        await self.stream(GREETING, 60)           # 0.8-2.0 s greeting
        await self.stream(SILENT, 14)
        await self.stream(ANSWER, 20)             # 2.28-2.68 s reply, same run
        await self.session.down(LISTENING)
        await self.stream(SILENT, 160)            # until 5.88 s
        self.assertTrue(self.session.opening)
        await self.stream(SILENT, 10)             # past 6 s
        self.assertFalse(self.session.opening)
        self.assertEqual(self.played().count(ANSWER), 20)
        self.assertLessEqual(self.played().count(GREETING), 5)

    async def test_ring_cutting_the_sentence_still_counts_as_spoken(self):
        # Codex r3 P1-1: the ring clears the detector while the user talks.
        await self.greet()
        self.wait(.2)
        await self.talk((True, ""))
        self.session.clear()                      # what a ring or the mute button does
        self.wait(.5)
        await self.session.down(LISTENING)
        await self.session.down(SPEAKING)
        await self.session.down(ANSWER)
        self.assertFalse(self.session.opening)
        self.assertEqual(self.played(), [ANSWER])

    async def test_mute_cutting_the_sentence_still_counts_as_spoken(self):
        await self.greet()
        self.wait(.2)
        await self.talk((True, ""))
        await self.session.up(msg("mute", muted=True))
        self.wait(.5)
        await self.session.down(ANSWER)
        self.assertEqual(self.played(), [ANSWER])

    async def test_pause_mid_sentence_keeps_holding(self):
        await self.greet()
        await self.talk((True, ""), (False, ""))
        self.wait(.3)
        await self.talk((True, ""))               # talking again after the pause
        self.wait(1.5)
        await self.stream(GREETING, 5)            # greeting while the voice goes on
        self.assertTrue(self.session.opening)
        self.wait(.8)
        await self.talk((False, ""))              # closed ~0.75 s after the voice
        await self.stream(ANSWER, 25)
        self.assertFalse(self.session.opening)
        self.assertNotIn(GREETING, self.device.out)
        self.assertIn(ANSWER, self.device.out)

    async def test_silent_audio_never_ends_the_hold(self):
        # Codex r3 P2-2: the bridge streams silence while listening.
        await self.greet()
        await self.talk((True, ""), (False, ""))
        await self.session.down(LISTENING)
        await self.stream(SILENT, 5)
        await self.talk((True, ""))
        self.wait(1.)
        await self.stream(GREETING, 5)
        self.assertTrue(self.session.opening)
        self.assertEqual(self.played(), [])

    async def test_reply_plays_as_the_sentence_closes(self):
        # A new run after the voice and after any greeting start is the reply.
        await self.greet()
        await self.talk((True, ""))
        await self.stream(GREETING, 50)           # 0-1.0 s greeting over the voice
        await self.session.down(LISTENING)
        await self.stream(SILENT, 50)             # voice ends at ~1.6 s
        await self.session.down(SPEAKING)
        await self.stream(ANSWER, 10)             # 2.0 s reply, before the close
        self.assertEqual(self.played(), [])
        await self.talk((False, ""))              # 2.2 s close
        await self.session.down(ANSWER)
        self.assertFalse(self.session.opening)
        self.assertEqual(self.played(), [ANSWER] * 11)

    async def test_greeting_starting_in_a_pause_waits_for_tail(self):
        # A run that could still be the greeting does not end the hold early.
        await self.greet(0)
        await self.talk((True, ""))
        self.wait(.9)
        await self.talk((False, ""))              # 0.9 s close after a short word
        await self.stream(GREETING, 10)           # greeting run from 0.9 s
        self.assertTrue(self.session.opening)
        await self.talk((True, ""))               # the user goes on
        await self.stream(GREETING, 30)
        self.assertTrue(self.session.opening)
        self.assertEqual(self.played(), [])

    async def test_audio_before_the_call_listens_is_dropped(self):
        # Codex r3 P2-1: PCM between connecting and the first listening.
        await self.session.up(WAKE)
        await self.session.down(CONNECTING)
        await self.session.down(SILENT)
        await self.session.down(GREETING)
        self.assertEqual(self.played(), [])
        await self.session.down(LISTENING)
        self.assertTrue(self.session.opening)

    async def test_sentence_end_is_recorded_before_the_uplink_waits(self):
        # Codex r3 P2-3: a closed sentence with a stale end time released at once.
        await self.greet()
        await self.talk((True, ""), (False, ""))
        await self.talk((True, ""))               # talking on before TAIL_WAIT
        await self.stream(GREETING, 100)          # one greeting run, still going
        self.cloud.open.clear()
        self.detector.steps = [(False, "")]
        sending = asyncio.create_task(self.session.up(AUDIO))
        await self.cloud.waiting.wait()
        await self.session.down(GREETING)
        self.assertTrue(self.session.opening)
        self.assertNotIn(GREETING, self.device.out)
        self.cloud.open.set()
        await sending

    async def test_hard_limit_while_still_talking_plays_only_new_audio(self):
        # Codex r1 P1-2: continuous speech never closes a sentence. The limit
        # still ends the hold, but nothing old is replayed over the voice.
        await self.greet()
        await self.talk((True, ""))
        self.wait(4.)
        await self.stream(GREETING, 10)
        self.wait(2.)
        await self.session.down(ANSWER)
        self.assertFalse(self.session.opening)
        self.assertNotIn(GREETING, self.device.out)
        self.assertEqual(self.played(), [ANSWER])
        await self.session.down(ANSWER)
        self.assertEqual(self.played(), [ANSWER, ANSWER])

    async def test_old_greeting_is_not_replayed_at_the_limit(self):
        await self.greet()
        await self.session.down(LISTENING)
        self.wait(6.1)
        await self.session.down(SILENT)
        self.assertFalse(self.session.opening)
        self.assertEqual(self.played(), [])
        await self.session.down(SPEAKING)
        await self.session.down(ANSWER)
        self.assertEqual(self.device.out[-2:], [SPEAKING, ANSWER])

    async def test_long_replay_is_paced_for_the_satellite_queue(self):
        await self.session.up(WAKE)
        await self.session.down(LISTENING)
        await self.talk((True, ""))
        self.wait(1.)
        await self.session.down(SPEAKING)
        await self.stream(ANSWER, 20)
        await self.talk((False, ""))
        await self.stream(ANSWER, 20)
        loop = asyncio.get_running_loop()
        start = loop.time()
        times = []
        real_send = self.device.send

        async def send(data):
            times.append(loop.time() - start)
            await real_send(data)
        self.device.send = send
        await self.session.down(ANSWER)
        frames = [t for t, d in zip(times, self.device.out[-len(times):]) if isinstance(d, bytes)]
        self.assertEqual(len(frames), 41)
        # Never more than MAX_LEAD (20 frames) ahead of real time.
        for n, t in enumerate(frames):
            self.assertLessEqual((n + 1) * .02 - t, gateway.MAX_LEAD + .03)
        self.assertGreater(frames[-1], .3)
        # Live silence while the cloud listens is skipped until caught up.
        await self.session.down(LISTENING)
        before = len(self.played())
        await self.session.down(SILENT)
        self.assertEqual(len(self.played()), before)

    async def test_reply_audio_ahead_of_its_state_message_plays(self):
        await self.session.up(WAKE)
        await self.session.down(LISTENING)
        await self.talk((True, ""), (False, ""))
        self.wait(.5)
        await self.session.down(ANSWER)
        self.assertFalse(self.session.opening)
        self.assertEqual(self.played(), [ANSWER])

    async def test_uplink_task_never_sends_to_the_speaker(self):
        await self.greet()
        before = list(self.device.out)
        await self.talk((True, ""), (False, ""))
        self.wait(1.)
        await self.talk((False, ""))
        self.assertEqual(self.device.out, before)

    async def test_next_call_starts_quiet_again(self):
        await self.greet()
        await self.session.end_opening(asyncio.get_running_loop().time())
        await self.session.down(GREETING)
        await self.session.down(IDLE)
        self.assertFalse(self.session.opening)
        self.device.out.clear()
        await self.greet()
        self.assertTrue(self.session.opening)
        self.assertNotIn(GREETING, self.device.out)

    async def test_ambiguous_duration_asks_and_sets_nothing(self):
        await self.greet()
        self.detector.steps = [(True, ""), (False, "帮我定十六分钟")]
        await self.session.up(AUDIO)
        await self.session.up(AUDIO)
        await self.session.down(IDLE)
        await asyncio.sleep(.5)
        ops = [c.args[0]["op"] for c in self.control.await_args_list]
        self.assertEqual(ops, ["wake", "idle"])  # lease only, no timer created
        self.assertIn(STOP, self.cloud.out)
        self.assertIn("六分钟", self.words[0])
        self.assertIn("十六分钟", self.words[0])
        self.assertIn("没有设置", self.words[0])


class Homophone(unittest.TestCase):
    def test_parse(self):
        clarify_six = {"op": "clarify", "seconds": 0, "name": "", "choices": [360, 960]}
        cases = {
            "定十六分钟": clarify_six,
            "帮我定十六分钟": clarify_six,
            "定十一秒": {"op": "clarify", "seconds": 0, "name": "", "choices": [1, 11]},
            "定十二小时": {"op": "clarify", "seconds": 0, "name": "", "choices": [7200, 43200]},
            "定时六分钟": {"op": "start", "seconds": 360, "name": ""},
            "帮我定时十分钟": {"op": "start", "seconds": 600, "name": ""},
            "定十分钟": {"op": "start", "seconds": 600, "name": ""},
            "六分钟计时器": {"op": "start", "seconds": 360, "name": ""},
            "十六分钟计时器": {"op": "start", "seconds": 960, "name": ""},
            "定一个十六分钟的计时器": {"op": "start", "seconds": 960, "name": ""},
            "定个十六分钟": {"op": "start", "seconds": 960, "name": ""},
            "倒计时十六分钟": {"op": "start", "seconds": 960, "name": ""},
            "定二十六分钟": {"op": "start", "seconds": 1560, "name": ""},
            "如果我要定十六分钟怎么办": None,
            "定十六分钟吗": None,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse(text), expected)

    def test_prompt(self):
        self.assertEqual(clarify([360, 960]),
                         "没有设置。是六分钟，还是十六分钟？请重新唤醒，说六分钟计时器，或十六分钟计时器。")
        for text in ("六分钟计时器", "十六分钟计时器"):
            self.assertEqual(parse(text)["op"], "start")


if __name__ == "__main__":
    unittest.main()
