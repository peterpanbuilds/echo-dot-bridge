"""Exercise the text played by the local timer, without synthesizing audio."""
from pathlib import Path
import tempfile
import unittest

from timers.clock import Clock
from timers.reply import reply


def success(code, seconds=0, name="", count=1):
    return reply(dict(ok=True, code=code, seconds=seconds, name=name, count=count))


class Confirmation(unittest.TestCase):
    def test_durations(self):
        self.assertEqual(success("start", 600), "已设好十分钟计时。")
        self.assertEqual(success("running", 200, "煮面"), "煮面还剩三分二十秒。")
        for seconds, phrase in ((1, "一秒"), (10, "十秒"), (19, "十九秒"),
                                (59, "五十九秒"), (120, "两分钟"), (3601, "一小时零一秒"),
                                (7200, "两小时"), (86399, "二十三小时五十九分五十九秒"),
                                (86400, "二十四小时")):
            self.assertEqual(success("running", seconds), "还剩" + phrase + "。")

    def test_actions_and_count(self):
        self.assertIn("一号", success("start", 120, "一号", 1))
        self.assertIn("两个计时器", success("running", 5, "二号", 2))
        self.assertIn("二号", success("running", 5, "二号", 2))
        for code, word in (("pause", "暂停"), ("resume", "继续"), ("paused", "暂停"),
                           ("add", "延长"), ("subtract", "缩短")):
            spoken = success(code, 180, "洗衣", 3)
            self.assertIn(word, spoken)
            self.assertIn("洗衣", spoken)
            self.assertIn("三分钟", spoken)
        self.assertIn("响铃", success("ringing", 0, "茶"))
        self.assertIn("停止", success("stop", 0, "", 0))
        self.assertIn("一号", success("cancel", 0, "一号", 2))
        self.assertIn("取消", success("cancel", 0, "", 0))

    def test_spoken_duration_is_separated_from_the_timer_name(self):
        self.assertEqual(success("start", 8, "一号"), "一号，已设置八秒的计时器。")
        self.assertEqual(success("start", 180, "煮面"), "煮面，已设置三分钟的计时器。")
        self.assertIn("重新唤醒", reply(dict(ok=False, code="ambiguous")))
        self.assertIn("计时器", reply(dict(ok=False, code="ambiguous")))

    def test_uncertain_results_never_claim_success(self):
        fallback = "未能确认，请查询计时器。"
        for data in ({}, {"ok": False, "code": "unknown"},
                     {"ok": False, "code": "start"}, {"ok": True, "code": "start"},
                     {"ok": True, "code": "future"}, None):
            self.assertEqual(reply(data), fallback)
        self.assertEqual(success("start", 86401), fallback)
        for code in ("invalid", "missing", "ambiguous", "duplicate", "limit", "state", "storage"):
            spoken = reply(dict(ok=False, code=code))
            self.assertNotEqual(spoken, fallback)
            self.assertNotIn("已设好", spoken)

    def test_unnamed_timers_stay_addressable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clock.json"
            clock = Clock(path)
            for label in ("一号", "二号", "三号"):
                result = clock.apply(dict(op="start", seconds=200, name=""))
                self.assertIn(label, reply(result))
            clock = Clock(path)
            cancelled = clock.apply(dict(op="cancel", seconds=0, name="二号"))
            self.assertTrue(cancelled["ok"])
            self.assertIn("二号", reply(cancelled))
            self.assertEqual(cancelled["count"], 2)
            self.assertTrue(clock.apply(dict(op="pause", seconds=0, name="三号"))["ok"])
            self.assertEqual(clock.tick()["name"], "一号")
