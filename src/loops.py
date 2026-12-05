"""Rule-based loop detectors for agent trajectories.

A trajectory is a list of steps. Each step has the tool call the agent made
(a normalized string) and the observation text it got back.
"""
import re
from dataclasses import dataclass

FENCE = re.compile(r"```(?:\w+)?\n(.*?)```", re.S)


def extract_command(ai_text):
    """Return the first fenced command in an agent message, normalized."""
    m = FENCE.search(ai_text or "")
    if not m:
        return None
    cmd = " ".join(m.group(1).split())
    return cmd or None


def tool_name(cmd):
    return cmd.split(" ", 1)[0] if cmd else None


def steps_from_trajectory(traj):
    """Pair each agent message with the observation that follows it."""
    steps = []
    i = 0
    n = len(traj)
    while i < n:
        if traj[i]["role"] == "ai":
            obs = traj[i + 1]["text"] if i + 1 < n and traj[i + 1]["role"] == "user" else ""
            steps.append((extract_command(traj[i]["text"]), obs))
        i += 1
    return steps


@dataclass
class Signal:
    name: str
    step: int  # index of the step where the signal first fires


def repeated_call(steps, k=3):
    """Same exact command k times in a row (non-null)."""
    run = 1
    for i in range(1, len(steps)):
        if steps[i][0] is not None and steps[i][0] == steps[i - 1][0]:
            run += 1
            if run >= k:
                return Signal("repeat_%d" % k, i)
        else:
            run = 1
    return None


def pingpong(steps, cycles=3):
    """A B A B A B pattern with A != B."""
    need = 2 * cycles
    cmds = [s[0] for s in steps]
    for i in range(need - 1, len(cmds)):
        w = cmds[i - need + 1 : i + 1]
        a, b = w[0], w[1]
        if a and b and a != b and all(w[j] == (a if j % 2 == 0 else b) for j in range(need)):
            return Signal("pingpong_%d" % cycles, i)
    return None


def same_observation(steps, k=4):
    """The environment returns an identical observation k times in a row."""
    run = 1
    for i in range(1, len(steps)):
        o = steps[i][1].strip()
        if o and o == steps[i - 1][1].strip():
            run += 1
            if run >= k:
                return Signal("same_obs_%d" % k, i)
        else:
            run = 1
    return None


def repeated_error(steps, k=3):
    """Same error-looking observation (first line) k times in the last window of 6 steps."""
    first = []
    for _, o in steps:
        line = o.strip().split("\n", 1)[0][:120]
        low = line.lower()
        bad = any(t in low for t in ("error", "usage:", "no matches", "not found", "invalid", "failed", "traceback"))
        first.append(line if bad else None)
    for i in range(len(first)):
        w = [x for x in first[max(0, i - 5) : i + 1] if x]
        if w and max(w.count(x) for x in set(w)) >= k:
            return Signal("repeat_error_%d" % k, i)
    return None


DETECTORS = {
    "repeat_3": lambda s: repeated_call(s, 3),
    "pingpong_3": lambda s: pingpong(s, 3),
    "same_obs_4": lambda s: same_observation(s, 4),
    "repeat_error_3": lambda s: repeated_error(s, 3),
}


def detect(steps):
    out = {}
    for name, fn in DETECTORS.items():
        sig = fn(steps)
        if sig:
            out[name] = sig.step
    return out
