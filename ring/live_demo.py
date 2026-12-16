"""Write a standalone synthetic demonstration. Does not use the live device."""
import argparse
import json
import math
from pathlib import Path
import struct

from .live import Envelope, TINT, listening, voice, animation


def examples():
    # The direction renderer interpolates one and a half segments on each side.
    spec = json.loads(listening().splitlines()[0][12:])
    front, back = spec["colours"]
    directions = []
    for angle in range(12):
        pixels = []
        for i in range(12):
            distance = min((i-angle) % 12, (angle-i) % 12)
            weight = max(0, min(1, 1.5-distance))
            pixels.append("".join(f"{round(b+(f-b)*weight):02X}" for f, b in zip(front, back)))
        directions.append(pixels)
    timeline = []

    def pixels(frame):
        return frame.strip().split(":")[1].split(",")

    for line in animation("connect", level=75).splitlines():
        timeline.append(dict(key="connect", pixels=pixels(line)))
    for t in range(60):
        timeline.append(dict(key="listen", angle=(11+t//12) % 12))
    meter = Envelope()
    for i in range(140):
        if i < 40:
            gain = 1080*(.65+.35*math.sin(i*.55))
        elif i < 80:
            gain = 3900+1750*math.sin(i*.46)
        else:
            gain = 9100 if i % 6 < 3 else 80
        block = struct.pack("<800h", *(round(gain*math.sin(j*.22)) for j in range(800)))
        level = meter.push(block)
        timeline.append(dict(key=meter.style, level=round(100*level),
                             pixels=pixels(voice(level, meter.style))))
    for _ in range(20):
        timeline.append(dict(key="idle", pixels=["000000"]*12))
    return dict(frames=timeline, directions=directions,
                colours={k: list(v) for k, v in TINT.items()})


def build(path):
    template = Path(__file__).with_name("live-demo.template.html").read_text(encoding="utf-8")
    data = json.dumps(examples(), separators=(",", ":"))
    with Path(path).open("x", encoding="utf-8", newline="\n") as out:
        out.write(template.replace("<!--TIMELINE-->", data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
