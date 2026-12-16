"""Optional, device-local light bridge for dotdot on biscuit. No network calls."""
from array import array
from collections import deque
import argparse
import contextlib
import json
import math
import os
from pathlib import Path
import secrets
import select
import signal
import stat
import subprocess
import sys
import tempfile
import time

from .effects import GROUPS, PRESETS, animation, distance
from .routing import VOICE

# Root-only input, distinct from the system renderer. No user data is forwarded.
EVENTS = {**VOICE, "play act_tts_speaking": "speak", "play act_pipeline_error 3": "error"}
STOPS = {"stop " + key.split()[1]: value for key, value in EVENTS.items()}
TTL = {"speak": 60, "listen": 30, "connect": 10, "error": 2.2}
COMMAND = ["/usr/bin/parec", "--device=biscuit_speaker.monitor",
           "--property=node.dont-reconnect=true", "--property=node.dont-fallback=true",
           "--raw", "--rate=16000", "--channels=1", "--format=s16le", "--latency-msec=50"]
BLOCK = 1600  # mono signed 16-bit PCM, 16 kHz, 50 ms
PALETTE = {"steady": (52, 147, 245), "bright": (255, 178, 46), "soft": (111, 205, 205)}
TINT = {k: tuple(bytes.fromhex(PRESETS[k][2])) for k in GROUPS["moods"]}


class Plan:
    """Accept only known events. A repeated state never resets its hard limit."""
    def __init__(self):
        self.cue = None
        self.started = 0.0
        self.mood = None
        self.until = 0.0

    def accept(self, message, now):
        if message.startswith("mood ") and message[5:] in TINT:
            # Optional explicit cue from a trusted local caller, scoped to one reply.
            if self.cue == "speak":
                self.mood, self.until = message[5:], now+4
            return
        if message in STOPS and self.cue != STOPS[message]:
            return
        cue = EVENTS.get(message)
        if self.cue != cue:
            self.cue, self.started, self.mood = cue, now, None

    def expire(self, now):
        if self.cue and now-self.started >= TTL[self.cue]:
            self.accept("", now)
        if now >= self.until:
            self.mood = None


class Envelope:
    """Keep a one-second window of scalar energy only. No emotion inference."""
    def __init__(self):
        self.level = 0.
        self.window = deque(maxlen=20)
        self.style = "steady"

    def push(self, block):
        pcm = array("h", block)
        if sys.byteorder != "little":
            pcm.byteswap()
        rms = math.sqrt(sum(v*v for v in pcm)/len(pcm))/32768
        self.window.append(rms)
        target = min(1., max(0., (rms-.005)/.16))**.62
        self.level = max(target, .58*self.level)
        if self.level < .01:
            self.level = 0.
        if len(self.window) >= 8:
            active = False
            rises = 0
            for v in self.window:
                if v > .075 and not active:
                    rises += 1
                    active = True
                elif v < .035:
                    active = False
            self.style = "bright" if rises >= 3 else "soft" if max(self.window) < .04 else "steady"
        return self.level


def voice(level, style):
    """A short, non-looping light frame. Silence is black."""
    color = TINT[style] if style in TINT else PALETTE[style]
    pixels = []
    for i in range(12):
        strength = min(1., max(0., 1+5.8*level-distance(i, 6)))
        brightness = .8*level*strength
        pixels.append("".join(f"{round(c*brightness):02X}" for c in color))
    return "240:" + ",".join(pixels) + "\n"


def listening():
    # The existing renderer applies its calibrated angular offset and mute policy.
    spec = dict(kind="speaker", colours=[[38, 204, 194], [3, 21, 27]])
    return "# direction "+json.dumps(spec)+"\n800:"+",".join(["03151B"]*12)+"\n"


class Monitor:
    """Read only the explicitly named playback monitor, only during speech."""
    def __init__(self):
        self.proc = None
        self.pending = bytearray()
        self.meter = Envelope()
        self.updated = None

    def start(self):
        try:
            self.proc = subprocess.Popen(
                COMMAND, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, env={"XDG_RUNTIME_DIR": "/run/pipewire",
                                                "PULSE_SERVER": "unix:/run/pipewire/pulse/native"})
            os.set_blocking(self.proc.stdout.fileno(), False)
        except OSError:
            self.stop()

    def read(self):
        if self.proc is None:
            return
        try:
            buf = os.read(self.proc.stdout.fileno(), BLOCK*5)
        except BlockingIOError:
            return
        except OSError:
            buf = b""
        if not buf:
            self.stop()
            return
        self.pending.extend(buf)
        while len(self.pending) >= BLOCK:
            self.meter.push(self.pending[:BLOCK])
            del self.pending[:BLOCK]
            self.updated = time.monotonic()

    def stop(self):
        if self.proc is not None:
            p, self.proc = self.proc, None
            p.stdout.close()
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(.2)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
        self.pending.clear()
        self.meter = Envelope()
        self.updated = None


def private_dir(path, mode):
    path.mkdir(mode=mode, exist_ok=True)
    s = path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.geteuid() or s.st_mode & 0o022:
        raise PermissionError("Unsafe directory")


def send(path, line):
    fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        if not stat.S_ISFIFO(os.fstat(fd).st_mode):
            raise OSError("Expected renderer FIFO")
        raw = (line+"\n").encode("ascii")
        if os.write(fd, raw) != len(raw):
            raise OSError("Incomplete write")
    finally:
        os.close(fd)


class Device:
    """Stage one private effect. Never clear another application or touch sysfs."""
    def __init__(self, root):
        self.ring = root/"biscuit-ring"
        self.mute = root/"biscuit-audio"/"muted"
        self.name = "fx_dot_rt_"+secrets.token_hex(6)
        self.path = self.ring/"fx"/(self.name+".animation")
        self.playing = False

    def free(self):
        try:
            if self.mute.read_text().strip() != "0" or (self.ring/"live").exists():
                return False
            state = json.loads((self.ring/"state").read_text())
            active = state["active"]
            return (state["visible"] in (None, self.name) and isinstance(active, list)
                    and len(active) == state["active_count"]
                    and all(x["name"] == self.name for x in active))
        except (OSError, ValueError, TypeError, KeyError):
            return False

    def show(self, text):
        if not self.free():
            raise OSError("Ring unavailable")
        private_dir(self.path.parent, 0o755)
        fd, name = tempfile.mkstemp(dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="ascii") as out:
                out.write(text)
            os.replace(name, self.path)
        finally:
            Path(name).unlink(missing_ok=True)
        send(self.ring/"control", "play "+self.name+" 0.8")
        self.playing = True

    def close(self):
        if self.playing:
            with contextlib.suppress(OSError):
                send(self.ring/"control", "stop "+self.name)
            self.playing = False
        self.path.unlink(missing_ok=True)


class Controller:
    def __init__(self, device):
        self.device = device
        self.plan = Plan()
        self.monitor = Monitor()
        self.next_draw = 0.
        self.next_check = 0.
        self.current = None
        self.patterns = {key: animation(key, level=75).splitlines()
                         for key in ("connect", "error")}

    def event(self, message, now):
        self.plan.accept(message, now)

    def tick(self, now):
        self.plan.expire(now)
        cue = self.plan.cue
        if not cue:
            if self.current:
                self.close()
            return
        if cue != self.current or now >= self.next_check:
            if not self.device.free():
                self.close()
                return
            self.next_check = now+.075
        if cue != self.current:
            if self.current == "speak":
                self.monitor.stop()
            if cue == "speak":
                self.monitor.start()
            self.current, self.next_draw = cue, now
        if cue == "speak":
            self.monitor.read()
        if now < self.next_draw:
            return
        age = now-self.plan.started
        if cue == "listen":
            pattern = listening()
            self.next_draw = now+.45
        elif cue == "speak":
            meter, last = self.monitor.meter, self.monitor.updated
            # A missing monitor gets a quiet, static indicator, never fake speech.
            level = meter.level if last is not None and now-last < .25 else .19
            pattern = voice(level, self.plan.mood or meter.style)
            self.next_draw = now+.05
        else:
            rows = self.patterns[cue]
            pattern = "240:"+rows[int(age*20) % len(rows)].split(":")[1]+"\n"
            self.next_draw = now+.05
        try:
            self.device.show(pattern)
        except OSError:
            self.close()

    def close(self):
        try:
            self.device.close()
        finally:
            self.monitor.stop()
            self.plan = Plan()
            self.current = None


def serve(root):
    """Read line events without ever blocking the voice client."""
    import fcntl
    run = root/"dot-ring"
    private_dir(run, 0o700)
    if run.stat().st_mode & 0o077:
        raise PermissionError("Expected a private runtime directory")
    fifo = run/"events"
    with contextlib.suppress(FileExistsError):
        os.mkfifo(fifo, 0o600)
    info = fifo.lstat()
    if not stat.S_ISFIFO(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise PermissionError("Expected a private FIFO")
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK | os.O_NOFOLLOW)
    controller = Controller(Device(root))
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        pending = b""
        while True:
            wait = .025 if controller.plan.cue else 2.
            if select.select([fd], [], [], wait)[0]:
                pending += os.read(fd, 4096)
                lines = pending.split(b"\n")
                pending = lines.pop()
                if len(pending) > 128:
                    pending = b"?"
                for row in lines:
                    controller.event(row.decode("ascii", errors="replace"), time.monotonic())
            controller.tick(time.monotonic())
    finally:
        os.close(fd)
        controller.close()


def preview(device):
    """One low-intensity 4.2 s warm breath. No playback monitor or call."""
    frames = animation("comfort", level=55).splitlines(keepends=True)
    try:
        for offset in range(0, len(frames), 12):
            chunk = frames[offset:offset+12]
            device.show("".join(chunk))
            time.sleep(.05*len(chunk))
    finally:
        device.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("serve", "preview"))
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    root = Path("/run")
    if args.action == "preview":
        preview(Device(root))
    else:
        serve(root)


if __name__ == "__main__":
    main()
