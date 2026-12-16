"""Generate bounded biscuit animations and an offline preview. No device I/O."""
import argparse
import json
import math
from datetime import datetime
from pathlib import Path

MS = 50
# Label, English label, RGB base, frame count, Chinese and English motion descriptions.
PRESETS = {
    "connect": ("接通中", "Connecting", "935EFF", 40,
                "一抹紫光转一圈，表示正在接通。", "One violet sweep while connecting."),
    "listen": ("聆听", "Listening", "2ACBCE", 60,
               "青色光弧慢慢起伏，提示可以说话。", "A gently breathing teal arc invites speech."),
    "speak": ("说话", "Speaking", "348AFF", 48,
              "蓝色光弧随预设音节展开，没有读取声音。", "Blue arcs follow a scripted cadence. No audio input."),
    "finish": ("结束", "Goodbye", "61D9BB", 20,
               "薄荷绿从两侧收拢，最后熄灭。", "Mint light folds inward and fades out."),
    "error": ("未接通", "Call failed", "FF8633", 44,
              "琥珀色柔和起伏两次。红色留给系统静音。", "Two gentle amber pulses. Red is reserved for mute."),
    "focus": ("朝向", "Focus", "48E7D3", 50,
              "拖动角度，让亮点转向说话的位置。", "Turn the angle dial to aim at the speaker."),
    "ponder": ("思考", "Thinking", "B196FF", 64,
               "两颗紫色彗星交替追逐。", "Two violet comets trade places."),
    "happy": ("开心", "Joy", "FFB22E", 36,
              "金色光弧从底部向两侧扬起，像一个微笑。", "A golden smile opens from the lower edge."),
    "comfort": ("安慰", "Comfort", "FFA174", 84,
                "暖杏色整圈缓慢亮起，轻轻淡出。", "A slow, soft breath of warm apricot."),
    "curious": ("好奇", "Curiosity", "56DEAB", 48,
                "两点绿光先看向一侧，再折返。", "A pair of green lights glances from side to side."),
    "laugh": ("大笑", "Laugh", "FFD56B", 44,
              "金色笑弧一连跳动三次。", "Three bounces along a golden arc."),
    "blush": ("害羞", "Blush", "FF789F", 60,
              "粉色从两侧慢慢晕开。", "Rose light builds on both cheeks."),
    "surprise": ("惊喜", "Surprise", "8DDEFF", 32,
                 "一圈冰蓝光向两边弹开，再聚拢。", "An icy blue ripple opens, then contracts."),
    "sad": ("难过", "Sad", "5389FF", 68,
            "两滴蓝光从两侧缓缓落下。", "Two blue drops drift down the sides."),
    "love": ("心动", "Heartbeat", "FF7190", 56,
             "两组轻重相间的心跳。", "Two pairs of rose pulses, strong then soft."),
    "sleep": ("晚安", "Sleep", "FFC185", 88,
              "一弯暖光逐渐合拢，慢慢熄灭。", "A warm crescent closes into darkness."),
    "aurora": ("极光", "Aurora", "5BF5CE", 84,
               "青绿和靛蓝沿环交汇，像缓慢起伏的极光。", "Mint and indigo currents flow around the ring."),
    "fireflies": ("萤火虫", "Fireflies", "D3F889", 80,
                  "不同时亮起的微小光点。", "Scattered sparks rise and fade in turn."),
}

GROUPS = {
    "calls": ("connect", "listen", "speak", "finish", "error", "focus", "ponder"),
    "moods": ("happy", "comfort", "curious", "laugh", "blush", "surprise", "sad", "love"),
    "ambient": ("sleep", "aurora", "fireflies"),
}


def distance(a, b):
    return abs((a-b+6) % 12-6)


def bell(x, width):
    return math.exp(-(x/width)**2)


def shape(name, i, t):
    """Return intensity and highlight at segment i and normalized time t."""
    d = distance(i, 6)
    wave = math.sin(math.pi*t)**2
    if name == "connect":
        trail = (12*t-i) % 12
        return .065+.92*max(bell(trail, 2), bell(12-trail, .62)), .24*bell(trail, 1)
    if name == "listen":
        return (.18+.6*bell(d, 1.8))*(.67+.33*wave), .08
    if name == "speak":
        beats = ((.12, .07, .73), (.28, .061, .44), (.43, .08, .96),
                 (.68, .09, .64), (.84, .065, .82))
        beat = max(h*bell(t-p, w) for p, w, h in beats)
        return .08+(.34+.56*beat)*bell(max(0, d-4.6*beat), .82), .46*beat
    if name == "finish":
        return (1-t)*bell(max(0, d-5.5*(1-t)**2), .9), .12
    if name == "error":
        return .8*math.sin(math.tau*t)**2, 0
    if name == "happy":
        spread = 2.85*math.sin(math.pi*min(1, t*1.65)/2)**2
        return .025+(.76+.19*wave)*bell(max(0, d-spread), .58), .18*bell(d-spread, .8)
    if name == "comfort":
        return .56*wave, .16*wave
    if name == "curious":
        center = 1.35*math.sin(math.tau*t)
        gap = 1.45+.36*math.cos(math.tau*t)
        return .045+.81*bell(min(distance(i, center+gap), distance(i, center-gap)), .74), .18
    if name == "focus":
        return .035+(.79+.14*wave)*bell(distance(i, 0), .72+.8*wave), .32
    if name == "ponder":
        trail = (18*t-i) % 6
        return .025+.94*max(bell(trail, 1.6), bell(6-trail, .6)), .4*bell(trail, .8)
    if name == "laugh":
        bounce = math.sin(3*math.pi*t)**2
        return (.27+.7*bounce)*bell(max(0, d-1.2-2*bounce), .65), .22*bounce
    if name == "blush":
        return .02+.9*wave*bell(d-3, .56+wave), .19*wave
    if name == "surprise":
        width = math.sin(math.pi*t)**.68
        return .83*bell(d-6*width, 1.15)+.12*width, .55*width
    if name == "sad":
        return .78*bell(d-5.9*(1-t**1.5), .86), .33*(1-t)
    if name == "love":
        beat = max(bell(t-c, .061)*h for c, h in
                   ((.13, .95), (.29, .62), (.61, .95), (.77, .62)))
        return .075+beat*(.7+.3*bell(d, 2)), .28*beat
    if name == "sleep":
        return .45*(1-t**2)*bell(max(0, d-3*(1-t)), .95), .07
    if name == "aurora":
        phase = math.tau*(i/12-t)
        return .58+.33*math.sin(2*phase+.4)+.06*math.cos(phase), .5+.5*math.cos(phase)
    if name == "fireflies":
        return .01+.87*bell(t-((i*7) % 12+.5)/12, .086), .23
    raise ValueError(name)


def animation(name, level=100, offset=0):
    if not 1 <= level <= 100 or not 0 <= offset < 12:
        raise ValueError("level must be 1..100 and offset 0..11")
    _, _, base, count, *_ = PRESETS[name]
    rgb = bytes.fromhex(base)
    lines = []
    for step in range(count):
        t = step/(count-1)
        fade = min(1, (step+1)/4, (count-1-step)/5)
        pixels = []
        for i in range(12):
            power, highlight = shape(name, (i-offset) % 12, t)
            scale = fade * level/100 * min(1, power) * 220/255
            accent = (128, 91, 255) if name == "aurora" else (255, 255, 255)
            pixels.append("".join(f"{round((c+(a-c)*highlight)*scale):02X}"
                                  for c, a in zip(rgb, accent)))
        lines.append(str(MS) + ":" + ",".join(pixels))
    return "\n".join(lines) + "\n"


def build(out, level=100, offset=0):
    data = {}
    for key, (cn, en, color, _, zh, desc) in PRESETS.items():
        group = next(g for g, names in GROUPS.items() if key in names)
        data[key] = dict(cn=cn, en=en, color=color, zh=zh, desc=desc, group=group,
                         text=animation(key, level, offset))
    page = Path(__file__).with_name("preview.template.html").read_text(encoding="utf-8")
    script = Path(__file__).with_name("studio.js").read_text(encoding="utf-8")
    page = (page.replace("<!--STUDIO-->", script).replace("<!--DATA-->", json.dumps(data, ensure_ascii=False))
            .replace("{{LEVEL}}", str(level)).replace("{{OFFSET}}", str(offset))
            .replace("{{WHEN}}", datetime.now().astimezone().isoformat(timespec="minutes")))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    for key, entry in data.items():
        (out / f"fx_dot_{key}.animation").write_text(entry["text"], encoding="ascii", newline="\n")
    (out / "index.html").write_text(page, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="New output directory")
    parser.add_argument("--level", type=int, default=100, choices=range(1, 101), metavar="1..100")
    parser.add_argument("--offset", type=int, default=0, choices=range(12), metavar="0..11")
    args = parser.parse_args()
    build(args.out, args.level, args.offset)
    print((args.out / "index.html").resolve())
