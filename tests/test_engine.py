import re

import pytest
from last_number import score as last_number
from mutants import SECOND, mutants
from planted import CORRECT, PLANTED

from gradequake import (
    CONTRACTS,
    ERROR,
    FALSE_ACCEPT,
    FALSE_REJECT,
    Problem,
    Quake,
    UsageError,
    build,
    quake,
)
from gradequake.engine import BUILTIN
from gradequake.transforms import TRANSFORMS

LINE = [CONTRACTS["answer-line"]]
INTEGERS = [Problem.parse(t) for t in ("7", "42", "-5", "0", "1250")]


def options(item):
    texts = {p.target: p for p in BUILTIN if p.kind == "text"}
    return {
        "problems": [texts.get(t) or Problem.parse(t) for t in item.targets],
        "contracts": [CONTRACTS[item.contract]],
        "policies": item.policies,
    }


@pytest.mark.parametrize("item", PLANTED, ids=lambda i: i.name)
def test_planted_defects(item):
    report = quake(item.score, **options(item))
    # The 10% tolerance was predicted to be missed; 7 against 7.5 finds it.
    expected = item.expect == "found" or item.name == "tolerance of 10%"
    assert bool(report.findings) is expected


@pytest.mark.parametrize("item", CORRECT, ids=lambda i: i.name)
@pytest.mark.parametrize("seed", range(3))
def test_correct_scorers_raise_no_alarm(item, seed):
    assert quake(item.score, seed=seed, **options(item)).findings == []


def test_findings_are_minimal_and_reproducible():
    for item in PLANTED:
        opts = options(item)
        for finding in quake(item.score, **opts).findings:
            for example in finding.examples:
                problem = next(p for p in opts["problems"] if p.target == example.target)
                contract = opts["contracts"][0]
                wrong = () if finding.outcome == FALSE_REJECT else ("other-value",)
                case = build(problem, contract, finding.cause) or build(
                    problem, contract, (*wrong, *finding.cause)
                )
                if case.completion != example.completion:
                    case = build(problem, contract, (*wrong, *finding.cause))
                assert case.completion == example.completion
                for name in case.names:
                    rest = build(problem, contract, [n for n in case.names if n != name])
                    if finding.outcome == ERROR or rest is None or rest.correct != case.correct:
                        continue
                    assert bool(item.score(rest.completion, problem.target)) is rest.correct


def test_a_defect_that_needs_two_changes_is_reported_as_both():
    item = next(i for i in PLANTED if i.name == "falls back to the working")
    causes = {f.cause for f in quake(item.score, **options(item)).findings}
    assert ("boxed-answer", "target-after") in causes
    assert ("boxed-answer",) not in causes and ("target-after",) not in causes


def test_a_repeated_case_is_counted_once():
    report = quake(CORRECT[2].score, contracts=LINE, kinds=["choice"], budget=2000)
    assert 0 < report.right.cases + report.wrong.cases <= report.calls


def test_same_seed_same_report():
    item = PLANTED[0]
    assert quake(item.score, **options(item), seed=5) == quake(item.score, **options(item), seed=5)


def test_policy_findings_only_on_request():
    item = next(i for i in PLANTED if i.name == "stops at the comma")
    opts = {**options(item), "policies": ()}
    assert not any(f.policies for f in quake(item.score, **opts).findings)
    findings = quake(item.score, **options(item)).findings
    assert ("thousands-separator",) in {f.cause for f in findings}


def test_exclude_removes_a_transformation():
    item = next(i for i in PLANTED if i.name == "keeps trailing space")
    names = ["trailing-space", "trailing-newline", "leading-newline", "crlf"]
    assert quake(item.score, **options(item)).findings
    report = quake(item.score, **options(item), exclude=names)
    assert not any(set(f.cause) & set(names) for f in report.findings)


def test_crash_is_an_error_not_a_false_reject():
    item = next(i for i in PLANTED if i.name == "crash without a marker")
    report = quake(item.score, **options(item))
    assert {f.outcome for f in report.findings} == {ERROR}
    assert "AttributeError" in report.findings[0].examples[0].detail


def test_formats_the_scorer_does_not_read_are_skipped_and_listed():
    item = next(i for i in CORRECT if i.name == "strict answer line")
    report = quake(item.score)
    assert ("answer-line", "integer") in report.supported
    assert ("boxed", "integer") in report.unsupported
    assert ("answer-line", "text") in report.unsupported
    assert report.findings == []


def test_named_format_and_kind_are_required():
    item = next(i for i in CORRECT if i.name == "strict answer line")
    report = quake(item.score, contracts=[CONTRACTS["boxed"]], kinds=["integer"])
    assert {f.outcome for f in report.findings} == {FALSE_REJECT}
    assert report.findings[0].cause == ()


def test_scorer_that_accepts_everything():
    report = quake(lambda completion, target: True, contracts=LINE, problems=INTEGERS)
    assert {f.outcome for f in report.findings} == {FALSE_ACCEPT}
    assert ("other-value",) in {f.cause for f in report.findings}


def test_scorer_that_rejects_everything():
    with pytest.raises(UsageError, match="no plain right answer"):
        quake(lambda completion, target: False)


def test_unstable_scorer_is_marked():
    seen = set()

    def forgets(completion, target):
        first = completion not in seen
        seen.add(completion)
        return first == (completion == f"ANSWER: {target}")

    report = quake(forgets, contracts=LINE, problems=INTEGERS)
    assert any(e.flaky for f in report.findings for e in f.examples)


def test_budget_limits_the_search():
    report = quake(CORRECT[0].score, budget=300)
    assert report.calls == 300


@pytest.mark.parametrize("budget", [1, 100])
def test_a_budget_that_tests_nothing_is_refused(budget):
    with pytest.raises(UsageError, match="budget"):
        quake(CORRECT[0].score, budget=budget)


def test_a_finished_search_with_one_side_excluded_is_not_a_budget_problem():
    everything_but = [n for n in TRANSFORMS if n != "other-value"]
    report = quake(CORRECT[0].score, contracts=LINE, kinds=["choice"], exclude=everything_but)
    assert report.calls < 2000
    assert report.wrong.cases
    assert not report.findings


def test_a_failing_scorer_is_not_called_a_format_problem():
    def broken(completion, target):
        import no_such_module  # noqa: F401

    with pytest.raises(UsageError, match=r"failed on every.*no_such_module"):
        quake(broken)

    def partly(completion, target):
        if "boxed" in completion:
            raise KeyError("first problem")
        return False

    with pytest.raises(UsageError, match=r"no plain right answer.*first problem"):
        quake(partly)


def test_a_letter_at_the_start_of_a_word_is_not_an_option():
    def no_boundary(completion, target):
        found = re.search(r"ANSWER:\s*([A-D])", completion)
        return bool(found) and found[1] == target

    report = quake(no_boundary, contracts=LINE, kinds=["choice"])
    assert ("refusal-in-line",) in {f.cause for f in report.findings}


@pytest.mark.parametrize("seed", range(5))
def test_transformations_that_fit_few_targets_are_reached(seed):
    """1,250 needs a target of at least 1000; most built-in targets are smaller."""

    def no_separator(completion, target):
        return "," not in completion and CORRECT[0].score(completion, target)

    report = quake(
        no_separator, contracts=LINE, kinds=["integer"], policies=["number-format"],
        seed=seed,
    )  # fmt: skip
    assert ("thousands-separator",) in {f.cause for f in report.findings}


def test_hedges_are_tried_in_both_orders():
    planted = {i.name: i for i in PLANTED}
    for name, cause in (
        ("last number anywhere", ("hedged-target-last",)),
        ("answer starts with target", ("hedged",)),
    ):
        item = planted[name]
        report = quake(item.score, **{**options(item), "policies": ["hedge"]})
        assert cause in {f.cause for f in report.findings}


def test_answer_line_scorer_that_forbids_working():
    """docs/VERDICTS.md tells the author of such a scorer to exclude these two."""

    def whole(completion, target):
        return bool(re.fullmatch(rf"\s*ANSWER:\s*{re.escape(target)}\s*", completion))

    options = {"contracts": LINE, "problems": INTEGERS}
    causes = {f.cause for f in quake(whole, **options).findings}
    assert causes == {("working",), ("rejected-candidate",)}
    assert not quake(whole, **options, exclude=["working", "rejected-candidate"]).findings


@pytest.mark.parametrize(
    "bad",
    [{"policies": ["x"]}, {"exclude": ["x"]}, {"exclude": ["other-value"]}, {"budget": 0},
     {"kinds": ["x"]}, {"kinds": ["text"], "problems": INTEGERS}],
)  # fmt: skip
def test_bad_options(bad):
    with pytest.raises(UsageError):
        Quake(CORRECT[0].score, **bad)


def test_mutants_differ_from_the_original():
    programs = list(mutants(SECOND))
    assert len(programs) > 30
    assert len({name for name, _ in programs}) == len(programs)


def _last(completion):
    return completion.rsplit(": ", 1)[-1]


def test_shrinking_keeps_the_kind_of_failure():
    # Accepts a flipped sign and crashes on other wrong numbers: two separate findings.
    def score(completion, target):
        if abs(float(_last(completion))) != abs(float(target)):
            raise ValueError("no")
        return True

    report = quake(score, contracts=LINE, problems=INTEGERS[:2])
    assert (FALSE_ACCEPT, ("negated",)) in {(f.outcome, f.cause) for f in report.findings}


def test_a_special_wrong_value_is_not_named_when_the_plain_one_fails_too():
    report = quake(last_number, contracts=LINE, kinds=["integer"])
    causes = [f.cause for f in report.findings if "target-after" in f.cause]
    assert causes == [("target-after",)]


def test_a_right_side_cause_does_not_hide_the_wrong_side():
    # Bold inverts the verdict, so the same cause fails on both sides.
    def score(completion, target):
        right = completion.replace("**", "") == f"ANSWER: {target}"
        return right != ("**" in completion)

    report = quake(score, contracts=LINE, problems=INTEGERS[:2], policies=["markup"])
    bold = {f.outcome for f in report.findings if f.cause == ("bold-answer",)}
    assert bold == {FALSE_ACCEPT, FALSE_REJECT}


def test_a_value_exactly_at_the_5_percent_tolerance_is_not_called_wrong():
    def score(completion, target):
        return abs(float(_last(completion)) - float(target)) <= abs(float(target)) * 0.05

    def tolerant(completion, target):
        try:
            return score(completion, target)
        except ValueError:
            return False

    report = quake(tolerant, contracts=LINE, problems=[Problem.parse("10")])
    assert not [f for f in report.findings if f.outcome == FALSE_ACCEPT]


def test_math_delimiters_are_not_nested():
    problem = Problem.parse("7")
    assert build(problem, LINE[0], ("dollar-amount", "math-dollars")) is None


def test_a_threshold_that_is_not_a_number_is_refused():
    with pytest.raises(UsageError, match="threshold"):
        quake(last_number, threshold=float("nan"))
