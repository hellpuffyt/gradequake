"""A careful scorer that reads every built-in contract and every policy.

It shares no code with gradequake. The tests use it to check the generated verdicts
from the outside, and the benchmark uses it as the correct program to break.
"""

import re
from fractions import Fraction

MARKERS = r"(?:ANSWER:|The answer is|####)"


def number(text: str) -> Fraction | None:
    text = text.replace("\u2212", "-").lstrip("+").removeprefix("$")
    scale = 1
    if text.endswith("%"):
        text, scale = text[:-1], 100
    latex = re.fullmatch(r"(-?)\\frac\{(\d+)\}\{(\d+)\}", text)
    if latex:
        text = f"{latex[1]}{latex[2]}/{latex[3]}"
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+", text):
        text = text.replace(",", "")
    try:
        return Fraction(text) / scale
    except (ValueError, ZeroDivisionError):
        return None


def clean(text: str) -> str:
    text = text.strip().removesuffix(".").strip("*")
    if text.startswith("$") and text.endswith("$"):
        text = text.strip("$")
    boxed = re.fullmatch(r"\\boxed\{(.*)\}", text)
    if boxed:
        text = boxed[1]
    return text


def answer(completion: str) -> str | None:
    lines = [line.strip().strip("*") for line in completion.splitlines()]
    marked = [re.match(MARKERS + r"\s*(.+)", line) for line in lines]
    found = [m[1] for m in marked if m]
    found = found or [line for line in lines if line.startswith("\\boxed")]
    found = found or [line for line in lines if 0 < len(line.split()) <= 3]
    return clean(found[-1]) if found else None


def score(completion: str, target: str) -> bool:
    given = answer(completion)
    if given is None:
        return False
    if re.fullmatch("[A-D]", target):
        return given.strip("()").upper() == target
    expected = number(target)
    if expected is not None:
        return number(given) == expected
    return given.casefold() == target.casefold()
