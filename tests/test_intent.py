"""The timer recognizer consumes one complete utterance, never a substring."""
import unittest

from timers.intent import parse


class TimerIntent(unittest.TestCase):
    def command(self, text, op, seconds=0, name=""):
        with self.subTest(text=text):
            self.assertEqual(parse(text), {"op": op, "seconds": seconds, "name": name})

    def test_spoken_durations(self):
        for text, seconds in (
            ("Hey Dot，帮我定时十分钟。", 600),
            ("hello dot! 麻煩你幫我設一個１小時２０分鐘的計時器。", 4800),
            ("帮我倒计时 10 分钟", 600),
            ("请定个五秒的计时器吧", 5),
            ("设置一个一分三十秒的倒计时", 90),
            ("定时半个钟头", 1800),
            ("倒计时一分半", 90),
            ("开始计时一个半小时", 5400),
            ("定时两分半钟", 150),
            ("计时三刻钟", 2700),
            ("定時兩個小時零五分鐘", 7500),
            ("倒計時一百零五秒", 105),
            ("定时一千四百四十分钟", 86400),
            ("设置计时器，24小时", 86400),
            ("给我定时1秒钟", 1),
            ("帮我倒记时15秒", 15),
            ("现在开始倒计时十秒", 10),
            ("十分钟后提醒我", 600),
        ):
            self.command(text, "start", seconds)

    def test_conversational_countdowns(self):
        for text, seconds in (
            ("请你帮我倒计时二十秒", 20),
            ("你给我计时一分钟", 60),
            ("嗯，帮我计时一下三十秒，谢谢", 30),
            ("帮我定个时一分钟", 60),
            ("给我计个时，十秒钟", 10),
            ("帮我辨时十分钟", 600),
            ("Hey Dot，请你帮我定时一分半，谢谢！", 90),
            ("能不能帮我计时三十秒", 30),
        ):
            self.command(text, "start", seconds)

    def test_conversational_words_do_not_license_partial_commands(self):
        for text in (
            "我要定时十分钟", "我要计个时一分钟", "能不能计时三十秒",
            "不要帮我辨时十分钟", "请你不要帮我倒计时二十秒",
            "我刚才说你给我计时一分钟", "如果请你帮我倒计时二十秒",
            "“帮我定个时一分钟”", "比如给我计个时十秒钟",
            "嗯，帮我计时一下，谢谢", "你给我计时几分钟",
            "帮我定个时三到五分钟", "嗯，三十秒，谢谢", "帮我计时一分钟的视频",
            "你给我计时一分钟然后再加两分钟", "你给我取消所有计时器然后重新设一个",
        ):
            with self.subTest(text=text):
                self.assertIsNone(parse(text))

    def test_relative_alarm_requests(self):
        for text, seconds in (
            ("能不能给我定一个 3 分钟的闹铃？", 180),
            ("能不能给我定一个三分钟的闹铃", 180),
            ("你能不能给我定一个三分钟的闹钟", 180),
            ("你可以帮我设一个三分钟的闹铃吗", 180),
            ("帮我订个三分钟的闹钟", 180),
            ("设一个三分钟后的闹铃", 180),
            ("给我定个闹铃，三分钟", 180),
            ("能不能给我定一个三分钟的计时器", 180),
            ("麻烦你帮我设定个半小时的闹钟", 1800),
            ("给我定一个半小时的闹钟", 5400),
            ("给我定一个一分三十秒的闹铃", 90),
        ):
            self.command(text, "start", seconds)

    def test_alarm_requires_an_unambiguous_relative_request(self):
        for text in (
            "能不能给我定一个明早三点的闹铃", "帮我定一个3点20分的闹钟",
            "定一个三点的闹铃", "每天给我定一个三分钟的闹铃", "取消三分钟的闹铃",
            "不要给我定一个三分钟的闹铃", "能不能不给我定一个三分钟的闹铃",
            "你能不能设一个三分钟的闹铃", "闹铃能不能定三分钟",
            "计时三分钟可以吗", "定一个三分钟的闹铃吗",
            "能不能给我定一个闹铃", "我问的是能不能给我定一个三分钟的闹铃",
            "如果我说能不能给我定一个三分钟的闹铃", "给我定一个三分钟的闹铃然后关灯",
            "定一个三到五分钟的闹铃", "定一个零秒的闹钟", "定一个25小时的闹铃",
        ):
            with self.subTest(text=text):
                self.assertIsNone(parse(text))

    def test_focus_shortcut_and_asr(self):
        self.command("帮我开个番茄钟", "start", 1500, "专注")
        self.command("开始专注十五分钟", "start", 900, "专注")
        self.command("开始短休息", "start", 300, "休息")
        self.command("开始等休息", "start", 300, "休息")
        self.command("往我开个番茄中", "start", 1500, "专注")
        self.command("再家两分钟", "add", 120)
        self.assertIsNone(parse("在家两分钟"))
        self.command("帮我电时一分半", "start", 90)
        for text in ("什么是番茄钟", "别开番茄钟", "我想开始短休息", "不需要开始专注五分钟"):
            self.assertIsNone(parse(text))

    def test_polite_requests_across_timer_types(self):
        for text, seconds, name in (
            ("可以请你帮我定时十分钟吗", 600, ""),
            ("能不能给我开个番茄钟", 1500, "专注"),
            ("能不能给我开个番茄中", 1500, "专注"),
            ("帮我开启一个十五分钟的番茄钟", 900, "专注"),
            ("可不可以帮我开始专注二十分钟", 1200, "专注"),
            ("麻烦你帮我开始一个五分钟的短休息", 300, "休息"),
            ("帮我开个短休息", 300, "休息"),
            ("请在十分钟后提醒我喝水", 600, "喝水"),
            ("可以请你帮我在三分钟后提醒我关火吗", 180, "关火"),
            ("能不能给我定个八分钟的煮面计时器", 480, "煮面"),
            ("帮我定一个八分钟的煮面计试器", 480, "煮面"),
            ("定一个半小时", 5400, ""),
            ("帮我定一个半小时的煮面计时器", 5400, "煮面"),
            ("定个半小时的煮面计时器", 1800, "煮面"),
        ):
            self.command(text, "start", seconds, name)
        self.command("番茄钟还剩多久", "status", name="专注")
        self.command("帮我暂停一下番茄钟", "pause", name="专注")
        self.command("帮我继续番茄钟", "resume", name="专注")
        self.command("取消短休息", "cancel", name="休息")

    def test_never_join_numbers_or_guess_a_mixed_command(self):
        for text in (
            "取消十、一号计时器", "暂停十、二号计时器", "帮我定时一、二分钟",
            "取消十，2号计时器", "计时三，四秒", "请问能开个番茄钟吗",
            "不要帮我开始专注十五分钟", "我说的开个番茄钟是什么意思",
            "你能不能给我开个番茄钟再取消所有闹钟", "能不能给我开一个番茄钟教程",
            "我想休息三分钟", "不要在三分钟后提醒我关火", "每天三分钟后提醒我",
            "能不能帮我取消十、一号计时器", "帮我在明天早上提醒我",
            "你能不能给我定一个明早七点的闹铃", "刚才你说开个番茄钟了吗",
        ):
            with self.subTest(text=text):
                self.assertIsNone(parse(text))

    def test_speech_variants_are_limited_to_complete_requests(self):
        self.command("我得到计时还剩多久", "status")
        self.command("把气时器缩短三十秒", "subtract", 30)
        self.command("帮我开始转注十五分钟", "start", 900, "专注")
        self.command("帮我打开一个番茄钟", "start", 1500, "专注")
        for text in ("每一号闹钟再加两分钟", "我得到计时取消", "不要开始转注十五分钟",
                     "再炸一分钟", "采购番茄中", "开个番茄粥", "帮我开始专注射五分钟"):
            with self.subTest(text=text):
                self.assertIsNone(parse(text))

    def test_named_timers(self):
        self.command("帮我订一个八分钟的煮面计时器", "start", 480, "煮面")
        self.command("暂停即时器", "pause")
        self.command("帮我定一个 8 分钟的煮面计时器", "start", 480, "煮面")
        self.command("开一个烤箱计时器，二十五分钟", "start", 1500, "烤箱")
        self.command("煮面倒计时三分钟", "start", 180, "煮面")
        self.command("三分钟后提醒我关火", "start", 180, "关火")
        self.command("半小时以后提醒我关火", "start", 1800, "关火")
        self.command("煮面的计时器还剩多久？", "status", name="煮面")
        self.command("请帮我取消烤箱定时器", "cancel", name="烤箱")
        self.command("暂停一下煮面计时器", "pause", name="煮面")
        self.command("恢复煮面倒计时", "resume", name="煮面")
        self.command("给煮面计时器再加两分钟", "add", 120, "煮面")
        self.command("把烤箱计时器缩短半分钟", "subtract", 30, "烤箱")

    def test_timer_slots(self):
        self.command("取消一号计时器", "cancel", name="一号")
        self.command("三号计时器还剩多久", "status", name="三号")
        self.command("暂停二号计时器", "pause", name="二号")
        self.command("给2号计时器加半分钟", "add", 30, "二号")
        self.command("恢復12號計時器", "resume", name="十二号")

    def test_controls(self):
        for text in ("还剩多少时间？", "還剩多久", "计时器还有几分钟",
                     "计时器还有多长时间", "查看计时器", "现在有几个计时器"):
            self.command(text, "status")
        self.command("取消计时器", "cancel")
        self.command("把计时器取消", "cancel")
        self.command("计时器暂停", "pause")
        self.command("计时器还剩多少", "status")
        self.command("取消所有的计时器", "cancel", name="*")
        self.command("取消全部定时", "cancel", name="*")
        self.command("暂停倒计时", "pause")
        self.command("继续计时", "resume")
        self.command("再加两分钟", "add", 120)
        self.command("减少十秒", "subtract", 10)
        for text in ("停", "停止", "停止响铃", "关闭铃声"):
            self.command(text, "stop")

    def test_existing_countdown_queries(self):
        for text in (
            "请问，闹铃还剩多久？", "我的闹钟还有多久会响", "倒计时还剩多长时间",
            "麻烦查一下闹钟", "能不能帮我看一下计时器还剩几分钟？",
            "请问现在还有几个闹铃", "给我看看倒计时", "能不能帮我查查还剩多少时间",
        ):
            self.command(text, "status")
        self.command("帮我查一下1号闹钟还有多少秒", "status", name="一号")
        self.command("煮面的闹铃还剩多久", "status", name="煮面")

    def test_manage_existing_countdowns(self):
        self.command("帮我看一下闹铃还有多久", "status")
        self.command("我的倒计时还剩多久", "status")
        self.command("可以帮我把计时器暂停一下吗", "pause")
        self.command("帮我继续刚才的计时器", "resume")
        self.command("能不能帮我恢复计时", "resume")
        self.command("再给我加一分钟", "add", 60)
        self.command("给一号闹钟再加两分钟", "add", 120, "一号")
        self.command("帮我取消刚才的闹铃", "cancel")
        self.command("帮我取消所有的闹钟", "cancel", name="*")
        self.command("能不能帮我暂停一下闹钟？", "pause")
        self.command("你可以给我把倒计时暂停一下吗", "pause")
        self.command("麻烦你把一号闹铃暂停", "pause", name="一号")
        self.command("麻煩你幫我繼續鬧鐘", "resume")
        self.command("把倒计时恢复", "resume")
        self.command("请你继续煮面的闹钟", "resume", name="煮面")
        self.command("给一号闹铃再加一分钟", "add", 60, "一号")
        self.command("能不能帮我把一号闹铃缩短三十秒", "subtract", 30, "一号")
        self.command("麻烦你给2号闹钟再减去半分钟，谢谢", "subtract", 30, "二号")
        self.command("你能给我把倒计时延长一分半吗？", "add", 90)

    def test_cancel_only_the_requested_scope(self):
        for text in ("关闭闹钟", "取消闹钟", "关掉闹铃", "把倒计时取消掉",
                     "请帮我关闭闹铃", "能不能帮我把闹钟取消了"):
            self.command(text, "cancel")
        self.command("帮我把12号闹铃关掉", "cancel", name="十二号")
        self.command("请你取消烤箱的倒计时", "cancel", name="烤箱")
        for text in ("你给我取消所有计时器", "请把所有的闹钟都取消掉",
                     "能不能给我取消全部闹铃", "把倒计时全部取消"):
            self.command(text, "cancel", name="*")

    def test_do_not_manage_unspecified_or_wall_clock_alarms(self):
        for text in (
            "取消明早八点的闹钟", "取消三点的计时器", "把明晚九点的倒计时取消",
            "取消每天的闹铃", "取消周一闹钟", "取消今天的计时器", "取消下午的闹铃",
            "麻烦你把明早的闹钟都关掉", "取消所有早上六点的闹铃", "取消3:30的闹铃",
            "给八点的闹钟加一分钟", "暂停十分钟的倒计时", "麻烦调整闹钟",
            "能不能取消所有闹钟", "闹铃能取消吗", "你可以暂停计时器吗",
            "这个功能可以关闭闹钟吗", "取消闹钟吗", "你能不能帮我取消所有闹钟然后设新的",
            "不要帮我取消所有闹钟", "请别把闹铃关掉", "我想知道怎么取消闹钟",
            "如果取消倒计时", "我刚才说把闹铃取消", "“取消所有闹钟”",
            "取消闹钟的步骤", "取消两个闹铃", "能不能帮我取消", "取消全部",
            "暂停全部闹铃", "恢复所有计时器", "给所有的闹钟加一分钟",
            "给一号闹铃再加一两分钟", "取消一号和二号闹钟", "帮我关掉那个闹铃",
            "取消明晨的闹钟", "请取消稍后的闹铃", "取消本月的闹钟",
            "这是把倒计时取消掉", "取消明日的闹钟", "帮我把计时器取消了吗",
        ):
            with self.subTest(text=text):
                self.assertIsNone(parse(text))

    def test_ambiguous_or_invalid(self):
        for text in (
            "", None, 12, "1" * 10000, "0秒", "定时零分钟", "定时零点五小时",
            "定时25小时", "定时86401秒", "定时-10秒", "定时1.5分钟",
            "定时十到十五分钟", "定时5秒5秒", "定时一小时七十分",
            "定时一百二秒", "定时二三分钟", "定时十五", "定时几分钟",
            "暂停所有计时器", "取消", "五分钟", "再加", "停止播放",
            "不要帮我定时十分钟", "如果我说定时五分钟", "能定时五分钟吗",
            "我说的是倒计时五分钟", "比如定时十分钟", "不用定时五分钟",
            "已设置十分钟的计时器", "好的，十分钟后提醒你", "已取消计时器",
            "定时五分钟然后提醒我喝水", "定时十分钟，取消计时器",
            "明早八点叫我起床", "明天还有多久", "我刚才说了还剩多久",
            "这个计时器怎么用", "如何设置计时器", "再加两分钟的视频",
            "取消../../计时器", "设置一个10分钟的所有计时器",
            "后天定时五分钟", "我告诉你定时10分钟", "你觉得倒计时5秒钟",
            "定时1,2秒", "什么时候倒计时五分钟", "开始十分钟",
            "好的定时五分钟", "之前定时十分钟", "取消十三号计时器",
            "设一个十秒的一号计时器",
        ):
            with self.subTest(text=text):
                self.assertIsNone(parse(text))
