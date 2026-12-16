"""Short Mandarin prompts from confirmed timer results only."""

_UNKNOWN = "未能确认，请查询计时器。"
_ERRORS = {
    "invalid": "请检查计时时长，最短一秒，最长二十四小时。",
    "missing": "没有找到对应的计时器。",
    "ambiguous": "有多个计时器。请重新唤醒，带上名称或编号再说一次。",
    "duplicate": "这个计时器已经存在，请换个名字。",
    "limit": "最多可以同时设置十二个计时器。",
    "state": "计时器当前不能这样调整。",
    "storage": "计时器保存失败，请重试。",
}


def _number(n):
    """0 to 59, including short tens such as 十一."""
    digits = "零一二三四五六七八九"
    tens, ones = divmod(n, 10)
    if not tens:
        return digits[ones]
    return (digits[tens] if tens > 1 else "") + "十" + (digits[ones] if ones else "")


def _duration(seconds):
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    phrase = ""
    if hours:
        phrase += ("两" if hours == 2 else _number(hours)) + "小时"
    if minutes:
        phrase += ("两" if minutes == 2 else _number(minutes)) + ("分" if seconds else "分钟")
    if seconds:
        if hours and not minutes:
            phrase += "零"
        phrase += ("两" if seconds == 2 else _number(seconds)) + "秒"
    return phrase


def clarify(choices) -> str:
    """Ask which of two same-sounding durations was meant. Nothing was set."""
    short, long = (_duration(s) for s in choices)
    return f"没有设置。是{short}，还是{long}？请重新唤醒，说{short}计时器，或{long}计时器。"


def reply(result: dict) -> str:
    """Never turn a missing acknowledgement or an error into a success prompt."""
    if not isinstance(result, dict) or not isinstance(result.get("code"), str):
        return _UNKNOWN
    code = result["code"]
    if result.get("ok") is False:
        return _ERRORS.get(code, _UNKNOWN)
    seconds, count, name = result.get("seconds"), result.get("count"), result.get("name")
    if (result.get("ok") is not True or type(seconds) is not int or type(count) is not int
            or not 0 <= count <= 12 or not isinstance(name, str) or len(name) > 32
            or not name.isprintable()):
        return _UNKNOWN
    if code == "stop" and seconds == 0:
        return "已停止响铃。"
    if code == "cancel" and seconds == 0:
        return f"已取消{name}计时器。" if name or count else "已取消全部计时器。"
    many = ("共" + ("两" if count == 2 else _number(count)) + "个计时器，") if count > 1 else ""
    if code == "ringing" and seconds == 0 and count:
        return many + (name or "计时器") + "正在响铃。"
    if not count or not 1 <= seconds <= 86400:
        return _UNKNOWN
    duration = _duration(seconds)
    if code == "start":
        return f"{name}，已设置{duration}的计时器。" if name else f"已设好{duration}计时。"
    if code == "running":
        return many + (name or ("最近的计时器" if many else "")) + f"还剩{duration}。"
    action = {"paused": "已暂停", "pause": "已暂停", "resume": "已继续计时",
              "add": "已延长", "subtract": "已缩短"}.get(code)
    if action:
        return (many if code == "paused" else "") + f"{name}{action}，还剩{duration}。"
    return _UNKNOWN
