"""Offline model for a future single writer. Never opens the ring or a socket."""
from dataclasses import dataclass

from .effects import GROUPS, MS, PRESETS

# Messages observed in the dotdot v0.2.0 ring controller.
VOICE = {
    "play act_thinking": "connect",
    "play act_listening": "listen",
    "play act_speaking": "speak",
    "play act_error 3": "error",
}
EXPRESSIONS = frozenset(GROUPS["moods"])


@dataclass
class CuePlan:
    """Each step returns a proposed, ordered set of commands, never executes it."""
    active: str | None = None
    # Older controllers send four stop messages on idle, including on disconnect.
    owner: str | None = None

    def _switch(self, cue=None, owner=None):
        commands = []
        if self.active:
            commands.append(f"stop fx_dot_{self.active}")
        if cue:
            seconds = PRESETS[cue][3] * MS / 1000
            commands.append(f"play fx_dot_{cue} {seconds:.1f}")
        self.active, self.owner = cue, owner
        return commands

    def step(self, message, *, available):
        """Pass current eligibility on every event, including system interruptions.

        available is false if muted, preempted by another activity, disconnected,
        or the state is unknown. A call stop alone is not proof of a clean hangup.
        """
        if available is not True:
            return self._switch()
        if message in VOICE:
            owner = message.split()[1]
            if owner == self.owner:
                return []
            return self._switch(VOICE[message], owner)
        if message.startswith("stop "):
            return self._switch() if self.owner and message == f"stop {self.owner}" else []
        if message == "confirmed_end":
            return self._switch("finish") if self.active in {"listen", "speak"} else self._switch()
        if message in EXPRESSIONS:
            return self._switch(message) if self.owner is None else []
        return self._switch()
