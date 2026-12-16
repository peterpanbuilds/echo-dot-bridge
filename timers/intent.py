"""Conservative, whole-utterance Chinese timer commands. No audio or transcript I/O."""
import re
import unicodedata


_CHARS = str.maketrans("計記時鐘頭個兩两設幫煩請還餘幾長間暫繼續復減閉關響鈴聲麵來後問啟動刪給現嗎號",
                       "计记时钟头个二二设帮烦请还余几长间暂继续复减闭关响铃声面来后问启动删给现吗号")
_DIGITS = "零一二三四五六七八九"
_SLOTS = (*_DIGITS, "十", "十一", "十二")
_NUMBER = rf"(?:[0-9]{{1,5}}|[{_DIGITS}十百千]{{1,9}})"
_PART = re.compile(rf"({_NUMBER}|半)(?:个)?(小时|钟头|分钟|分|秒钟|秒)(半钟?)?")
_UNITS = {"小时": 3600, "钟头": 3600, "分钟": 60, "分": 60, "秒钟": 1, "秒": 1}
_NOUN = r"(?:倒?[计记]时器?|定时器?|即时器)"
_LABEL = r"(?:(?P<name>[\u4e00-\u9fff]{1,8}?)的?)??"
_TARGET = _LABEL + _NOUN
_ARTICLE = r"(?:一个(?!半)|个)?"
_SET = rf"(?:设定|设置?|定(?!时)|开始|启动|开(?=个|一个|计时|倒计时|定时))(?:一下)?{_ARTICLE}"
_SPAN = rf"(?P<span>[0-9{_DIGITS}十百千个半小时分钟头秒刻]+)"
# A polite question needs an explicit beneficiary. Do not treat questions
# about the device's capabilities as requests.
_REQUEST = (r"嗯?(?:[你您]?(?:能不能|可不可以|能|可以)(?:请[你您]?)?(?:现在)?(?:帮我|给我)"
            r"|(?:请[你您]?|麻烦[你您]?)?(?:现在)?(?:[你您]?(?:帮我|给我)|帮忙)?)")
_ALARM = r"(?:闹铃|闹钟|倒计时器?|[计记定]时器)"
_ALARM_SET = rf"(?:设定|设置?|定|订|调)(?:一下)?{_ARTICLE}"
_FOCUS_SET = rf"(?:开始|开启|启动|打开|开|设|设置){_ARTICLE}"
_CHANGE = {"加": "add", "增加": "add", "延长": "add", "加上": "add",
           "减": "subtract", "减少": "subtract", "缩短": "subtract", "减去": "subtract"}
_MANAGED = rf"(?:{_NOUN}|闹铃|闹钟)"
# Leave an unqualified target unresolved. Clock requires an explicit name or
# slot for edits when several timers exist, including requests for 刚才的.
_ITEM = rf"(?:我的|我?刚才的)?{_LABEL}{_MANAGED}"
_CANCEL = r"(?:取消掉?|删除|清除|停止|关闭|关掉)"
_ACTION = rf"(?P<verb>{_CANCEL}|暂停|恢复|继续)(?:一下)?"
_CHECK = r"(?:查看|查询|看看|查查|看|查)(?:一下)?"
_REMAINING = (r"(?:现在)?(?:还剩下?|还有|剩余|剩下?)"
              r"(?:多久|多少时间|多长时间|几分钟|几秒钟?|多少分钟|多少秒钟?)")


def _number(token):
    if token.isdecimal():
        return int(token)
    if token.startswith("十"):
        token = "一" + token
    value = 0
    last = None
    for zero, digit, scale in re.findall(r"(零?)(.)([千百十]?)", token):
        unit = {"千": 1000, "百": 100, "十": 10, "": 1}[scale]
        if digit not in _DIGITS[1:] or (last and (unit >= last or (last > unit * 10) != bool(zero))):
            return 0  # Do not guess whether 一百二 means 102 or 120.
        value += _DIGITS.index(digit) * unit
        last = unit
    return value


def _seconds(span):
    if span in ("一刻钟", "二刻钟", "三刻钟"):
        return _DIGITS.index(span[0]) * 900
    span = re.sub(rf"({_NUMBER})个?半(小时|钟头|分钟|分)", r"\1\2半", span)
    pos, total, previous = 0, 0, 86400
    while pos < len(span):
        match = _PART.match(span, pos)
        if not match:
            return 0
        token, suffix, half = match.groups()
        unit = _UNITS[suffix]
        if previous <= unit or (token == "半" and half):
            return 0
        if token == "半" or half:
            if unit == 1 or match.end() != len(span):
                return 0
            total += unit // 2
        if token != "半":
            amount = _number(token)
            if not amount or (pos and amount >= 60):
                return 0
            total += amount * unit
        previous, pos = unit, match.end()
        if span[pos:pos+1] == "零" and pos + 1 < len(span):
            pos += 1
    return total if total <= 86400 else 0


def _command(op, match=None):
    fields = match.groupdict() if match else {}
    name = fields.get("name") or ""
    if name.endswith("号") and (op == "start" or name[:-1] not in _SLOTS[1:]):
        return None  # Slot references are reserved for existing timers.
    if op != "start" and re.search(
            r"明早|今早|早上|上午|下午|中午|半夜|星期|礼拜|闹钟|闹铃|"
            r"关闭|关掉|恢复|引用|[点點时刻周每都了或和把这那年月日晨晚前后]", name):
        return None  # Never reinterpret a wall-clock alarm or a group as a name.
    if re.search(r"取消|停止|计时|记时|所有|全部|如果|例如|比如|刚才|什么|还是|之前|刚刚|"
                 r"可以|应该|时间|左右|大约|可能|开始|暂停|继续|明天|后天|昨天|今天|"
                 r"[已想说问会吗别不没设定帮请要个的秒分怎谁几哪我你他它假像能让在]", name):
        return None
    seconds = _seconds(fields["span"]) if "span" in fields else 0
    if "span" in fields and not seconds:
        return None
    return {"op": op, "seconds": seconds, "name": name}


def _management(body, query_only):
    """Match a whole request for existing timers, including 闹钟 aliases."""
    body = body.replace("番茄钟", "专注计时器").replace("短休息", "休息计时器")
    # Near-homophones from the speech model must not widen destructive verbs.
    if re.fullmatch(rf"我[的得]到计时{_REMAINING}", body):
        return _command("status")
    if re.fullmatch(rf"(?:现在)?(?:还)?有(?:几个|多少个?){_MANAGED}", body):
        return _command("status")
    for pattern in (rf"(?:{_CHECK})?(?:{_ITEM})?{_REMAINING}(?:会?响|到期)?",
                    rf"{_ITEM}还剩多少", rf"{_CHECK}{_ITEM}"):
        if match := re.fullmatch(pattern, body):
            return _command("status", match)
    if query_only:
        return None
    if re.fullmatch(rf"{_CANCEL}(?:所有|全部)的?{_MANAGED}|"
                    rf"把?(?:(?:所有|全部)的?{_MANAGED}都?|{_MANAGED}全部){_CANCEL}", body):
        return {"op": "cancel", "seconds": 0, "name": "*"}
    if body.startswith("把"):
        body = body.removesuffix("了")
    for pattern in (rf"{_ACTION}{_ITEM}", rf"把?{_ITEM}{_ACTION}"):
        if match := re.fullmatch(pattern, body):
            verb = match["verb"]
            op = {"暂停": "pause", "恢复": "resume", "继续": "resume"}.get(verb, "cancel")
            return _command(op, match)
    body = re.sub(r"^再家(?=[一二三四五六七八九十半0-9])", "再加", body)
    body = re.sub(r"^把气时器(?=缩短|延长)", "把计时器", body)
    if match := re.fullmatch(rf"(?:(?:给|把)?{_ITEM})?(?:再(?:给我|帮我)?)?"
                             rf"(?P<verb>{'|'.join(_CHANGE)}){_SPAN}", body):
        return _command(_CHANGE[match["verb"]], match)
    return None


def parse(text: str) -> dict | None:
    """Return a timer command, or None to leave the conversation alone."""
    if not isinstance(text, str) or not 0 < len(text) <= 96:
        return None
    text = unicodedata.normalize("NFKC", text).lower().translate(_CHARS)
    if re.search(rf"[0-9{_DIGITS}十百千]\s*[,、]\s*[0-9{_DIGITS}十百千]", text):
        return None
    text = re.sub(r"[\s,、]", "", text).strip("。.!?")
    text = re.sub(r"^(?:hey|hello|嗨|嘿)dot[。.!?！？]?", "", text)
    text = text.replace("鬧", "闹").replace("计食器", "计时器").replace("计试器", "计时器")
    text = re.sub(r"(?<!\d)([1-9]|1[0-2])(?=号)", lambda m: _SLOTS[int(m[1])], text)
    asking = text.startswith("请问")
    text = text.removeprefix("请问")
    prefix = re.match(_REQUEST, text)[0]
    requested = "帮我" in prefix or "给我" in prefix
    query_only = ((asking or "吗" in text) and not requested) or text.endswith("了吗")
    text = re.sub(r"(?:好吗|可以吗|[吗啊吧呢呀])?(?:谢谢[你您]?)?$", "", text[len(prefix):])
    if management := _management(text, query_only):
        return management
    if query_only:
        return None
    text = re.sub(r"^(?:电时|订时|第时|印时)(?=[一二三四五六七八九十半0-9])", "定时", text)
    if "时器" in text:
        text = re.sub(r"^订(?=一个|个)", "定", text)
    if re.fullmatch(rf"(?:往我)?{_FOCUS_SET}(?:番茄[钟中]|专注计时)", text):
        return {"op": "start", "seconds": 1500, "name": "专注"}
    if re.fullmatch(rf"{_FOCUS_SET}(?:短休息|等休息)", text):
        return {"op": "start", "seconds": 300, "name": "休息"}
    for pattern, name in ((rf"{_FOCUS_SET}[专转]注{_SPAN}", "专注"),
                          (rf"{_FOCUS_SET}{_SPAN}的?(?:番茄[钟中]|专注计时)", "专注"),
                          (rf"{_FOCUS_SET}{_SPAN}的?短?休息", "休息")):
        if match := re.fullmatch(pattern, text):
            seconds = _seconds(match["span"])
            return {"op": "start", "seconds": seconds, "name": name} if seconds else None
    if text.startswith(("好的", "收到", "好嘞", "已经")):
        return None
    if text in ("停", "停止", "停一下", "停止响铃", "关闭铃声", "停止铃声", "关掉铃声"):
        return _command("stop")
    # 定时六分钟 and 定十六分钟 are the same syllables (ding shi liu). The
    # recognizer cannot tell them apart, so ask rather than start either one.
    if match := re.fullmatch(r"定十([一二三四五六七八九])(小时|钟头|分钟|分|秒钟|秒)", text):
        ones, unit = _DIGITS.index(match[1]), _UNITS[match[2]]
        return {"op": "clarify", "seconds": 0, "name": "",
                "choices": [ones * unit, (10 + ones) * unit]}
    for pattern in (rf"(?:倒?[计记]时|定时|辨时|[计记定]个时)(?:一下)?{_SPAN}",
                    rf"{_ALARM_SET}{_SPAN}(?:(?:以|之)?后)?的?{_ALARM}",
                    rf"{_ALARM_SET}{_ALARM}{_SPAN}",
                    rf"(?:{_SET})?{_TARGET}{_SPAN}",
                    rf"(?:{_SET})?{_SPAN}的?{_TARGET}",
                    rf"(?:定|设定|设置){_ARTICLE}{_SPAN}",
                    rf"在?{_SPAN}(?:以|之)?后提醒我{_LABEL}"):
        match = re.fullmatch(pattern, text)
        if match:
            return _command("start", match)
    return None
