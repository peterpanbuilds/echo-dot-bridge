"""Timing checks with synthetic frame boundaries, no model or microphone."""
import unittest
from unittest.mock import MagicMock

from timers.speech import Detector


class SpeechBoundary(unittest.TestCase):
    def run_phrase(self, prefix, second, phrase, frames=160):
        model = MagicMock()
        detector = Detector(model)
        detector.vad.is_speech_detected.return_value = True
        detector.vad.empty.side_effect = [True] * (frames - 1) + [False]
        model.decode.side_effect = [prefix, second, phrase]
        output = [detector.feed(b"\x01" + bytes(644)) for _ in range(frames)]
        return output, model.decode.call_count

    def test_polite_opening_can_reach_the_timer_verb(self):
        for prefix, phrase in (
            ("你能不能帮我", "你能不能帮我倒计时二十秒"),
            ("可以请你帮我", "可以请你帮我定时十分钟"),
            ("麻烦你给我", "麻烦你给我开个番茄钟"),
            ("能不能给我", "能不能给我定一个三分钟的闹铃"),
        ):
            with self.subTest(prefix=prefix):
                output, calls = self.run_phrase(prefix, phrase, phrase)
                self.assertFalse(any(frames for _, frames in output[:-1]))
                self.assertEqual(output[-1][0], phrase)
                self.assertEqual(calls, 3)

    def test_conversation_is_released_without_replaying_frames(self):
        for prefix, release_at in (("我想和你聊聊", 96), ("你能不能帮我", 146)):
            with self.subTest(prefix=prefix):
                output, calls = self.run_phrase(prefix, "你能不能帮我找本书", "")
                self.assertEqual(len(output[release_at-1][1]), release_at)
                self.assertEqual(sum(len(batch) for _, batch in output), 160)
                self.assertTrue(all(not text for text, _ in output))
                self.assertEqual(calls, 1 if release_at == 96 else 2)

    def test_normal_timer_needs_no_extra_prefix_decode(self):
        phrase = "倒计时五分钟"
        output, calls = self.run_phrase("倒计时", phrase, phrase)
        self.assertEqual(output[-1][0], phrase)
        self.assertEqual(calls, 2)
