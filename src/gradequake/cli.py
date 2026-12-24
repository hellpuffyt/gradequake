"""Command line interface."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .engine import ERROR, FALSE_ACCEPT, FALSE_REJECT, Quake
from .model import CONTRACTS, KINDS, Problem, UsageError, parse_contract
from .report import as_json, as_text, catalogue, clean
from .scorers import CommandScorer, Scorer, load
from .transforms import POLICIES

FAIL_ON = {
    "any": (FALSE_ACCEPT, FALSE_REJECT, ERROR),
    FALSE_ACCEPT: (FALSE_ACCEPT, ERROR),
    FALSE_REJECT: (FALSE_REJECT, ERROR),
    "none": (),
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gradequake",
        description="Find where an evaluation scorer is itself wrong.",
        epilog="Exit codes of run: 0 no finding, 1 findings, 2 the run could not be done.",
    )
    parser.add_argument("--version", action="version", version=f"gradequake {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser(
        "run", help="test a scorer", description="Test a scorer. This runs the scorer's code."
    )
    run.add_argument(
        "scorer", nargs="?", help="module:function or file.py:function, called (completion, target)"
    )
    run.add_argument(
        "--exec", dest="command_line", metavar="CMD",
        help="test a command that answers one JSON line per JSON line instead",
    )  # fmt: skip
    run.add_argument(
        "--contract", action="append", metavar="FORMAT",
        help="answer format the scorer must read: "
        f"{', '.join(CONTRACTS)}, or a template such as 'Final: {{}}'. "
        "Repeatable. Default: every built-in format it turns out to read",
    )  # fmt: skip
    run.add_argument(
        "--kind", action="append", default=[], metavar="KIND",
        help=f"answer kind the scorer must read: {', '.join(KINDS)}. "
        "Repeatable. Default: every kind it turns out to read",
    )  # fmt: skip
    run.add_argument(
        "--problems", type=Path, metavar="FILE",
        help='JSON lines such as {"target": "42"} to use instead of the built-in targets',
    )  # fmt: skip
    run.add_argument(
        "--policy", action="append", default=[], metavar="NAME",
        help=f"also require: {', '.join(POLICIES)}, or all. Repeatable",
    )  # fmt: skip
    run.add_argument(
        "--exclude", action="append", default=[], metavar="NAME",
        help="leave out a transformation. Repeatable",
    )  # fmt: skip
    run.add_argument("--budget", type=int, default=2000, help="scorer calls (default 2000)")
    run.add_argument("--seed", type=int, default=0, help="random seed (default 0)")
    run.add_argument(
        "--threshold", type=float, default=0.5, help="lowest numeric score that passes (0.5)"
    )
    run.add_argument(
        "--timeout", type=float, default=10.0, help="seconds per reply with --exec (default 10)"
    )
    run.add_argument("--json", metavar="FILE", help="also write JSON; - for standard output only")
    run.add_argument(
        "--fail-on", choices=FAIL_ON, default="any", help="findings that give exit code 1 (any)"
    )
    commands.add_parser("list", help="print every transformation and when its verdict holds")
    return parser


def read_problems(path: Path) -> list[Problem]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise UsageError(f"cannot read {path}: {error}") from error
    problems = []
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except ValueError as error:
            raise UsageError(f"{path}:{number}: not JSON: {error}") from error
        if not isinstance(item, dict) or not isinstance(item.get("target"), str):
            raise UsageError(f'{path}:{number}: needs an object with a string "target"')
        extra = item.keys() - {"target", "kind", "wrong"}
        wrong = item.get("wrong", [])
        if extra or not isinstance(wrong, list) or not all(isinstance(w, str) for w in wrong):
            raise UsageError(
                f'{path}:{number}: allowed are "target", "kind" and "wrong", a list of strings'
            )
        try:
            problems.append(Problem.parse(item["target"], item.get("kind"), tuple(wrong)))
        except UsageError as error:
            raise UsageError(f"{path}:{number}: {error}") from error
    if not problems:
        raise UsageError(f"{path} contains no problems")
    return problems


def _check_writable(path: Path) -> None:
    """Fail before the run, not after it, and without leaving an empty file behind."""
    folder = path.parent
    if (
        path.is_dir()
        or not folder.is_dir()
        or not os.access(path if path.exists() else folder, os.W_OK)
    ):
        raise UsageError(f"cannot write {path}")


def _run(args: argparse.Namespace) -> int:
    if (args.scorer is None) == (args.command_line is None):
        raise UsageError("give either a scorer or --exec CMD")
    name = args.scorer or args.command_line
    if args.json and args.json != "-":
        _check_writable(Path(args.json))
    policies = POLICIES if "all" in args.policy else args.policy
    with contextlib.ExitStack() as stack:
        # A scorer that prints must not corrupt the report.
        stack.enter_context(contextlib.redirect_stdout(sys.stderr))
        scorer: Scorer
        if args.command_line is not None:
            scorer = stack.enter_context(CommandScorer(args.command_line, args.timeout))
        else:
            scorer = load(args.scorer)
        report = Quake(
            scorer,
            problems=read_problems(args.problems) if args.problems else None,
            contracts=[parse_contract(c) for c in args.contract] if args.contract else None,
            kinds=args.kind,
            policies=policies,
            exclude=args.exclude,
            budget=args.budget,
            seed=args.seed,
            threshold=args.threshold,
        ).run()
    document = as_json(report, name, __version__)
    if args.json == "-":
        print(document)
    else:
        if args.json:
            try:
                Path(args.json).write_text(document + "\n", encoding="utf-8")
            except OSError as error:
                raise UsageError(f"cannot write {args.json}: {error}") from error
        print(as_text(report, name))
    return int(any(f.outcome in FAIL_ON[args.fail_on] for f in report.findings))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")
    try:
        if args.command == "list":
            print(catalogue())
            return 0
        return _run(args)
    except UsageError as error:
        print(f"gradequake: {clean(str(error), 2000)}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        sys.stderr.close()
        return 2
    except Exception as error:  # exit code 1 means findings, so a crash must not use it
        message = clean(f"{type(error).__name__}: {error}")
        print(f"gradequake: internal error: {message}", file=sys.stderr)
        return 2
