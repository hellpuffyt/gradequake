import asyncio
import json
import sys
import time
from pathlib import Path

import pytest

from gradequake import CONTRACTS, CommandScorer, ScorerError, UsageError, quake
from gradequake.scorers import accepted, call, load


class Score:
    def __init__(self, value):
        self.value = value


@pytest.mark.parametrize(
    ("result", "verdict"),
    [(True, True), (False, False), (1, True), (0.4, False), (0.5, True), ("C", True),
     ("i", False), ("N", False), ({"score": 1.0}, True), (Score("C"), True), (Score(0), False)],
)  # fmt: skip
def test_results_are_read(result, verdict):
    assert accepted(result, 0.5) is verdict


@pytest.mark.parametrize("result", [None, "yes", {}, {"value": 1}, float("nan"), object(), b"1"])
def test_other_results_are_errors(result):
    with pytest.raises(ScorerError):
        accepted(result, 0.5)


def test_call_wraps_exceptions_exits_and_coroutines():
    async def later(completion, target):
        return completion == target

    assert call(later, "a", "a", 0.5) is True
    for error in (KeyError("x"), SystemExit(0)):

        def broken(completion, target, error=error):
            raise error

        with pytest.raises(ScorerError, match=type(error).__name__):
            call(broken, "a", "a", 0.5)


class BadValue:
    @property
    def value(self):
        raise RuntimeError("boom")


class BadFloat:
    def __float__(self):
        raise RuntimeError("boom")


@pytest.mark.parametrize("result", [10**400, BadValue(), BadFloat()])
def test_results_that_cannot_be_read_are_scorer_errors(result):
    with pytest.raises(ScorerError):
        call(lambda completion, target: result, "a", "a", 0.5)


def test_async_scorer_inside_a_running_loop():
    async def scorer(completion, target):
        return completion == f"ANSWER: {target}"

    options = {"contracts": [CONTRACTS["answer-line"]], "kinds": ["integer"], "budget": 50}

    async def direct():
        return quake(scorer, **options)

    async def in_a_thread():
        return await asyncio.to_thread(quake, scorer, **options)

    with pytest.raises(UsageError, match="event loop"):
        asyncio.run(direct())
    assert asyncio.run(in_a_thread()).errors == 0


def test_load(tmp_path):
    (tmp_path / "mine.py").write_text("def f(c, t): return c == t\nx = 1\n")
    (tmp_path / "bad.py").write_text("raise RuntimeError('no')\n")
    assert load(f"{tmp_path}/mine.py:f")("a", "a")
    assert load("operator:eq")("a", "a")
    for spec in ("mine", ":f", f"{tmp_path}/mine.py:x", f"{tmp_path}/mine.py:y",
                 f"{tmp_path}/none.py:f", f"{tmp_path}/bad.py:f", "no_such_module:f"):  # fmt: skip
        with pytest.raises(UsageError):
            load(spec)


def command(tmp_path: Path, body: str) -> str:
    path = tmp_path / "scorer.py"
    path.write_text(
        f"import json, sys, time\nfor line in sys.stdin:\n    q = json.loads(line)\n{body}"
    )
    return f"{sys.executable} {path}"


def test_command_scorer(tmp_path):
    body = "    print(json.dumps(q['completion'] == q['target']), flush=True)\n"
    with CommandScorer(command(tmp_path, body)) as scorer:
        assert scorer("a\nb\u2028\u00e9", "a\nb\u2028\u00e9") is True
        assert scorer("a", "b") is False


@pytest.mark.parametrize(
    ("fault", "message"),
    [("time.sleep(60)", "no reply"), ("sys.exit(3)", "exit code 3"),
     ("print('oops', flush=True)", "not JSON")],
)  # fmt: skip
def test_command_recovers_after_a_fault(tmp_path, fault, message):
    body = f"    if q['completion'] == 'bad': {fault}\n    print('true', flush=True)\n"
    with CommandScorer(command(tmp_path, body), timeout=10) as scorer:
        assert scorer("ok", "x") is True
        with pytest.raises(ScorerError, match=message):
            scorer("bad", "x")
        assert scorer("ok", "x") is True


def test_command_with_extra_output_is_noticed(tmp_path):
    with CommandScorer(command(tmp_path, "    print('true\\ntrue', flush=True)\n")) as scorer:
        assert scorer("a", "b") is True
        time.sleep(0.2)
        with pytest.raises(UsageError, match="more than one line"):
            scorer("a", "b")


def test_late_extra_line_voids_the_run(tmp_path):
    body = (
        "    print('true', flush=True)\n"
        "    if q['completion'] == 'last': time.sleep(0.3); print('true', flush=True)\n"
    )
    with pytest.raises(UsageError, match="more than one line"):  # noqa: SIM117
        with CommandScorer(command(tmp_path, body)) as scorer:
            assert scorer("first", "x") is True
            assert scorer("last", "x") is True


def test_command_that_cannot_start():
    with pytest.raises(UsageError, match="timeout"):
        CommandScorer("true", timeout=0)
    with pytest.raises(UsageError):
        CommandScorer("  ")
    with pytest.raises(UsageError, match="cannot start"), CommandScorer("/no/such") as scorer:
        scorer("a", "b")


def test_request_is_one_json_line():
    assert "\n" not in json.dumps({"completion": "a\nb"})
