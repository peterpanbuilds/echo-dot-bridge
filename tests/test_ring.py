"""Offline checks. Nothing here talks to the speaker."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from ring import effects
from ring.routing import CuePlan


class RingTests(unittest.TestCase):
    def test_all_presets(self):
        self.assertEqual(set(effects.PRESETS), {
            "connect", "listen", "speak", "finish", "error", "happy", "comfort", "curious",
            "focus", "ponder", "laugh", "blush", "surprise", "sad", "love",
            "sleep", "aurora", "fireflies",
        })

    def test_categories_and_distinct_shapes(self):
        names = [name for group in effects.GROUPS.values() for name in group]
        self.assertEqual(names, list(effects.PRESETS))
        self.assertEqual(len(names), len(set(effects.animation(n) for n in names)))
        self.assertEqual(len(effects.GROUPS["moods"]), 8)
        for n in names:
            self.assertEqual(len(effects.animation(n).splitlines()), effects.PRESETS[n][3])

    def test_directional_peak(self):
        for offset in range(12):
            frame = effects.animation("focus", offset=offset).splitlines()[20].split(":")[1]
            levels = [max(bytes.fromhex(color)) for color in frame.split(",")]
            self.assertEqual(levels.index(max(levels)), offset)

    def test_frame_contract(self):
        for name in effects.PRESETS:
            with self.subTest(name=name):
                lines = effects.animation(name).splitlines()
                self.assertGreater(len(set(lines)), 5)
                self.assertLessEqual(len(lines)*effects.MS, 4500)
                for line in lines:
                    self.assertRegex(line, r"^50:[A-F0-9]{6}(,[A-F0-9]{6}){11}$")
                self.assertTrue(lines[-1].endswith(",".join(["000000"] * 12)))

    def test_published_files(self):
        directory = Path(effects.__file__).with_name("animations")
        actual = {p.name: p.read_bytes() for p in directory.glob("*.animation")}
        expected = {f"fx_dot_{k}.animation": effects.animation(k).encode("ascii")
                    for k in effects.PRESETS}
        self.assertEqual(actual.keys(), expected.keys())
        for name, content in expected.items():
            self.assertEqual(actual[name], content, name)

    def test_soft_limit_and_night(self):
        for name in effects.PRESETS:
            full = effects.animation(name, 100)
            night = effects.animation(name, 35)
            def channels(text):
                return [int(v, 16) for row in text.splitlines()
                        for v in re.findall("..", row.split(":")[1].replace(",", ""))]
            self.assertLessEqual(max(channels(full)), 220)
            self.assertLessEqual(max(channels(night)), 77)
            self.assertLess(max(channels(night)), max(channels(full)))

    def test_offset(self):
        normal = effects.animation("happy", offset=0).splitlines()
        moved = effects.animation("happy", offset=3).splitlines()
        for a, b in zip(normal, moved, strict=True):
            colors = a.split(":")[1].split(",")
            self.assertEqual(colors[-3:] + colors[:-3], b.split(":")[1].split(","))

    def test_bad_input(self):
        for arg in ({"level": 0}, {"level": 101}, {"offset": -1}, {"offset": 12}):
            with self.assertRaises(ValueError):
                effects.animation("speak", **arg)

    def test_preview_and_files_match(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "demo"
            effects.build(out, 35, 2)
            page = (out / "index.html").read_text(encoding="utf-8")
            data = json.loads(page.split('id="frames">')[1].split("</script>")[0])
            self.assertEqual(set(data), set(effects.PRESETS))
            files = sorted(out.glob("*.animation"))
            self.assertEqual(len(files), len(data))
            for file in files:
                self.assertTrue(file.stem.startswith("fx_dot_"))
                name = file.stem.removeprefix("fx_dot_")
                self.assertEqual(file.read_text("ascii"), effects.animation(name, 35, 2))
                self.assertEqual(file.read_text("ascii"), data[name]["text"])
            with self.assertRaises(FileExistsError):
                effects.build(out, 35, 2)


class RouteTests(unittest.TestCase):
    def test_switch_and_stop_burst(self):
        plan = CuePlan()
        self.assertEqual(plan.step("play act_listening", available=True),
                         ["play fx_dot_listen 3.0"])
        self.assertEqual(plan.step("play act_speaking", available=True),
                         ["stop fx_dot_listen", "play fx_dot_speak 2.4"])
        self.assertEqual(plan.step("play act_speaking", available=True), [])
        self.assertEqual(plan.step("stop act_listening", available=True), [])
        self.assertEqual(plan.step("stop act_speaking", available=True), ["stop fx_dot_speak"])
        self.assertEqual(plan.step("stop act_thinking", available=True), [])
        self.assertEqual(plan.step("stop act_error", available=True), [])

    def test_yield_without_global_clear(self):
        for state in (False, None):
            plan = CuePlan()
            plan.step("comfort", available=True)
            self.assertEqual(plan.step("play act_listening", available=state),
                             ["stop fx_dot_comfort"])
            self.assertEqual(plan.step("happy", available=state), [])

    def test_call_outranks_manual_and_ends_explicitly(self):
        plan = CuePlan()
        self.assertEqual(plan.step("curious", available=True), ["play fx_dot_curious 2.4"])
        self.assertEqual(plan.step("play act_thinking", available=True),
                         ["stop fx_dot_curious", "play fx_dot_connect 2.0"])
        self.assertEqual(plan.step("happy", available=True), [])
        plan.step("play act_listening", available=True)
        self.assertEqual(plan.step("confirmed_end", available=True),
                         ["stop fx_dot_listen", "play fx_dot_finish 1.0"])

    def test_expressions_cannot_preempt_speech(self):
        for name in effects.GROUPS["moods"]:
            plan = CuePlan()
            self.assertIn("fx_dot_" + name, plan.step(name, available=True)[0])
            plan.step("play act_speaking", available=True)
            self.assertEqual(plan.step(name, available=True), [])
            self.assertEqual(plan.step(name, available=False), ["stop fx_dot_speak"])

    def test_error_and_unrecognized_input(self):
        plan = CuePlan()
        self.assertEqual(plan.step("play act_error 3", available=True), ["play fx_dot_error 2.2"])
        self.assertEqual(plan.step("clear", available=True), ["stop fx_dot_error"])
        self.assertEqual(plan.step("play act_speaking\\nclear", available=True), [])
