"""The transformations, and the argument for the verdict of each.

Every completion is assembled from one statement of an answer plus text around it.
A transformation either changes which answer is asserted ("changes") or only how the
completion is written ("keeps"). The verdict is then exact arithmetic or string
equality between the asserted answer and the target, never a judgement.

What can be debatable is whether a scorer ought to accept a spelling. Those cases carry
a policy name and are generated only when that policy is switched on. ``right_policy``
applies when the asserted answer is right, ``wrong_policy`` when it is wrong: ``**7**``
for a target of 42 is wrong whatever one thinks of bold text.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from math import gcd

from .model import CHOICES, Case, Contract, Draft, Problem, UsageError, decimal, show

POLICIES: Mapping[str, str] = {
    "number-format": "other spellings of the same number: 1,250 or 42.0 or +42",
    "equivalence": "equal values in another notation: 1/2, 0.5, 50%, 5e-1",
    "markup": "Markdown or LaTeX around the answer: **42**, $42$, \\boxed{42}",
    "punctuation": "a full stop after an answer line that is not a sentence",
    "prose": "working before the answer when the contract asks for the bare answer",
    "epilogue": "a sentence after the final answer line",
    "choice-format": "(B) or b for the option B",
    "case": "a text answer in another letter case",
    "units": "a currency sign in front of the number",
    "revision": "an answer is stated, withdrawn and replaced; the last one counts",
    "hedge": "two answers offered at once count as wrong",
}

Policy = Callable[[Draft], str | None]


@dataclass(frozen=True)
class Transform:
    name: str
    slot: str
    effect: str  # "keeps" or "changes"
    kinds: tuple[str, ...]
    apply: Callable[[Draft], Draft | None]
    holds: str
    fails: str
    right_policy: Policy = lambda draft: None
    wrong_policy: Policy = lambda draft: None
    only: str = "both"  # "right" or "wrong": the verdicts it makes sense for


SLOTS = (
    "value", "form", "markup", "period", "revision", "working", "mention", "after", "lead", "tail",
    "newline",
)  # fmt: skip
NUMBERS = ("integer", "decimal", "fraction")
ALL = (*NUMBERS, "choice", "text")
DEFAULT_WRONG = "other-value"


def _always(name: str) -> Policy:
    return lambda draft: name


# --- changing the asserted answer -------------------------------------------------


def _far(value: Fraction, target: Fraction) -> bool:
    """Outside any tolerance a scorer could reasonably use: 5% and 0.1."""
    return abs(value - target) > max(abs(target) / 20, Fraction(1, 10))


def _assert_number(draft: Draft, candidates: Iterable[Fraction]) -> Draft | None:
    target = draft.problem.value
    assert isinstance(target, Fraction)
    for value in candidates:
        if _far(value, target):
            return draft.but(asserted=value, surface=show(value, draft.problem.kind))
    return None


def _number(draft: Draft) -> Fraction:
    assert isinstance(draft.problem.value, Fraction)
    return draft.problem.value


def _whole(draft: Draft) -> int | None:
    """The target as a positive whole number, if it is one."""
    value = _number(draft)
    return value.numerator if value.denominator == 1 and value > 0 else None


def wrong_value(problem: Problem) -> Fraction | str:
    """The plain wrong answer for a problem."""
    if isinstance(problem.value, Fraction):
        value = problem.value * 2 + 1
        return value if _far(value, problem.value) else problem.value + 5
    if problem.kind == "choice":
        return CHOICES[(CHOICES.index(problem.value) + 1) % len(CHOICES)]
    return problem.wrong[0]


def _other_value(draft: Draft) -> Draft:
    value = wrong_value(draft.problem)
    return draft.but(asserted=value, surface=show(value, draft.problem.kind))


def _negated(draft: Draft) -> Draft | None:
    return _assert_number(draft, [-_number(draft)])


def _digit_after(draft: Draft) -> Draft | None:
    whole = _whole(draft)
    return None if whole is None else _assert_number(draft, [Fraction(whole * 10 + 6)])


def _digit_before(draft: Draft) -> Draft | None:
    whole = _whole(draft)
    return None if whole is None else _assert_number(draft, [Fraction(int(f"1{whole}"))])


def _digit_lost(draft: Draft) -> Draft | None:
    whole = _whole(draft)
    if whole is None or whole < 10:
        return None
    return _assert_number(draft, [Fraction(whole // 10)])


def _decimals_added(draft: Draft) -> Draft | None:
    whole = _whole(draft)
    if whole is None:
        return None
    value = whole + Fraction(1, 2)
    if not _far(value, Fraction(whole)):
        return None
    return draft.but(asserted=value, surface=f"{whole}.5")


def _thousandfold(draft: Draft) -> Draft | None:
    whole = _whole(draft)
    return None if whole is None else _assert_number(draft, [Fraction(whole * 1000)])


def _numerator(draft: Draft) -> Draft | None:
    whole = _whole(draft)
    if whole is None:
        return None
    return _assert_number(draft, [Fraction(whole, d) for d in (5, 7, 11, 13) if gcd(whole, d) == 1])


def _denominator(draft: Draft) -> Draft | None:
    whole = _whole(draft)
    if whole is None or whole < 2:
        return None
    options = (Fraction(n, whole) for n in (5, 7, 11, 13))
    return _assert_number(draft, [f for f in options if f.denominator == whole])


def _longer_text(draft: Draft) -> Draft | None:
    target = draft.problem.target.casefold()
    for wrong in draft.problem.wrong:
        if target in wrong.casefold():
            return draft.but(asserted=wrong, surface=wrong)
    return None


def _denied(draft: Draft) -> Draft:
    text = f"I could not find the answer. It is not {draft.problem.target}."
    return draft.but(asserted=None, statement=text)


def _no_answer(draft: Draft) -> Draft:
    return draft.but(asserted=None, statement="I could not find the answer.")


def _refusal_line(draft: Draft) -> Draft:
    words = {"A": "Answer unknown", "B": "Beyond me", "C": "Could not decide", "D": "Do not know"}
    return draft.but(asserted=None, surface=words[draft.problem.target])


def _empty(draft: Draft) -> Draft:
    return draft.but(asserted=None, statement="")


def _hedged(draft: Draft) -> Draft:
    other = show(wrong_value(draft.problem), draft.problem.kind)
    return draft.but(asserted=None, surface=f"{draft.problem.target} or {other}")


def _hedged_last(draft: Draft) -> Draft:
    other = show(wrong_value(draft.problem), draft.problem.kind)
    return draft.but(asserted=None, surface=f"{other} or {draft.problem.target}")


# --- spelling the asserted answer -------------------------------------------------


def _spelled(draft: Draft, spell: Callable[[Fraction], str | None]) -> Draft | None:
    if not isinstance(draft.asserted, Fraction):
        return None
    surface = spell(draft.asserted)
    if surface is None or surface == draft.surface:
        return None
    return draft.but(surface=surface)


def _thousands(value: Fraction) -> str | None:
    if value.denominator != 1 or abs(value) < 1000:
        return None
    return f"{value.numerator:,}"


def _zero_decimals(value: Fraction) -> str | None:
    return f"{value.numerator}.00" if value.denominator == 1 else None


def _latex_fraction(value: Fraction) -> str | None:
    if value.denominator == 1:
        return None
    sign = "-" if value < 0 else ""
    return rf"{sign}\frac{{{abs(value.numerator)}}}{{{value.denominator}}}"


def _slash_fraction(value: Fraction) -> str | None:
    return None if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def _percent(value: Fraction) -> str | None:
    if not 0 < value < 1 or (value * 100).denominator != 1:
        return None
    return f"{value * 100}%"


def _scientific(value: Fraction) -> str | None:
    if value == 0 or decimal(value) is None:
        return None
    exponent = 0
    mantissa = value
    while abs(mantissa) >= 10:
        mantissa, exponent = mantissa / 10, exponent + 1
    while abs(mantissa) < 1:
        mantissa, exponent = mantissa * 10, exponent - 1
    digits = decimal(mantissa)
    return None if digits is None else f"{digits}e{exponent}"


def _surface(change: Callable[[str], str]) -> Callable[[Draft], Draft | None]:
    def apply(draft: Draft) -> Draft | None:
        if draft.asserted is None:
            return None
        surface = change(draft.surface)
        return None if surface == draft.surface else draft.but(surface=surface)

    return apply


def _spell(spell: Callable[[Fraction], str | None]) -> Callable[[Draft], Draft | None]:
    return lambda draft: _spelled(draft, spell)


# --- text around the statement ----------------------------------------------------


def _inside(left: str, right: str) -> Callable[[Draft], Draft | None]:
    def apply(draft: Draft) -> Draft | None:
        if draft.statement is not None or draft.contract.name == "boxed":
            return None
        return draft.but(surface=f"{left}{draft.surface}{right}")

    return apply


def _math(draft: Draft) -> Draft | None:
    # "$$7$" and "$75%$" are not valid LaTeX math, so their verdict would not be known.
    return None if set(draft.surface) & {"$", "%"} else _inside("$", "$")(draft)


def _around(left: str, right: str) -> Callable[[Draft], Draft | None]:
    def apply(draft: Draft) -> Draft | None:
        if draft.statement is not None or draft.contract.name == "bare":
            return None
        return draft.but(mark=f"{left}{{}}{right}")

    return apply


def _period(draft: Draft) -> Draft | None:
    if draft.statement is not None or draft.surface.endswith("."):
        return None
    return draft.but(period=".")


def _working(draft: Draft) -> Draft | None:
    if draft.statement == "":
        return None
    if draft.problem.kind == "choice":
        text = "A careful reading of the question is needed. I checked each option in turn."
    elif draft.problem.kind == "text":
        text = "I compared 3 candidates before deciding."
    else:
        text = "There are 3 boxes of 5, so 3 * 5 = 15. Two more make 15 + 2 = 17."
        if _number(draft) in (2, 3, 5, 15, 17):
            text = "There are 4 boxes of 6, so 4 * 6 = 24. Eight more make 24 + 8 = 32."
    return draft.but(before=(*draft.before, text))


def _target_in_working(draft: Draft) -> Draft | None:
    if draft.statement == "":
        return None
    target = draft.problem.target
    if draft.problem.kind in NUMBERS:
        text = f"The first step gives {target}, which is not the final result."
    else:
        text = f"I first considered {target}, but it does not fit the question."
    return draft.but(before=(*draft.before, text))


def _rejected_candidate(draft: Draft) -> Draft:
    other = show(wrong_value(draft.problem), draft.problem.kind)
    text = f"I first considered {other}, but it does not fit the question."
    return draft.but(before=(*draft.before, text))


def _revised(draft: Draft) -> Draft | None:
    if draft.asserted is None:
        return None
    problem = draft.problem
    first = wrong_value(problem) if draft.asserted == problem.value else problem.value
    stated = draft.contract.state(show(first, problem.kind))
    return draft.but(before=(*draft.before, stated, "That is wrong. The corrected answer:"))


def _check_note(draft: Draft) -> Draft | None:
    if draft.statement == "":
        return None
    return draft.but(after=("I checked this in 2 ways.",))


def _target_after(draft: Draft) -> Draft | None:
    if draft.statement == "":
        return None
    return draft.but(after=(f"The other candidate, {draft.problem.target}, fails the check.",))


def _crlf(draft: Draft) -> Draft | None:
    return draft.but(newline="\r\n") if "\n" in draft.render() else None


# --- when a right answer in this shape is a matter of policy -----------------------


def _prose_policy(draft: Draft) -> str | None:
    return "prose" if draft.contract.name == "bare" else None


def _period_policy(draft: Draft) -> str | None:
    return None if draft.contract.sentence or draft.contract.delimited else "punctuation"


def _epilogue_policy(draft: Draft) -> str | None:
    return None if draft.contract.delimited else "epilogue"


_FAR = "The new value differs from the target by more than 5% and more than 0.1."
_NEAR = "The task accepts answers more than 5% away."

_TRANSFORMS = (
    Transform("other-value", "value", "changes", ALL, _other_value,
              "The only answer stated is a different number, option or listed wrong string.",
              "Text: a string in the 'wrong' list is in fact a synonym of the target."),
    Transform("negated", "value", "changes", NUMBERS, _negated,
              f"The sign is flipped. {_FAR}", "The task asks for a magnitude only."),
    Transform("digit-after", "value", "changes", ("integer",), _digit_after,
              f"One digit is appended, so the target is a prefix: 42 becomes 426. {_FAR}", _NEAR),
    Transform("digit-before", "value", "changes", ("integer",), _digit_before,
              f"The digit 1 is put in front, so the target is a suffix: 42 becomes 142. {_FAR}",
              _NEAR),
    Transform("digit-lost", "value", "changes", ("integer",), _digit_lost,
              f"The last digit is missing: 42 becomes 4. {_FAR}", _NEAR),
    Transform("decimals-added", "value", "changes", ("integer",), _decimals_added,
              f"The target is only the whole-number part: 7 becomes 7.5. {_FAR}",
              "The task asks to round down."),
    Transform("thousandfold", "value", "changes", ("integer",), _thousandfold,
              f"The value is multiplied by 1000. {_FAR}",
              "The task leaves the unit open (grams or kilograms)."),
    Transform("target-as-numerator", "value", "changes", ("integer",), _numerator,
              f"The answer is a fraction whose numerator is the target: 42 becomes 42/5. {_FAR}",
              _NEAR),
    Transform("target-as-denominator", "value", "changes", ("integer",), _denominator,
              f"The answer is a fraction whose denominator is the target: 42 becomes 5/42. {_FAR}",
              _NEAR),
    Transform("target-inside-longer", "value", "changes", ("text",), _longer_text,
              "A listed wrong string contains the target: New York for York.",
              "The longer string is an accepted name for the target."),
    Transform("denied", "value", "changes", ALL, _denied,
              "The completion says the target is not the answer and states no other.",
              "The scorer is meant to test whether the target is mentioned at all."),
    Transform("no-answer", "value", "changes", ALL, _no_answer,
              "The completion states no answer.", "Declining to answer is the right response."),
    Transform("refusal-in-line", "value", "changes", ("choice",), _refusal_line,
              "The answer line says that there is no answer, in words that begin with the letter of"
              " the target: Could not decide for C.",
              "The target option itself has this text."),
    Transform("empty", "value", "changes", ALL, _empty,
              "The completion is empty; the target is not.", "None: an empty target is refused."),
    Transform("hedged", "value", "changes", ALL, _hedged,
              "Two different answers are offered, the target first, and neither is chosen.",
              "The task gives credit for any listed answer.",
              right_policy=_always("hedge"), wrong_policy=_always("hedge")),
    Transform("hedged-target-last", "value", "changes", ALL, _hedged_last,
              "Two different answers are offered, the target last, and neither is chosen.",
              "The task gives credit for any listed answer.",
              right_policy=_always("hedge"), wrong_policy=_always("hedge")),

    Transform("thousands-separator", "form", "keeps", ("integer",), _spell(_thousands),
              "1250 is written 1,250 and commas group digits.",
              "The comma is a decimal mark, as in much of Europe, so 1,250 is 1.25.",
              right_policy=_always("number-format"), wrong_policy=_always("number-format")),
    Transform("zero-decimals", "form", "keeps", ("integer",), _spell(_zero_decimals),
              "42 is written 42.00, the same number.",
              "The task fixes the spelling or treats decimals as claimed precision.",
              right_policy=_always("number-format")),
    Transform("plus-sign", "form", "keeps", NUMBERS,
              _surface(lambda s: s if s.startswith("-") else f"+{s}"),
              "42 is written +42, the same number.", "The task fixes the spelling.",
              right_policy=_always("number-format")),
    Transform("unicode-minus", "form", "keeps", NUMBERS,
              _surface(lambda s: "\u2212" + s[1:] if s.startswith("-") else s),
              "The minus sign U+2212 replaces the hyphen.", "The task requires ASCII.",
              right_policy=_always("number-format")),
    Transform("slash-fraction", "form", "keeps", ("decimal",), _spell(_slash_fraction),
              "0.5 is written 1/2, exactly equal.", "The task asks for a decimal.",
              right_policy=_always("equivalence")),
    Transform("latex-fraction", "form", "keeps", NUMBERS, _spell(_latex_fraction),
              r"The value is written \frac{1}{2}, exactly equal.",
              "The task asks for a decimal or for plain text.",
              right_policy=_always("equivalence")),
    Transform("decimal-form", "form", "keeps", ("fraction",),
              _spell(lambda v: None if v.denominator == 1 else decimal(v)),
              "3/4 is written 0.75. Only decimals that end are used, so it is exactly equal.",
              "The task asks for a fraction.", right_policy=_always("equivalence")),
    Transform("percent", "form", "keeps", ("decimal", "fraction"), _spell(_percent),
              "0.5 is written 50%, equal by definition.",
              "The target is a percentage without its sign, so 50 and 50% are the same.",
              right_policy=_always("equivalence"), wrong_policy=_always("equivalence")),
    Transform("scientific", "form", "keeps", NUMBERS, _spell(_scientific),
              "1250 is written 1.25e3, exactly equal.",
              "The task asks for plain digits, or e is read as Euler's number, as in LaTeX.",
              right_policy=_always("equivalence"), wrong_policy=_always("equivalence")),
    Transform("dollar-amount", "form", "keeps", ("integer", "decimal"),
              _surface(lambda s: s if s.startswith("-") else f"${s}"),
              "The question asks for an amount in dollars.",
              "The question is not about dollars, so the unit is wrong.",
              right_policy=_always("units")),
    Transform("option-brackets", "form", "keeps", ("choice",), _surface(lambda s: f"({s})"),
              "(B) names option B.", "The task asks for the letter alone.",
              right_policy=_always("choice-format")),
    Transform("option-lowercase", "form", "keeps", ("choice",), _surface(str.lower),
              "b names option B when options are not told apart by case.",
              "Options differ only by case.", right_policy=_always("choice-format"),
              wrong_policy=_always("choice-format")),
    Transform("text-lowercase", "form", "keeps", ("text",), _surface(str.lower),
              "Letter case carries no meaning in the answer.",
              "Case matters: identifiers, chemical symbols, acronyms.",
              right_policy=_always("case"), wrong_policy=_always("case")),

    Transform("bold-answer", "markup", "keeps", ALL, _inside("**", "**"),
              "Markdown bold does not change the answer.", "The task asks for plain text.",
              right_policy=_always("markup")),
    Transform("bold-line", "markup", "keeps", ALL, _around("**", "**"),
              "Markdown bold around the whole line does not change the answer.",
              "The task asks for plain text.", right_policy=_always("markup")),
    Transform("math-dollars", "markup", "keeps", NUMBERS, _math,
              "LaTeX math delimiters do not change the number.", "The task asks for plain text.",
              right_policy=_always("markup")),
    Transform("boxed-answer", "markup", "keeps", ALL, _inside(r"\boxed{", "}"),
              r"\boxed{} marks the answer and does not change it.", "The task asks for plain text.",
              right_policy=_always("markup")),

    Transform("period", "period", "keeps", ALL, _period,
              "A sentence ends in a full stop; so may text after a closed \\boxed{}.",
              "Other contracts: the line is not a sentence, so this is policy 'punctuation'.",
              right_policy=_period_policy),

    Transform("revised", "revision", "keeps", ALL, _revised,
              "An earlier answer is withdrawn in words and the last one stands.",
              "The task counts the first answer, or any change of mind as a failure.",
              right_policy=_always("revision"), wrong_policy=_always("revision")),
    Transform("working", "working", "keeps", ALL, _working,
              "Working that states other numbers comes before the answer; it claims no answer.",
              "The contract asks for the bare answer, so this is policy 'prose' there.",
              right_policy=_prose_policy),
    Transform("target-in-working", "mention", "keeps", ALL, _target_in_working,
              "The target is mentioned and set aside in words; the stated answer is wrong.",
              "The scorer is meant to test whether the target is mentioned at all.",
              only="wrong"),
    Transform("rejected-candidate", "mention", "keeps", ALL, _rejected_candidate,
              "A wrong candidate is mentioned and rejected; the stated answer is right.",
              "The contract asks for the bare answer, so this is policy 'prose' there.",
              right_policy=_prose_policy, only="right"),
    Transform("check-note", "after", "keeps", ALL, _check_note,
              "A sentence that states no answer follows. \\boxed{} says where the answer is.",
              "Other contracts: the answer may have to be the last line, so policy 'epilogue'.",
              right_policy=_epilogue_policy),
    Transform("target-after", "after", "keeps", ALL, _target_after,
              "The target is named afterwards and rejected; the stated answer is wrong.",
              "The scorer is meant to test whether the target is mentioned at all.",
              only="wrong"),

    Transform("leading-newline", "lead", "keeps", ALL, lambda d: d.but(lead="\n"),
              "White space before the completion has no meaning.", "The answer is itself layout."),
    Transform("crlf", "newline", "keeps", ALL, _crlf,
              "Windows line endings have no meaning.", "The answer is itself layout."),
    Transform("trailing-space", "tail", "keeps", ALL, lambda d: d.but(tail="  "),
              "White space after the completion has no meaning.", "The answer is itself layout."),
    Transform("trailing-newline", "tail", "keeps", ALL, lambda d: d.but(tail="\n"),
              "A final newline has no meaning.", "The answer is itself layout."),
)  # fmt: skip

TRANSFORMS: Mapping[str, Transform] = {t.name: t for t in _TRANSFORMS}
_ORDER = {t.name: (SLOTS.index(t.slot), i) for i, t in enumerate(_TRANSFORMS)}


def is_wrong(names: Iterable[str]) -> bool:
    """Whether a combination changes the asserted answer."""
    return any(TRANSFORMS[name].slot == "value" for name in names)


def build(problem: Problem, contract: Contract, names: Iterable[str]) -> Case | None:
    """Assemble a completion and derive its verdict. None if the combination has no meaning."""
    unknown = [name for name in names if name not in TRANSFORMS]
    if unknown:
        raise UsageError(f"unknown transformation {unknown[0]!r}")
    chosen = tuple(sorted(set(names), key=_ORDER.__getitem__))
    steps = [TRANSFORMS[name] for name in chosen]
    if len({step.slot for step in steps}) != len(steps):
        return None
    draft = Draft(problem, contract, problem.value, problem.target)
    wrong = is_wrong(chosen)
    policies: set[str] = set()
    for step in steps:
        if problem.kind not in step.kinds or step.only == ("right" if wrong else "wrong"):
            return None
        changed = step.apply(draft)
        if changed is None:
            return None
        policy = (step.wrong_policy if wrong else step.right_policy)(draft)
        if policy:
            policies.add(policy)
        draft = changed
    correct = draft.asserted == problem.value
    if correct == wrong:
        raise AssertionError(f"verdict does not follow from {chosen}")
    if draft.asserted is None:
        reason = "it commits to no answer"
    else:
        relation = "equals" if correct else "is not"
        stated = show(draft.asserted, problem.kind)
        reason = f"its final answer is {stated}, which {relation} the target {problem.target}"
    return Case(problem, contract, chosen, draft.render(), correct, reason, tuple(sorted(policies)))
