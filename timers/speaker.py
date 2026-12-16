"""Timer daemon on the speaker. Local socket only. No microphone or cloud."""
import asyncio
from array import array
from collections import deque
import contextlib
import json
import math
import os
from pathlib import Path
import signal
import socket
import struct
import subprocess
import sys
import time


ROOT = Path("/run/dot-timer")
STATE = Path("/var/lib/dotdot/countdowns/state.json")
KEY = struct.Struct("@llHHi")  # Linux input_event (aarch64)
STOP = dict(op="stop", seconds=0, name="")


def button_event(packet):
    return len(packet) == KEY.size and KEY.unpack(packet)[2:] == (1, 583, 1)


def countdown(snap):
    if not snap["count"] or snap["paused"]:
        return ""
    if snap["ringing"]:
        return ("360:" + ",".join(["FF870B"] * 12) + "\n" +
                "360:" + ",".join(["260901"] * 12) + "\n")
    n = math.ceil(snap["seconds"] * 12 / max(1, snap["total"]))
    color = "321802" if snap["seconds"] <= 60 else "022025"
    return "1100:" + ",".join([color] * n + ["000000"] * (12 - n)) + "\n"


def bell():
    # Short soft-edged notes leave space for the wake word. Respect system volume.
    pcm = array("h")
    for hz in (660, 880, 1108.73):
        for i in range(3600):
            wave = math.sin(2 * math.pi * hz * i / 16000)
            pcm.append(round(5300 * wave * min(i / 180, 1) * (1 - i / 3600) ** 2))
    return pcm.tobytes()


class Engine:
    def __init__(self, clock, device):
        self.clock, self.device = clock, device
        self.button = self.player = None
        self.button_echoes = deque(maxlen=12)
        self.hide_until = self.next_draw = self.next_note = 0.
        self.tone = bell()
        self.ringing = False

    def command(self, cmd, now):
        if cmd in ({"op": "wake"}, {"op": "button"}):
            # A locally handled key can arrive again through the satellite.
            # Match it once, before checking whether another timer is ringing.
            if cmd["op"] == "button":
                while self.button_echoes and now >= self.button_echoes[0]:
                    self.button_echoes.popleft()
                if self.button_echoes:
                    self.button_echoes.popleft()
                    return {"consumed": True}
            consumed = False
            if self.clock.tick()["ringing"]:
                consumed = self.clock.apply(STOP)["ok"]
            self.hide_until = 0 if consumed else now + 1830
            self.tick(now)
            return {"consumed": consumed}
        if cmd == {"op": "idle"}:
            self.hide_until = 0
            self.next_draw = 0
            return {"ok": True}
        if cmd == {"op": "snapshot"}:
            return self.clock.tick()
        result = self.clock.apply(cmd)
        self.next_draw = 0
        self.tick(now)
        return result

    def read_button(self, now):
        try:
            if self.button is None:
                for path in Path("/sys/class/input").glob("event*/device/name"):
                    if path.read_text().strip() == "mt6779-keypad":
                        self.button = os.open("/dev/input/" + path.parents[1].name,
                                              os.O_RDONLY | os.O_NONBLOCK)
                        break
            if self.button is not None:
                for _ in range(16):
                    if button_event(os.read(self.button, KEY.size)):
                        if self.clock.apply(STOP)["ok"]:
                            self.button_echoes.append(now + 2)
                        break
        except BlockingIOError:
            pass
        except OSError:
            self.close_button()

    def close_button(self):
        if self.button is not None:
            os.close(self.button)
            self.button = None

    def silence(self):
        self.silence_player()
        self.close_button()

    def tick(self, now):
        snap = self.clock.tick()
        if snap["ringing"]:
            self.read_button(now)
            snap = self.clock.tick()
        if snap["ringing"] != self.ringing:
            self.next_draw = self.next_note = 0
            self.ringing = snap["ringing"]
        if not self.ringing:
            self.silence()
        elif now >= self.next_note:
            self.next_note = now + 3.2
            self.silence_player()
            with contextlib.suppress(OSError), os.fdopen(os.memfd_create("chime"), "w+b") as audio:
                audio.write(self.tone)
                audio.seek(0)
                self.player = subprocess.Popen(
                    ["/usr/bin/pw-cat", "--playback", "--raw", "--rate=16000", "--channels=1",
                     "--format=s16", "--target=biscuit_speaker", "-"], stdin=audio,
                    env=dict(os.environ, XDG_RUNTIME_DIR="/run/pipewire",
                             PIPEWIRE_RUNTIME_DIR="/run/pipewire"))
        if now < self.hide_until or not snap["count"] or snap["paused"]:
            if self.device.playing:
                self.device.close()
        elif now >= self.next_draw:
            self.next_draw = now + (.72 if self.ringing else 1.)
            try:
                self.device.show(countdown(snap))
            except OSError:
                self.device.close()

    def silence_player(self):
        if self.player:
            if self.player.poll() is None:
                self.player.kill()
            self.player.wait()
            self.player = None

    def close(self):
        self.silence()
        self.device.close()


async def serve():
    from .clock import Clock
    from ring.live import Device, private_dir
    os.umask(0o077)
    private_dir(ROOT, 0o700)
    private_dir(STATE.parent, 0o700)
    import fcntl
    lock = (ROOT / "lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    path = ROOT / "control"
    path.unlink(missing_ok=True)
    engine = Engine(Clock(STATE), Device(Path("/run")))
    done = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, done.set)

    async def handle(reader, writer):
        try:
            line = await asyncio.wait_for(reader.readline(), 1.)
            cmd = json.loads(line)
            reply = engine.command(cmd, time.monotonic())
            writer.write(json.dumps(reply).encode() + b"\n")
            await writer.drain()
        except (ValueError, OSError, TypeError, RecursionError):
            pass
        finally:
            writer.close()

    try:
        async with await asyncio.start_unix_server(handle, path, limit=1024):
            while not done.is_set():
                engine.tick(time.monotonic())
                await asyncio.sleep(.1 if engine.ringing or engine.clock.items else .5)
    finally:
        engine.close()
        path.unlink(missing_ok=True)
        lock.close()


def request():
    # One private SSH channel, one local socket per command. No shell interpolation.
    while line := sys.stdin.buffer.readline(1024):
        if not line.endswith(b"\n"):
            break
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(1.5)
            client.connect(str(ROOT / "control"))
            client.sendall(line)
            with client.makefile("rb") as stream:
                response = stream.readline(2048)
            if not response.endswith(b"\n"):
                break
            sys.stdout.buffer.write(response)
            sys.stdout.buffer.flush()


if __name__ == "__main__":
    if sys.argv[1:] == ["serve"]:
        asyncio.run(serve())
    elif sys.argv[1:] == ["request"]:
        request()
    else:
        raise SystemExit("Expected serve or request")
