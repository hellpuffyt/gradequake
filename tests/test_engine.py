import pytest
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
    report = quake(CORRECT[0].score, budget=100)
    assert 100 <= report.calls <= 125  # calibration is counted but always completes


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
    assert len({name for name, _ in programs}) > 30
