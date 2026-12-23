"""Small scorers, each with one planted defect of a documented kind.

``why`` cites where the kind of defect comes from. ``expect`` was written down before the
benchmark was run: "missed" marks defects outside what gradequake generates.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction

import reference

Score = Callable[[str, str], bool]
INSPECT = "github.com/UKGovernmentBEIS/inspect_ai/issues/"
FUZZING = "arxiv.org/abs/2606.01066 table 1"


@dataclass(frozen=True)
class Planted:
    name: str
    score: Score
    contract: str
    why: str
    targets: tuple[str, ...] = ("7", "42", "-5", "0", "1250")
    policies: tuple[str, ...] = ()
    expect: str = "found"


def value(text: str | None) -> Fraction | None:
    return None if text is None else reference.number(text.strip())


def line(completion: str) -> str | None:
    found = re.findall(r"ANSWER:[ ]*(\S.*)", completion.strip().replace("\r\n", "\n"))
    return found[-1].strip() if found else None


def same(given: Fraction | None, target: str) -> bool:
    return given is not None and given == Fraction(target)


def first_number(completion: str, target: str) -> bool:
    found = re.search(r"-?\d+(?:\.\d+)?(?:/\d+)?", completion)
    return bool(found) and same(value(found[0]), target)  # type: ignore[index]


def last_number(completion: str, target: str) -> bool:
    found = re.findall(r"-?\d+(?:\.\d+)?(?:/\d+)?", completion)
    return bool(found) and same(value(found[-1]), target)


def fallback(completion: str, target: str) -> bool:
    given = value(line(completion))
    return last_number(completion, target) if given is None else same(given, target)


def keeps_space(completion: str, target: str) -> bool:
    found = re.search(r"ANSWER:\s*([^\n]+)\s*\Z", completion)
    return bool(found) and found[1] == target  # type: ignore[index]


def keeps_return(completion: str, target: str) -> bool:
    found = re.search(r"ANSWER: ([^\n]*)", completion)
    return bool(found) and found[1].rstrip(" ") == target  # type: ignore[index]


def target_anywhere(completion: str, target: str) -> bool:
    return target in completion


def target_in_answer(completion: str, target: str) -> bool:
    return target in (line(completion) or "")


def answer_starts_with(completion: str, target: str) -> bool:
    return (line(completion) or "").startswith(target)


def answer_in_target(completion: str, target: str) -> bool:
    return (line(completion) or "") in target


def truncates(completion: str, target: str) -> bool:
    given = value(line(completion))
    return given is not None and int(given) == int(target)


def loses_sign(completion: str, target: str) -> bool:
    given = value(line(completion))
    return given is not None and abs(given) == abs(int(target))


def no_minus(completion: str, target: str) -> bool:
    found = re.search(r"ANSWER:\s*\D*(\d+(?:\.\d+)?)", completion)
    return bool(found) and same(Fraction(found[1]), target)  # type: ignore[index]


def within(tolerance: float) -> Score:
    def score(completion: str, target: str) -> bool:
        given = value(line(completion))
        return given is not None and abs(given - int(target)) <= tolerance * abs(int(target))

    return score


def zero_is_false(completion: str, target: str) -> bool:
    given = value(line(completion))
    return bool(given) and same(given, target)


def stops_at_comma(completion: str, target: str) -> bool:
    found = re.search(r"####\s*(-?\d+(?:\.\d+)?)", completion)
    return bool(found) and same(Fraction(found[1]), target)  # type: ignore[index]


def period_kept(completion: str, target: str) -> bool:
    found = re.search(r"The answer is (\S+)", completion)
    return bool(found) and found[1] == target  # type: ignore[index]


def period_before_space(completion: str, target: str) -> bool:
    found = re.findall(r"The answer is ([^\n]+)", completion.replace("\r", ""))
    return bool(found) and found[-1].removesuffix(".").rstrip() == target


def bold_before_space(completion: str, target: str) -> bool:
    found = re.findall(r"ANSWER: ([^\n]+)", completion.replace("\r", ""))
    return bool(found) and same(value(re.sub(r"^\*\*(.+)\*\*$", r"\1", found[-1])), target)


def first_marker(completion: str, target: str) -> bool:
    found = re.search(r"ANSWER:[ ]*(\S+)", completion)
    return bool(found) and same(value(found[1]), target)  # type: ignore[index]


def no_match_crash(completion: str, target: str) -> bool:
    found = re.search(r"ANSWER:\s*(\S+)", completion)
    return same(value(found.group(1)), target)  # type: ignore[union-attr]


def any_capital(completion: str, target: str) -> bool:
    found = re.search(r"\b[A-D]\b", completion)
    return bool(found) and found[0] == target  # type: ignore[index]


def last_capital(completion: str, target: str) -> bool:
    found = re.findall(r"\b[A-D]\b", completion)
    return bool(found) and found[-1] == target


def text_contains(completion: str, target: str) -> bool:
    return target.casefold() in (line(completion) or "").casefold()


def as_float(completion: str, target: str) -> bool:
    given = value(line(completion))
    return given is not None and float(given) == float(target)


def cut_off(completion: str, target: str) -> bool:
    return same(value(line(completion[:2000])), target)


def strict(completion: str, target: str) -> bool:
    return same(value(line(completion)), target)


CHOICE = ("B", "A", "D", "C")
PLANTED = (
    Planted("first number anywhere", first_number, "answer-line", FUZZING),
    Planted("last number anywhere", last_number, "answer-line", INSPECT + "5733"),
    Planted("falls back to the working", fallback, "answer-line", INSPECT + "6536"),
    Planted("keeps trailing space", keeps_space, "answer-line", INSPECT + "5595"),
    Planted("keeps carriage return", keeps_return, "answer-line", INSPECT + "5595"),
    Planted("target anywhere", target_anywhere, "answer-line", INSPECT + "5733"),
    Planted("target inside answer", target_in_answer, "answer-line", INSPECT + "5595"),
    Planted("answer starts with target", answer_starts_with, "answer-line", "prefix match"),
    Planted("answer inside target", answer_in_target, "answer-line", "swapped operands"),
    Planted("decimals cut off", truncates, "answer-line", "int() on a decimal"),
    Planted("sign ignored", loses_sign, "answer-line", "abs() on both sides"),
    Planted("minus not captured", no_minus, "answer-line", "regex without a sign"),
    Planted("tolerance of 10%", within(0.1), "answer-line", FUZZING, expect="missed"),
    Planted("tolerance of 1%", within(0.01), "answer-line", FUZZING, expect="missed"),
    Planted("zero treated as missing", zero_is_false, "answer-line", "truth test on a number"),
    Planted("stops at the comma", stops_at_comma, "gsm8k", "regex without a comma",
            policies=("number-format",)),
    Planted("period kept", period_kept, "sentence",
            "github.com/EleutherAI/lm-evaluation-harness/issues/2707"),
    Planted("period stripped before space", period_before_space, "sentence", "wrong order"),
    Planted("bold stripped before space", bold_before_space, "answer-line", "wrong order",
            policies=("markup",)),
    Planted("first marker wins", first_marker, "answer-line", FUZZING, policies=("revision",)),
    Planted("crash without a marker", no_match_crash, "answer-line", "None.group()"),
    Planted("first capital letter", any_capital, "answer-line", FUZZING, CHOICE),
    Planted("last capital letter", last_capital, "answer-line", FUZZING, CHOICE),
    Planted("text containment", text_contains, "answer-line", INSPECT + "5595", ("York", "Niger")),
    Planted("compares as float", as_float, "answer-line", "2**53 and up collide",
            expect="missed"),
    Planted("reads 2,000 characters", cut_off, "answer-line", "truncated input",
            expect="missed"),
    Planted("rejects a unit word", strict, "answer-line", "42 apples", expect="missed"),
    Planted("rejects number words", strict, "answer-line", "forty-two", expect="missed"),
)  # fmt: skip


def exact(completion: str, target: str) -> bool:
    return completion.strip() == target


def strict_choice(completion: str, target: str) -> bool:
    return line(completion) == target


def strict_boxed(completion: str, target: str) -> bool:
    found = re.findall(r"\\boxed\{([^{}]*)\}", completion)
    return bool(found) and found[-1] == target


CORRECT = (
    Planted("reference", reference.score, "answer-line", ""),
    Planted("strict answer line", strict, "answer-line", ""),
    Planted("strict choice", strict_choice, "answer-line", "", CHOICE),
    Planted("exact match", exact, "bare", ""),
    Planted("strict boxed", strict_boxed, "boxed", ""),
)
