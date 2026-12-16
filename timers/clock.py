"""Single-owner countdowns. Store only names and timing data, never audio."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile
import time

MAX_TIMERS = 12
MAX_SECONDS = 86_400
RING_MS = 60_000
_LABELS = tuple(n + "号" for n in (*"一二三四五六七八九十", "十一", "十二"))


def _sample():
    # Include suspend on Linux. Other hosts can still run the offline tests.
    ns = (time.clock_gettime_ns(time.CLOCK_BOOTTIME)
          if hasattr(time, "CLOCK_BOOTTIME") else time.monotonic_ns())
    return ns // 1_000_000, time.time_ns() // 1_000_000


def _boot_id():
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return ""


def _valid_name(name):
    return (isinstance(name, str) and len(name) <= 32 and name.isprintable()
            and name == name.strip() and "*" not in name)


def _valid_command(cmd):
    if not isinstance(cmd, dict) or cmd.keys() != {"op", "seconds", "name"}:
        return False
    op, sec, name = cmd["op"], cmd["seconds"], cmd["name"]
    if type(sec) is not int or not (_valid_name(name) or (op == "cancel" and name == "*")):
        return False
    if op in ("start", "add", "subtract"):
        return 1 <= sec <= MAX_SECONDS
    return sec == 0 and (op in ("status", "pause", "resume", "cancel")
                         or (op == "stop" and not name))


@dataclass(frozen=True)
class _Timer:
    name: str
    total: int  # seconds
    when: int   # boot deadline in ms, or remaining ms while paused
    paused: bool

    def left(self, now):
        return self.when if self.paused else self.when - now

    def seconds(self, now):
        return max(0, (self.left(now) + 999) // 1000)


def _first(items):
    # A due timer takes priority over other deadlines, then suspended items.
    return min(items, key=lambda item: (item.paused, item.when), default=None)


def _free_name(items):
    used = {t.name for t in items}
    return next(name for name in _LABELS if name not in used)


class Clock:
    """The owner calls tick regularly and serializes all requests on one thread."""
    def __init__(self, path: Path):
        self.path = Path(path)
        self.boot = _boot_id()
        self.items = []
        now, wall = _sample()
        self.offset = wall - now
        self.dirty = False
        try:
            with self.path.open("rb") as src:
                data = src.read(16385)
        except FileNotFoundError:
            return
        if len(data) > 16384:
            raise ValueError("Oversized timer state")
        state = json.loads(data)
        if (not isinstance(state, dict) or state.keys() != {"v", "boot", "at", "wall", "items"}
                or type(state["v"]) is not int or state["v"] != 1
                or not isinstance(state["boot"], str)
                or not isinstance(state["items"], list) or len(state["items"]) > MAX_TIMERS
                or any(type(state[k]) is not int or state[k] < 0 for k in ("wall", "at"))):
            raise ValueError("Invalid timer state")
        same_boot = self.boot and state["boot"] == self.boot
        if same_boot:
            anchor = state["at"]
            if anchor > now:
                raise ValueError("Invalid timer timestamp")
            self.offset = state["wall"] - anchor
        else:
            # Use wall time only across boots. A clock set back cannot add time.
            anchor = now - max(0, wall - state["wall"])
            self.dirty = True
        for row in state["items"]:
            if not isinstance(row, list) or len(row) != 4:
                raise ValueError("Invalid timer entry")
            name, total, left, paused = row
            if (not _valid_name(name) or type(total) is not int or not 1 <= total <= MAX_SECONDS
                    or type(left) is not int or not -RING_MS < left <= total * 1000
                    or type(paused) is not bool or (paused and left <= 0)
                    or (name and any(t.name == name for t in self.items))):
                raise ValueError("Invalid timer fields")
            self.items.append(_Timer(name, total, left if paused else anchor + left, paused))
        for i, item in enumerate(self.items):
            if not item.name:  # Assign once when restoring older unnamed entries.
                self.items[i] = _Timer(_free_name(self.items), item.total, item.when, item.paused)
                self.dirty = True

    def _commit(self, items, now, wall):
        state = dict(v=1, boot=self.boot, at=now, wall=wall,
                     items=[[t.name, t.total, t.left(now), t.paused] for t in items])
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(state, out)
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp, self.path)
        except OSError:
            Path(tmp).unlink(missing_ok=True)
            raise
        self.items, self.offset, self.dirty = items, wall - now, False
        if hasattr(os, "O_DIRECTORY"):
            # The rename is already visible. Retry a failed directory sync on tick.
            try:
                directory = os.open(self.path.parent, os.O_DIRECTORY | os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            except OSError:
                self.dirty = True

    def _refresh(self):
        now, wall = _sample()
        live = [t for t in self.items if t.left(now) > -RING_MS]
        if len(live) != len(self.items) or (live and abs(wall - now - self.offset) > 5000):
            self.items, self.dirty = live, True
        if self.dirty:
            try:
                self._commit(live, now, wall)
            except OSError:
                # Never ring past the timeout, even on a read-only filesystem.
                pass
        return now, wall

    def tick(self):
        now, _ = self._refresh()
        item = _first(self.items)
        return dict(count=len(self.items), name=item.name if item else "",
                    seconds=item.seconds(now) if item else 0, total=item.total if item else 0,
                    ringing=bool(item and item.left(now) <= 0), paused=bool(item and item.paused))

    def apply(self, command):
        now, wall = self._refresh()

        def reply(code, ok=False, item=None, cancelled=""):
            return dict(ok=ok, code=code, seconds=item.seconds(now) if item else 0,
                        name=item.name if item else cancelled, count=len(self.items))

        if not _valid_command(command):
            return reply("invalid")
        op, name, seconds = command["op"], command["name"], command["seconds"]
        items = self.items.copy()
        matches = [t for t in items if not name or name == "*" or t.name == name]
        target = None
        cancelled = ""
        if op == "start":
            if name and matches:
                return reply("duplicate")
            if len(items) >= MAX_TIMERS:
                return reply("limit")
            target = _Timer(name or _free_name(items), seconds, now + seconds * 1000, False)
            items.append(target)
        elif not matches:
            return reply("missing")
        elif op == "status":
            target = _first(matches)
            code = "paused" if target.paused else "ringing" if target.left(now) <= 0 else "running"
            return reply(code, True, target)
        elif op == "stop":
            items = [t for t in items if t.left(now) > 0]
            if len(items) == len(self.items):
                return reply("missing")
        elif name == "*":
            items.clear()  # only valid for cancel
        elif len(matches) > 1:
            return reply("ambiguous")
        else:
            old = matches[0]
            left = old.left(now)
            if op == "cancel":
                items.remove(old)
                cancelled = old.name
            elif left <= 0 or (old.paused and op == "pause") or (not old.paused and op == "resume"):
                return reply("state")
            else:
                delta = -seconds if op == "subtract" else seconds
                total = old.total + delta
                left += delta * 1000
                if left <= 0 or total > MAX_SECONDS:
                    return reply("invalid")
                paused = op == "pause" or (old.paused and op != "resume")
                target = _Timer(old.name, total, left if paused else now + left, paused)
                items[items.index(old)] = target
        try:
            self._commit(items, now, wall)
        except OSError:
            return reply("storage")
        return reply(op, True, target, cancelled)
