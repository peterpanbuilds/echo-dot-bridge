"""Optional single-speaker dotdot v1 relay. Never opens an unsolicited call."""
from array import array
import asyncio
from collections import deque
import contextlib
import json
import logging
import os
from pathlib import Path
import signal
import struct
import sys
import tomllib

from .intent import parse
from .reply import reply, clarify

IDLE = '{"type":"state","state":"idle"}'
STOP = '{"type":"trigger","action":"stop","source":"button"}'
SPEAK = '{"type":"state","state":"speaking"}'
LISTEN = '{"type":"state","state":"listening"}'
BASE = Path.home() / ".local/share/echo-dotdot"
# 20 ms frames. Allow the VAD's 400 ms of trailing silence, plus two
# analysis blocks. Only an utterance already underway can use this window.
FINISH_FRAMES = 24
# Quiet first turn: the online call greets every wake. Playing it switches the
# speaker to the echo-suppressed microphone path just when people start talking.
# Observed on the desk Dot (22 calls): a 0.5 s blip at once, then the greeting
# starting 0.8-1.8 s after the call listens, lasting 0.6-2.2 s.
# Until the user's sentence has ended (TAIL_WAIT after the detector closes it)
# or OPENING_MAX passes, cloud audio is held, not played and not dropped. Then
# the held audio the cloud sent after the voice ended is replayed, so a reply
# arrives late but whole. The detector closes a sentence 0.72-0.82 s after the
# voice stops; VAD_LAG stays below that so a reply is never cut. If nothing was
# heard locally (noise can hide a voice), everything after GREET_BY is replayed;
# if the user is still talking at the limit, only new audio plays. A replay
# skips silence at its ends and shortens gaps, so it catches up quickly.
# The hold ends early once the cloud starts a new run of speech after any
# greeting could start and after the voice ended (as the sentence closes):
# that is its reply. Greeting runs begin by 1.8 s and pause at most 0.36 s.
OPENING_MAX = 6.       # seconds after the call listens (timeline replay, 22 calls)
TAIL_WAIT = .4         # seconds after the latest sentence ends
VAD_LAG = .6           # seconds from the voice ending to the detector closing it, at least
LOUD = 300             # RMS, the bridge's own speaking threshold
MAX_LEAD = .4          # seconds queued ahead on the satellite (its queue holds 32 frames)
HELD = int(OPENING_MAX * 50) + 20
NEW_RUN = .4           # quiet seconds that separate two runs (greeting pauses: 0.15-0.36 s)
GREET_BY = 1.9         # seconds after the call listens; no greeting run starts later (22 calls: 1.8 s)
QUIET_KEPT = 5         # quiet frames kept in a row within a replay (0.1 s)


def loud(frame):
    """True when a 16-bit downlink frame is as loud as the bridge's speech."""
    pcm = array("h", frame[5:5 + (len(frame) - 5) // 2 * 2])
    if sys.byteorder == "big":
        pcm.byteswap()
    return bool(pcm) and sum(x * x for x in pcm) >= LOUD * LOUD * len(pcm)



class Channel:
    """Serialize commands on one SSH pipe. Never retry an unacknowledged mutation."""
    def __init__(self):
        self.proc = None
        self.lock = asyncio.Lock()

    async def __call__(self, command):
        async with self.lock:
            try:
                async with asyncio.timeout(4):
                    if self.proc is None or self.proc.returncode is not None:
                        self.proc = await asyncio.create_subprocess_exec(
                            "/usr/bin/ssh", "-T", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
                            "-oControlPath=none", "-oConnectTimeout=2", "-oServerAliveInterval=15",
                            "-oServerAliveCountMax=2", "biscuit", "sudo", "-n", "/usr/bin/python3",
                            "-I", "-B", "/var/lib/dotdot/light/timers/speaker.py", "request",
                            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                            stderr=asyncio.subprocess.DEVNULL, limit=2048)
                    self.proc.stdin.write(json.dumps(command).encode() + b"\n")
                    await self.proc.stdin.drain()
                    result = json.loads(await self.proc.stdout.readline())
                    if not isinstance(result, dict):
                        raise ValueError("Invalid timer reply")
                    return result
            except (asyncio.CancelledError, ValueError, OSError):
                await self.close()
                raise

    async def close(self):
        if self.proc:
            if self.proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    self.proc.kill()
            await self.proc.wait()
            self.proc = None


class Session:
    def __init__(self, device, cloud, detector, render, control):
        self.device, self.cloud = device, cloud
        self.detector, self.render, self.control = detector, render, control
        self.state = "idle"
        self.muted = False
        self.active = False
        self.epoch = 0
        self.answer = None
        self.hung = asyncio.Event()
        self.hung.set()
        self.early = deque(maxlen=400)
        self.processing = False
        self.finish_frames = None
        self.opening = False
        self.cloud_state = "idle"
        self.listen_at = self.talk_end = self.reply_from = None
        # The user's voice as last seen on the event loop. The downlink never
        # reads the detector, which a worker thread may be changing.
        self.voice = False
        self.held = deque(maxlen=HELD)   # (arrival time, frame)
        self.run_start = self.last_loud = None
        self.pacing = False
        self.horizon = 0.

    def reset_opening(self, opening):
        self.opening = opening
        self.listen_at = self.talk_end = self.reply_from = None
        self.voice = False
        self.held.clear()
        self.run_start = self.last_loud = None

    def opening_over(self, now):
        """Stop holding: the hard limit passed, or the latest sentence has ended
        and the user has not started again, and either the cloud began a new run
        after the voice or TAIL_WAIT passed. The limit never waits."""
        if self.listen_at is None:
            return False
        if now >= self.listen_at + OPENING_MAX:
            return True
        if self.voice:
            return False
        after = self.listen_at + GREET_BY
        if self.talk_end is not None:
            if now >= self.talk_end + TAIL_WAIT:
                return True
            after = max(after, self.reply_from)
        return self.run_start is not None and self.run_start >= after

    async def end_opening(self, now):
        """Leave the quiet first turn. Replay what the cloud said since the
        user's voice ended, then relay normally within the call."""
        if self.voice:
            cutoff = now               # still talking at the limit: nothing old over the voice
        elif self.talk_end is not None:
            cutoff = self.reply_from
        else:
            cutoff = self.listen_at + GREET_BY   # nothing heard locally (noise can hide a voice)
        replay = [frame for t, frame in self.held if t >= cutoff]
        self.reset_opening(False)
        quiet, kept = len(replay), []
        for frame in replay:
            if loud(frame):
                quiet = 0
                kept.append(frame)
            else:
                quiet += 1
                if quiet <= QUIET_KEPT:
                    kept.append(frame)
        replay = kept
        if self.cloud_state != "speaking":
            while replay and not loud(replay[-1]):
                replay.pop()
            if not replay:
                return
        if self.state == "listening":
            self.finish_frames = FINISH_FRAMES
            self.state = "speaking"
            await self.device.send(SPEAK)
        self.pacing, self.horizon = True, now
        for frame in replay:
            if not await self.play(frame, replay=True):
                return
        if self.cloud_state == "listening" and self.state == "speaking":
            self.finish_frames = None
            self.state = "listening"
            await self.device.send(LISTEN)

    async def play(self, frame, replay=False):
        """Send one downlink frame. After a replay, keep at most MAX_LEAD queued
        on the satellite and skip the silence between segments to catch up."""
        if self.pacing:
            loop = asyncio.get_running_loop()
            ahead = self.horizon - loop.time()
            if ahead <= 0 and not replay:
                self.pacing = False
            else:
                if not replay and self.cloud_state == "listening" and not loud(frame):
                    return True
                if ahead > MAX_LEAD:
                    await asyncio.sleep(ahead - MAX_LEAD)
                self.horizon = max(self.horizon, loop.time()) + .020
        if not self.active or self.state == "closing":
            return False
        await self.device.send(frame)
        return True

    async def rpc(self, command):
        try:
            return await self.control(command)
        except (OSError, ValueError):
            return {}

    def clear(self):
        if self.voice:
            # Ring, mute or a new turn cut the sentence off. It still counts as
            # spoken, so the reply to it is not mistaken for a greeting.
            self.voice = False
            self.talk_end = self.reply_from = asyncio.get_running_loop().time()
        self.epoch += 1
        self.early.clear()
        self.finish_frames = None
        if not self.processing:
            self.detector.reset()

    def abort(self):
        if self.answer:
            self.answer.cancel()
            self.answer = None
        self.clear()

    async def finish(self):
        self.clear()
        self.reset_opening(False)
        self.pacing = False
        self.active = False
        self.state = "idle"
        await self.device.send(IDLE)
        await self.rpc({"op": "idle"})

    async def microphone(self, data):
        epoch = self.epoch
        self.processing = True
        try:
            text, frames = await asyncio.to_thread(self.detector.feed, data)
        finally:
            self.processing = False
            if epoch != self.epoch:
                self.detector.reset()
        if epoch != self.epoch:
            return
        if self.opening:
            # Record the sentence boundary before anything below can wait, so
            # the downlink never sees a closed sentence with an old end time.
            if getattr(self.detector, "talking", False):
                self.voice = True
            elif self.voice or text:
                self.voice = False
                self.talk_end = asyncio.get_running_loop().time()
                self.reply_from = self.talk_end - VAD_LAG
        command = parse(text)
        if command and command["op"] == "stop":
            # Unqualified "stop" still belongs to the conversation when silent.
            if not (await self.rpc({"op": "snapshot"})).get("ringing"):
                command = None
        if command and epoch == self.epoch:
            self.clear()
            self.hung.clear()
            self.state = "closing"
            await self.cloud.send(STOP)
            self.answer = asyncio.create_task(self.confirm(command))
        else:
            for frame in frames:
                if epoch != self.epoch:
                    break
                await self.cloud.send(frame)

    async def up(self, data):
        if isinstance(data, bytes):
            if not self.active or self.muted or self.answer or self.state == "closing":
                return
            if len(data) != 645 or data[0] != 1:
                return
            if self.state == "connecting":
                # v0.2.0 already sends audio while the browser is opening.
                self.early.append(data)
                return
            # A greeting can start before the next uplink frame arrives.
            while self.early and self.state in ("listening", "speaking"):
                await self.microphone(self.early.popleft())
            if self.state == "listening":
                await self.microphone(data)
            elif self.state == "speaking":
                if (self.finish_frames and self.detector.talking
                        and not self.detector.released):
                    self.finish_frames -= 1
                    await self.microphone(data)
                    return
                if self.finish_frames is not None:
                    self.finish_frames = None
                    epoch = self.epoch
                    for frame in self.detector.drain():
                        if epoch != self.epoch:
                            return
                        await self.cloud.send(frame)
                    if epoch != self.epoch:
                        return
                # Speech beginning during playback is a normal interruption.
                await self.cloud.send(data)
            return

        obj = json.loads(data)
        kind = obj["type"]
        if kind == "trigger":
            action = obj["action"]
            if self.active or self.answer:
                if action in ("toggle", "stop"):
                    self.abort()
                    if self.state != "closing":
                        self.hung.clear()
                        await self.cloud.send(STOP)
                    await self.finish()
                return
            if self.muted or action not in ("start", "toggle"):
                await self.device.send(IDLE)
                return
            # A slow browser may acknowledge the previous hangup several seconds
            # after the physical key press. Never attach that idle to a new call.
            await asyncio.wait_for(self.hung.wait(), 6)
            check = "button" if obj["source"] == "button" else "wake"
            result = await self.rpc({"op": check})
            if result.get("consumed"):
                await self.device.send(IDLE)
                return
            self.active = True
            self.state = "connecting"
            self.clear()
            self.reset_opening(True)
            self.cloud_state = "connecting"
        elif kind in ("hello", "mute"):
            self.muted = obj["muted"]
            if self.muted:
                self.clear()
                if self.answer:
                    self.abort()
                    await self.finish()
        await self.cloud.send(data)

    async def down(self, data):
        if isinstance(data, bytes):
            if self.opening and self.active and self.state != "closing":
                if self.listen_at is None:
                    return  # nothing to say before the call listens
                now = asyncio.get_running_loop().time()
                # Hold everything, state messages or not: reply audio can run
                # ahead of its "speaking". Only time and the user's voice end
                # the hold, never the audio itself.
                self.held.append((now, data))
                if loud(data):
                    if self.last_loud is None or now - self.last_loud >= NEW_RUN:
                        self.run_start = now
                    self.last_loud = now
                if self.opening_over(now):
                    await self.end_opening(now)
                return
            if self.active and self.state != "closing":
                await self.play(data)
            return
        obj = json.loads(data)
        if obj["type"] == "state":
            state = obj["state"]
            if state == "idle":
                self.hung.set()
            if self.state == "closing":
                return
            if state in ("idle", "error"):
                if self.active:
                    await self.finish()
                return
            if not self.active:
                return
            if self.opening and state in ("listening", "speaking"):
                # Keep the local detector and the speaker's ring listening while
                # the cloud is held.
                now = asyncio.get_running_loop().time()
                if self.state == "connecting":
                    self.state = "listening"
                    self.finish_frames = None
                    self.listen_at = now
                    await self.device.send(LISTEN)
                self.cloud_state = state
                if self.opening_over(now):
                    await self.end_opening(now)
                return
            self.cloud_state = state
            # Speaking/listening are playback hints within the same call.
            # Only a real lifecycle change can invalidate a pending decode.
            if self.state != state:
                if state == "speaking":
                    self.finish_frames = FINISH_FRAMES
                elif state == "listening":
                    self.finish_frames = None
                else:
                    self.clear()
            self.state = state
        elif self.state == "closing" and obj["type"] in ("earcon", "error"):
            return
        await self.device.send(data)

    async def confirm(self, cmd):
        # Do not forward any more microphone frames from this turn. The satellite
        # must remain active to play PCM. Return to idle after the final syllable.
        try:
            if cmd["op"] == "clarify":
                # Nothing is created. The speaker only asks which duration was meant.
                words = clarify(cmd["choices"])
            else:
                result = await self.rpc(cmd)
                words = reply(result)
            await self.device.send(SPEAK)
            audio = await asyncio.to_thread(self.render, words)
            start = asyncio.get_running_loop().time()
            for i in range(0, len(audio), 640):
                n = i // 640
                await asyncio.sleep(max(0, start + n * .020 - asyncio.get_running_loop().time()))
                await self.device.send(struct.pack(">BI", 2, n) + audio[i:i+640].ljust(640, b"\0"))
            await asyncio.sleep(.32)
            await asyncio.wait_for(self.hung.wait(), 6)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Closing this single socket also tears down the active bridge call.
            await self.device.close()
            return
        finally:
            self.answer = None
        await self.finish()

    async def run(self):
        async def pump(source, handler):
            async for packet in source:
                await handler(packet)
        tasks = [asyncio.create_task(pump(self.device, self.up)),
                 asyncio.create_task(pump(self.cloud, self.down))]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            if self.answer:
                tasks.append(self.answer)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if self.active:
                await self.rpc({"op": "idle"})


async def serve():
    from websockets.asyncio.client import connect
    from websockets.asyncio.server import unix_serve
    from .speech import Detector, Speech
    os.umask(0o077)
    path = Path(os.environ["RUNTIME_DIRECTORY"]) / "voice.sock"
    config = tomllib.loads((BASE / "bridge/config.local.toml").read_text())
    device_id = config["satellite"]["device_id"]
    engine = Speech(BASE / "timer-kit/assets")
    Detector(engine)
    stop = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, stop.set)
    busy = False

    async def handle(ws):
        nonlocal busy
        if busy or ws.request.path != "/ws":
            return
        busy = True
        control = Channel()
        try:
            auth = ws.request.headers["Authorization"]
            hello = await asyncio.wait_for(ws.recv(), 5)
            obj = json.loads(hello)
            if (obj["type"] != "hello" or obj["protocol_version"] != 1
                    or obj["device_id"] != device_id
                    or obj["audio_format"] != dict(encoding="pcm_s16le", sample_rate=16000,
                                                  channels=1, frame_ms=20)):
                return
            async with connect("ws://127.0.0.1:8765/ws", proxy=None, compression=None,
                               additional_headers={"Authorization": auth}, close_timeout=2) as upstream:
                session = Session(ws, upstream, Detector(engine), engine.render, control)
                await session.up(hello)
                welcome = await asyncio.wait_for(upstream.recv(), 5)
                if json.loads(welcome).get("type") != "welcome":
                    return
                await ws.send(welcome)
                await session.rpc({"op": "idle"})
                await session.run()
        except Exception:
            # Avoid journalling protocol payloads, headers or conversation content.
            print("Timer connection closed.", flush=True)
        finally:
            await control.close()
            busy = False

    logging.getLogger("websockets").disabled = True
    path.unlink(missing_ok=True)
    async with unix_serve(handle, str(path), compression=None, max_size=4096, close_timeout=2):
        await stop.wait()


if __name__ == "__main__":
    asyncio.run(serve())
