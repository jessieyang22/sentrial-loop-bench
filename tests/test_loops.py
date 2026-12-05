import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from loops import *


def S(cmds, obs=None):
    return [(c, (obs[i] if obs else "ok %d" % i)) for i, c in enumerate(cmds)]


def test_extract():
    assert extract_command("DISCUSSION\nhi\n```\nopen  a.py   10\n```") == "open a.py 10"
    assert extract_command("no code here") is None


def test_repeat():
    assert repeated_call(S(["a", "b", "b", "b"])).step == 3
    assert repeated_call(S(["a", "b", "b", "c", "b"])) is None
    assert repeated_call(S([None, None, None])) is None


def test_pingpong():
    assert pingpong(S(list("ababab"))).step == 5
    assert pingpong(S(list("abab"))) is None
    assert pingpong(S(list("aaaaaa"))) is None


def test_same_obs():
    assert same_observation(S(list("abcd"), ["x"] * 4)).step == 3
    assert same_observation(S(list("abcd"), ["x", "x", "y", "x"])) is None


def test_repeat_error():
    obs = ["Error: foo", "fine", "Error: foo", "fine", "Error: foo"]
    assert repeated_error(S(list("abcde"), obs)).step == 4
    assert repeated_error(S(list("abc"), ["ok", "ok", "ok"])) is None


def test_steps_pairing():
    t = [{"role": "system", "text": "s"}, {"role": "user", "text": "task"},
         {"role": "ai", "text": "```\nls\n```"}, {"role": "user", "text": "file"}]
    assert steps_from_trajectory(t) == [("ls", "file")]
