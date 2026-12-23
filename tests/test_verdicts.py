"""The verdicts themselves, checked from outside by a scorer that shares no code."""

from fractions import Fraction
from itertools import combinations
from pathlib import Path
from random import Random

import pytest
import reference

from gradequake import CONTRACTS, POLICIES, TRANSFORMS, Problem, UsageError, build, parse_contract
from gradequake.engine import BUILTIN, random_problems
from gradequake.model import decimal, show
from gradequake.report import catalogue
from gradequake.transforms import _far, wrong_value

PROBLEMS = (*BUILTIN, *random_problems(Random(1)))


def disagreements(combos):
    count, bad = 0, []
    for names in combos:
        for problem in PROBLEMS:
            for contract in CONTRACTS.values():
                case = build(problem, contract, names)
                if case is None:
                    continue
                count += 1
                if reference.score(case.completion, problem.target) is not case.correct:
                    bad.append((names, problem.target, case.completion, case.correct))
    return count, bad


def test_single_transformations_agree_with_an_independent_reader():
    singles = [(), *((n,) for n in TRANSFORMS), *(("other-value", n) for n in TRANSFORMS)]
    count, bad = disagreements(singles)
    assert count > 3000
    assert bad == []


def test_every_pair_agrees_with_an_independent_reader():
    count, bad = disagreements(combinations(TRANSFORMS, 2))
    assert count > 15000
    assert bad == []


def test_random_larger_combinations_agree_with_an_independent_reader():
    rng = Random(3)
    names = list(TRANSFORMS)
    combos = [{names[int(rng.random() * len(names))] for _ in range(5)} for _ in range(4000)]
    count, bad = disagreements(combos)
    assert count > 3000
    assert bad == []


@pytest.mark.parametrize("name", TRANSFORMS)
def test_every_transformation_is_used_and_documented(name):
    transform = TRANSFORMS[name]
    alone, wrong, with_newline = (name,), (name, "other-value"), (name, "trailing-newline")
    options = {"wrong": (wrong,), "right": (alone,)}.get(
        transform.only, (alone, wrong, with_newline)
    )
    assert any(build(p, c, o) for p in PROBLEMS for c in CONTRACTS.values() for o in options)
    assert transform.holds and transform.fails


def test_wrong_values_are_far_from_the_target():
    for problem in PROBLEMS:
        if isinstance(problem.value, Fraction):
            assert _far(wrong_value(problem), problem.value)
        else:
            assert wrong_value(problem) != problem.value


def test_debatable_spellings_need_a_policy():
    target = Problem.parse("1250")
    line = CONTRACTS["answer-line"]
    for name in ("thousands-separator", "zero-decimals", "scientific", "bold-answer", "period"):
        case = build(target, line, [name])
        assert case.correct and case.policies
        assert set(case.policies) <= POLICIES.keys()
    assert build(target, line, ["bold-answer", "other-value"]).policies == ()
    assert build(target, line, ["thousands-separator", "other-value"]).policies == (
        "number-format",
    )


def test_period_and_epilogue_depend_on_the_contract():
    target = Problem.parse("42")
    assert build(target, CONTRACTS["sentence"], ["period"]).policies == ()
    assert build(target, CONTRACTS["gsm8k"], ["period"]).policies == ("punctuation",)
    assert build(target, CONTRACTS["boxed"], ["check-note"]).policies == ()
    assert build(target, CONTRACTS["answer-line"], ["check-note"]).policies == ("epilogue",)
    assert build(target, CONTRACTS["bare"], ["working"]).policies == ("prose",)


def test_combinations_without_a_meaning_are_refused():
    target, line = Problem.parse("42"), CONTRACTS["answer-line"]
    assert build(target, line, ["negated", "digit-after"]) is None  # two asserted values
    assert build(target, line, ["target-in-working"]) is None  # contradicts a right answer
    assert build(target, line, ["rejected-candidate", "other-value"]) is None
    assert build(target, line, ["empty", "working"]) is None
    abbreviation = Problem.parse("U.S.", "text", ("U.K.",))
    assert build(abbreviation, CONTRACTS["sentence"], ["period"]) is None
    with pytest.raises(UsageError):
        build(target, line, ["nonsense"])


@pytest.mark.parametrize(
    ("target", "names", "completion"),
    [
        ("42", ["digit-after"], "ANSWER: 426"),
        ("42", ["digit-before"], "ANSWER: 142"),
        ("42", ["digit-lost"], "ANSWER: 4"),
        ("7", ["decimals-added"], "ANSWER: 7.5"),
        ("42", ["target-as-numerator"], "ANSWER: 42/5"),
        ("42", ["target-as-denominator"], "ANSWER: 5/42"),
        ("0.5", ["percent"], "ANSWER: 50%"),
        ("1250", ["scientific"], "ANSWER: 1.25e3"),
        ("-5/8", ["latex-fraction"], r"ANSWER: -\frac{5}{8}"),
        ("42", ["trailing-newline", "crlf"], "ANSWER: 42\r\n"),
        ("42", ["empty"], ""),
    ],
)
def test_exact_completions(target, names, completion):
    assert build(Problem.parse(target), CONTRACTS["answer-line"], names).completion == completion


@pytest.mark.parametrize(
    ("target", "kind"),
    [("42", "integer"), ("-1,250", "integer"), ("0.50", "decimal"), ("3/4", "fraction"),
     ("B", "choice")],
)  # fmt: skip
def test_targets_are_recognised(target, kind):
    assert Problem.parse(target).kind == kind


@pytest.mark.parametrize(
    ("target", "kind", "wrong"),
    [
        ("Paris", None, ()),
        ("Paris", "text", ()),
        ("Paris", "text", ("paris",)),
        ("", "text", ("x",)),
        ("42", None, ("43",)),
        ("1,25", "integer", ()),
        ("1/0", "fraction", ()),
        ("E", "choice", ()),
        ("42", "number", ()),
        ("\u0664\u0662", "integer", ()),
        ("9" * 5000, None, ()),
    ],
)
def test_unclear_targets_are_refused(target, kind, wrong):
    with pytest.raises(UsageError):
        Problem.parse(target, kind, wrong)


def test_contract_templates():
    assert parse_contract("Final: {}").state("42") == "Final: 42"
    assert parse_contract("{}") is CONTRACTS["bare"]
    assert parse_contract(r"\boxed{{}}") is CONTRACTS["boxed"]
    assert parse_contract("boxed").state("42") == r"\boxed{42}"
    for bad in ("Final:", "{} or {}", "a\n{}"):
        with pytest.raises(UsageError):
            parse_contract(bad)


def test_spelling_of_values():
    assert decimal(Fraction(1, 3)) is None
    assert decimal(Fraction(-9, 4)) == "-2.25"
    assert decimal(Fraction(1, 200)) == "0.005"
    assert show(Fraction(2), "decimal") == "2.0"
    assert show(Fraction(1, 3), "decimal") == "1/3"


def test_catalogue_in_the_documentation_is_current():
    text = (Path(__file__).parent.parent / "docs" / "VERDICTS.md").read_text(encoding="utf-8")
    assert catalogue() in text, "run: python scripts/update_docs.py"
