"""Problems, answer contracts and cases: the parts a completion is built from.

A case never contains free-form text whose meaning has to be guessed. It holds one
asserted answer (or none), and its verdict follows from comparing that answer with
the target. Transformations change the assertion or its presentation, never both
silently.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from fractions import Fraction

KINDS = ("integer", "decimal", "fraction", "choice", "text")
CHOICES = "ABCD"

_INTEGER = re.compile(r"-?(\d+|\d{1,3}(,\d{3})+)", re.ASCII)
_DECIMAL = re.compile(r"-?\d+\.\d+", re.ASCII)
_FRACTION = re.compile(r"-?\d+/[1-9]\d*", re.ASCII)


class UsageError(ValueError):
    """The run cannot start or continue because of how it was set up."""


@dataclass(frozen=True)
class Problem:
    """A target exactly as the dataset stores it, and what it means."""

    target: str
    kind: str
    value: Fraction | str
    wrong: tuple[str, ...] = ()

    @classmethod
    def parse(cls, target: str, kind: str | None = None, wrong: tuple[str, ...] = ()) -> Problem:
        """Read a target. Numbers and single letters A to D are recognised; text needs a kind."""
        if kind is not None and kind not in KINDS:
            raise UsageError(f"unknown kind {kind!r}; use one of {', '.join(KINDS)}")
        if kind is None:
            if _INTEGER.fullmatch(target):
                kind = "integer"
            elif _DECIMAL.fullmatch(target):
                kind = "decimal"
            elif _FRACTION.fullmatch(target):
                kind = "fraction"
            elif len(target) == 1 and target in CHOICES:
                kind = "choice"
            else:
                kind = "text"
        if kind == "text":
            if not target.strip():
                raise UsageError("a text target must not be empty")
            if not wrong:
                raise UsageError(
                    f"text target {target!r} needs a 'wrong' list: gradequake cannot know "
                    "which other strings are wrong answers"
                )
            if any(w.strip().casefold() == target.strip().casefold() for w in wrong):
                raise UsageError(f"text target {target!r} also appears in its 'wrong' list")
            return cls(target, kind, target, wrong)
        if wrong:
            raise UsageError(f"'wrong' is only for text targets, not {target!r}")
        if kind == "choice":
            if len(target) != 1 or target not in CHOICES:
                raise UsageError(f"choice target must be one of A, B, C, D, not {target!r}")
            return cls(target, kind, target)
        pattern = {"integer": _INTEGER, "decimal": _DECIMAL, "fraction": _FRACTION}[kind]
        if not pattern.fullmatch(target):
            raise UsageError(f"target {target!r} is not written as {kind}")
        try:
            return cls(target, kind, Fraction(target.replace(",", "")))
        except ValueError as error:  # Python limits the number of digits it converts
            raise UsageError(f"target of {len(target)} characters: {error}") from error


@dataclass(frozen=True)
class Contract:
    """How the prompt told the model to state its final answer."""

    name: str
    template: str
    sentence: bool = False  # the statement is an English sentence, so it may end in a period
    delimited: bool = False  # the answer has its own delimiters, so text may follow it

    def state(self, surface: str) -> str:
        return self.template.replace("{}", surface, 1)


CONTRACTS: Mapping[str, Contract] = {
    c.name: c
    for c in (
        Contract("answer-line", "ANSWER: {}"),
        Contract("sentence", "The answer is {}", sentence=True),
        Contract("gsm8k", "#### {}"),
        Contract("boxed", r"\boxed{{}}", delimited=True),
        Contract("bare", "{}"),
    )
}


def parse_contract(text: str) -> Contract:
    """A built-in contract name, or a one-line template with a single ``{}``."""
    for contract in CONTRACTS.values():
        if text in (contract.name, contract.template):
            return contract
    if text.count("{}") != 1 or "\n" in text:
        raise UsageError(
            f"unknown contract {text!r}: use {', '.join(CONTRACTS)}, "
            "or a one-line template with one {} such as 'Final: {}'"
        )
    return Contract(text, text)


@dataclass(frozen=True)
class Draft:
    """A completion under construction."""

    problem: Problem
    contract: Contract
    asserted: Fraction | str | None  # None: the completion commits to no answer
    surface: str
    statement: str | None = None  # replaces the contract statement when set
    mark: str = "{}"  # wrapped around the whole statement
    period: str = ""
    before: tuple[str, ...] = ()
    after: tuple[str, ...] = ()
    lead: str = ""
    tail: str = ""
    newline: str = "\n"

    def render(self) -> str:
        if self.statement is None:
            stated = self.mark.replace("{}", self.contract.state(self.surface), 1) + self.period
        else:
            stated = self.statement
        blocks = [*self.before, stated, *self.after]
        text = self.lead + "\n\n".join(blocks) + self.tail
        return text.replace("\n", self.newline)

    def but(self, **changes: object) -> Draft:
        return replace(self, **changes)  # type: ignore[arg-type]


def show(value: Fraction | str, like: str = "integer") -> str:
    """Plain spelling of a value, in the style of the target when that is exact."""
    if isinstance(value, str):
        return value
    if value.denominator == 1 and like != "decimal":
        return str(value.numerator)
    if like == "decimal":
        text = decimal(value)
        if text is not None:
            return text
    return f"{value.numerator}/{value.denominator}"


def decimal(value: Fraction) -> str | None:
    """Exact decimal spelling with at least one decimal place, or None if it does not end."""
    for places in range(1, 13):
        scaled = value * 10**places
        if scaled.denominator == 1:
            digits = str(abs(scaled.numerator)).rjust(places + 1, "0")
            sign = "-" if value < 0 else ""
            return f"{sign}{digits[:-places]}.{digits[-places:]}"
    return None


@dataclass(frozen=True)
class Case:
    """One generated completion with the verdict its construction implies."""

    problem: Problem
    contract: Contract
    names: tuple[str, ...]
    completion: str
    correct: bool
    reason: str
    policies: tuple[str, ...]
