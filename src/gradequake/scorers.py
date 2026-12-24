"""Calling the scorer under test: a Python callable or a subprocess."""

from __future__ import annotations

import asyncio
import contextlib
import importlib
import importlib.util
import inspect
import json
import queue
import shlex
import subprocess
import sys
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from .model import UsageError

Scorer = Callable[[str, str], Any]

_WORDS = {"C": True, "CORRECT": True, "I": False, "INCORRECT": False, "N": False, "NOANSWER": False}


EXTRA_LINE = (
    "the command wrote more than one line for a case, so its replies cannot be matched "
    "to the questions; write exactly one JSON line per case to standard output"
)


class ScorerError(Exception):
    """The scorer raised, timed out or returned something that is not a score."""


def accepted(result: Any, threshold: float) -> bool:
    """Turn a scorer's return value into accept or reject."""
    if isinstance(result, bool):
        return result
    if isinstance(result, str) and result.upper() in _WORDS:
        return _WORDS[result.upper()]
    if isinstance(result, Mapping) and "score" in result:
        return accepted(result["score"], threshold)
    if isinstance(result, (str, bytes, Mapping)) or result is None:
        raise ScorerError(f"not a score: {result!r}")
    if hasattr(result, "value"):
        return accepted(result.value, threshold)
    try:
        number = float(result)
    except (TypeError, ValueError):
        raise ScorerError(f"not a score: {result!r}") from None
    if number != number:
        raise ScorerError("the score is not a number (NaN)")
    return number >= threshold


def call(scorer: Scorer, completion: str, target: str, threshold: float) -> bool:
    """Score one completion. Any exception from the scorer becomes ScorerError."""
    try:
        result = scorer(completion, target)
        if inspect.iscoroutine(result):
            if _loop_is_running():
                result.close()
                raise UsageError(
                    "an async scorer cannot be tested from a running event loop; "
                    "call quake() in a thread: await asyncio.to_thread(quake, scorer)"
                )
            result = asyncio.run(result)
        return accepted(result, threshold)
    except (UsageError, ScorerError):
        raise
    except (Exception, SystemExit, asyncio.CancelledError) as error:
        raise ScorerError(f"{type(error).__name__}: {error}") from error


def _loop_is_running() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def load(spec: str) -> Scorer:
    """Import ``package.module:function`` or ``path/to/file.py:function``."""
    source, _, attribute = spec.rpartition(":")
    if not source or not attribute:
        raise UsageError(f"scorer {spec!r} is not of the form module:function or file.py:function")
    try:
        if source.endswith(".py"):
            path = Path(source).resolve()
            module_spec = importlib.util.spec_from_file_location(f"_scorer_{path.stem}", path)
            if not path.is_file() or module_spec is None or module_spec.loader is None:
                raise UsageError(f"no such file: {source}")
            module = importlib.util.module_from_spec(module_spec)
            sys.modules[module_spec.name] = module
            sys.path.insert(0, str(path.parent))
            module_spec.loader.exec_module(module)
        else:
            sys.path.insert(0, "")
            module = importlib.import_module(source)
    except UsageError:
        raise
    except (Exception, SystemExit) as error:
        message = f"cannot import {source}: {type(error).__name__}: {error}"
        raise UsageError(message) from error
    scorer = getattr(module, attribute, None)
    if not callable(scorer):
        raise UsageError(f"{source} has no callable {attribute!r}")
    return scorer  # type: ignore[no-any-return]


class CommandScorer:
    """A long-running command that answers one JSON line per JSON line.

    It reads ``{"completion": "...", "target": "..."}`` and replies with a JSON
    boolean, number, or ``{"score": ...}``. It is started without a shell. After a
    timeout or crash it is started again for the next case.
    """

    def __init__(self, command: str, timeout: float = 10.0) -> None:
        self.argv = shlex.split(command)
        if not self.argv:
            raise UsageError("the scorer command is empty")
        if not timeout > 0:
            raise UsageError("the timeout must be more than 0 seconds")
        self.timeout = timeout
        self._process: subprocess.Popen[str] | None = None
        self._lines: queue.Queue[str | None] = queue.Queue()

    def _start(self) -> subprocess.Popen[str]:
        try:
            process = subprocess.Popen(
                self.argv,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                bufsize=1,
            )
        except OSError as error:
            raise UsageError(f"cannot start {self.argv[0]!r}: {error.strerror}") from error
        lines: queue.Queue[str | None] = queue.Queue()
        stdout = process.stdout
        assert stdout is not None

        def read() -> None:
            try:
                for line in stdout:
                    lines.put(line)
            except ValueError:  # undecodable output, or the pipe was closed under us
                pass
            lines.put(None)

        threading.Thread(target=read, daemon=True).start()
        self._process, self._lines = process, lines
        return process

    def __call__(self, completion: str, target: str) -> Any:
        process = self._process or self._start()
        assert process.stdin is not None
        if not self._lines.empty() and self._lines.queue[0] is not None:
            self.close()
            raise UsageError(EXTRA_LINE)
        try:
            process.stdin.write(json.dumps({"completion": completion, "target": target}) + "\n")
            process.stdin.flush()
            line = self._lines.get(timeout=self.timeout)
        except queue.Empty:
            self.close()
            raise ScorerError(f"no reply within {self.timeout:g} s") from None
        except OSError:
            line = None
        if line is None:
            self.close()
            raise ScorerError(f"the command ended without a reply (exit code {process.returncode})")
        try:
            return json.loads(line)
        except ValueError:
            self.close()  # the reply stream can no longer be matched to the questions
            raise ScorerError(f"the reply is not JSON: {line.strip()[:80]!r}") from None

    def close(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        process.kill()
        process.wait()
        if process.stdin is not None:
            with contextlib.suppress(OSError):
                process.stdin.close()

    def __enter__(self) -> CommandScorer:
        return self

    def __exit__(self, kind: object, *exc: object) -> None:
        try:
            if kind is None:
                self._finish()
        finally:
            self.close()

    def _finish(self) -> None:
        """End the input and read what is left. A late extra line means that replies and
        questions did not match, so nothing that was measured can be trusted."""
        if self._process is None or self._process.stdin is None:
            return
        with contextlib.suppress(OSError):
            self._process.stdin.close()
        with contextlib.suppress(queue.Empty):
            if self._lines.get(timeout=self.timeout) is not None:
                raise UsageError(EXTRA_LINE)
